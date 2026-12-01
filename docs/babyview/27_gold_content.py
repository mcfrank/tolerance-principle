"""Score ASR content and speaker labels against the BabyView paper's hand transcripts.

Run on ccn2. Reads the xlsx exports of the two annotation sheets in <work>/gold/r1 and r2
(private; they hold transcript text and file names). Prints aggregates only.

Each sheet row is one utterance of the 2024 ASR with its text, the classifier's speaker, the
coder's corrected text and the coder's speaker. Coders wrote [babble], [cry] and the like for
child sounds that are not words, and added rows where one utterance held two speakers.

Every ASR word in an utterance the pipeline labels as the key child is put in one class:
  correct           the coder's text for a key-child utterance has this word
  adult said it     the word is in the coder's text for an adult utterance
  in adult speech   the word lies inside an adult utterance but is not in its text (ambiguous:
                    a misheard adult word, or a child sound the coders had no row for)
  other child ...   the same two classes for another child
  no speaker        the coder marked no speaker for that stretch
  babble            key child, but the coder heard no words (hallucinated content)
  wrong word        key child said words, but not this one
  outside           (2026.1 only) not inside any utterance the coders saw; left out of shares
Words are matched by identity, each coder word used once. For the 2024 pipeline a word can
match only rows of its own utterance span. For 2026.1 a word can match a row within --tol s
of the word's midpoint, because the two ASR runs cut utterances differently.

Usage: python 27_gold_content.py --work /data2/mcfrank/tp_babyview [--tol 1.5]
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gold_io import read_xlsx, words  # noqa: E402

OUT = "/ccn2b/dataset/babyview/2026.1/outputs/"
AD = {"FEM", "MAL"}
CLASSES = ["correct", "adult said it", "in adult speech", "other child said it", "in other child speech",
           "no speaker", "babble", "wrong word"]


def norm(s):
    return s.astype(str).str.replace(r"\.(MP4|mp4|csv)$", "", regex=True).str.strip()


def who(h):
    return {"KCHI": "key", "CHI": "other child", "FEM": "adult", "MAL": "adult"}.get(h, "no speaker")


def classify(hyp, rows, tol):
    """hyp: list of (word, mid, label). rows: list of dicts on, off, human, cnt, n. Returns one
    class per hyp word, and counts of key-child reference words by the label that matched them."""
    out, hit = [], Counter()
    for i in np.argsort([h[1] for h in hyp], kind="stable"):
        wd, mid, lab = hyp[i]
        best, bd = None, None
        for r in rows:
            if r["cnt"][wd] > 0:
                d = 0.0 if r["on"] <= mid < r["off"] else min(abs(mid - r["on"]), abs(mid - r["off"]))
                if d <= tol and (bd is None or d < bd):
                    best, bd = r, d
        if best is not None:
            best["cnt"][wd] -= 1
            w_ = who(best["human"])
            if w_ == "key":
                hit[lab] += 1
            out.append((i, "correct" if w_ == "key" else w_ if w_ == "no speaker" else w_ + " said it"))
            continue
        inside = [r for r in rows if r["on"] <= mid < r["off"]]
        hs = {who(r["human"]) for r in inside}
        if "key" in hs:
            out.append((i, "wrong word" if any(r["n"] > 0 for r in inside if r["human"] == "KCHI") else "babble"))
        elif "other child" in hs:
            out.append((i, "in other child speech"))
        elif "adult" in hs:
            out.append((i, "in adult speech"))
        elif inside:
            out.append((i, "no speaker"))
        else:
            out.append((i, "outside"))
    return [c for _, c in sorted(out)], hit


def boot(d, fn, rng, B=1000):
    kids = d.child.unique()
    by = {k: g for k, g in d.groupby("child")}
    v = [fn(pd.concat([by[k] for k in rng.choice(kids, len(kids))])) for _ in range(B)]
    v = [x for x in v if np.isfinite(x)]
    return tuple(np.percentile(v, [2.5, 97.5])) if v else (np.nan, np.nan)


def report(title, wd, ref, rng):
    """wd: one row per key-child-labelled ASR word (cls, child, grp). ref: one row per snippet and
    hypothesis label with counts of key-child reference words matched (n), plus the totals."""
    print(f"\n== {title} ==")
    for grp in ["18 months or less", "over 18 months", "all ages"]:
        d = wd if grp == "all ages" else wd[wd.grp == grp]
        s = d[d.cls != "outside"]
        if not len(s):
            continue
        sh = s.cls.value_counts(normalize=True).reindex(CLASSES).fillna(0)
        f = lambda x: (x.cls[x.cls != "outside"] == "correct").mean()
        lo, hi = boot(d, f, rng)
        print(f"{grp}: {len(s)} words labelled key child ({s.child.nunique()} children; {(d.cls == 'outside').sum()} more outside) | "
              f"correct {sh['correct']:.2f} [{lo:.2f}, {hi:.2f}] | adult said it {sh['adult said it']:.2f}, in adult speech "
              f"{sh['in adult speech']:.2f} | other child said it {sh['other child said it']:.2f}, in other child speech "
              f"{sh['in other child speech']:.2f} | no speaker {sh['no speaker']:.2f} | babble {sh['babble']:.2f}, "
              f"wrong word {sh['wrong word']:.2f}")
        r = ref if grp == "all ages" else ref[ref.grp == grp]
        tot = r.total.sum()
        fr = lambda x: x.as_key.sum() / max(x.total.sum(), 1)
        lo, hi = boot(r, fr, rng)
        print(f"   words the coders heard from the key child: {tot} | transcribed and labelled key child {r.as_key.sum() / max(tot, 1):.2f} "
              f"[{lo:.2f}, {hi:.2f}], transcribed with another label {r.as_other.sum() / max(tot, 1):.2f}, "
              f"not transcribed {1 - (r.as_key.sum() + r.as_other.sum()) / max(tot, 1):.2f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--tol", type=float, default=1.5)
    a = ap.parse_args()
    G = a.work / "gold"
    rng = np.random.default_rng(1)

    # ---- the two sheets, with age and child from the sample lists
    d1 = read_xlsx(G / "r1" / "sampled_transcripts.xlsx")["all_extract"]
    d1 = d1[d1.annotate_speaker.str.strip() != ""].copy()
    d1["file"] = norm(d1.filename).replace("", np.nan).ffill()
    S1 = pd.read_csv(G / "sample_r1.csv", dtype=str)
    S1["file"] = norm(S1.filename)
    d1 = d1.merge(S1[["file", "sub_id", "age_during_video", "start_time", "end_time"]].rename(
        columns={"start_time": "w0", "end_time": "w1"}), on="file", how="left")
    d1["age"], d1["child"], d1["rnd"] = d1.age_during_video.astype(float), d1.sub_id, 1
    d2 = read_xlsx(G / "r2" / "ccn_sampled_transcripts.xlsx")["ccn_sampled_transcripts"]
    d2 = d2[d2.annotate_speaker.str.strip() != ""].copy()
    d2["file"] = norm(d2.file)
    S2 = pd.read_csv(G / "sample_r2.csv", dtype=str)
    key2 = max(["filename", "video_name", "old_name", "Upload_fname"], key=lambda c: d2.file.isin(set(norm(S2[c]))).sum())
    S2["file"] = norm(S2[key2])
    names2 = {c: norm(S2[c].fillna("")) for c in ["filename", "video_name", "old_name", "Upload_fname"]}
    fix = {}
    for f in d2.file.unique():
        if f in set(S2.file):
            continue
        hits = {i for c, col in names2.items() for i, nm in enumerate(col) if len(nm) > 8 and (f.startswith(nm) or nm.startswith(f))}
        if len(hits) == 1:
            fix[f] = S2.file.iloc[hits.pop()]
    d2["file"] = d2.file.replace(fix)
    d2 = d2.merge(S2[["file", "subject_id", "age_in_days_during_video", "start_time", "end_time"]].rename(
        columns={"start_time": "w0", "end_time": "w1"}).drop_duplicates("file"), on="file", how="left")
    d2["age"], d2["child"], d2["rnd"] = d2.age_in_days_during_video.astype(float) / 30.44, "r2_" + d2.subject_id.astype(str), 2
    cols = ["rnd", "file", "start_time", "end_time", "text", "speaker", "annotate_text", "annotate_speaker", "age", "child", "w0", "w1"]
    d = pd.concat([d1[cols], d2[cols]], ignore_index=True)
    print(f"rows: round 1 {len(d1)} (age found for {d1.age.notna().sum()}), round 2 {len(d2)} (age found for {d2.age.notna().sum()}, "
          f"matched on {key2})")
    d = d[d.age.notna()].copy()
    for c in ["start_time", "end_time", "w0", "w1"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["asr"], d["hum"] = d.text.map(words), d.annotate_text.map(words)
    d["grp"] = np.where(d.age <= 18, "18 months or less", "over 18 months")
    d["human"], d["old"] = d.annotate_speaker.str.strip(), d.speaker.str.strip()
    k = d[d.human == "KCHI"]
    print(f"children {d.child.nunique()}, snippets {d.file.nunique()}; coder key-child utterances {len(k)}, of which no words "
          f"{(k.hum.map(len) == 0).sum()}; by age group: "
          + "; ".join(f"{g}: {len(x)} utterances, {(x.hum.map(len) == 0).mean():.2f} without words" for g, x in k.groupby("grp")))

    # earlier check: did the time-and-order match used before the text arrived pick the right snippets?
    try:
        gl = pd.read_csv(G / "gold_labels.csv")
        gl = gl[(gl["round"] == 1) & (gl.sample_row >= 0)]
        truth = d1.reset_index(drop=True).file
        ok = (S1.file.iloc[gl.sample_row.to_numpy()].to_numpy() == truth.iloc[gl.row.to_numpy()].to_numpy()).mean()
        print(f"check: earlier time-and-order snippet match was right for {ok:.3f} of {len(gl)} rows")
    except Exception as e:
        print("check of earlier match skipped:", type(e).__name__)

    def rows_of(x):
        return [dict(on=r.start_time, off=r.end_time, human=r.human, cnt=Counter(r.hum), n=len(r.hum)) for r in x.itertuples()]

    def run(dsub, hyp_of, tol, title):
        wd, ref, ad = [], [], Counter()
        for f, x in dsub.groupby("file"):
            hyp = hyp_of(f, x)
            if hyp is None:
                continue
            cls, hit = classify(hyp, rows_of(x), tol)
            g0, c0 = x.grp.iloc[0], x.child.iloc[0]
            wd += [(c, c0, g0) for c, h in zip(cls, hyp) if h[2] == "KCHI"]
            ad.update(c for c, h in zip(cls, hyp) if h[2] in AD)
            tot = int(x.hum[x.human == "KCHI"].map(len).sum())
            ref.append((c0, g0, tot, hit.get("KCHI", 0), sum(v for kk, v in hit.items() if kk != "KCHI")))
        wd = pd.DataFrame(wd, columns=["cls", "child", "grp"])
        ref = pd.DataFrame(ref, columns=["child", "grp", "total", "as_key", "as_other"])
        report(title, wd, ref, rng)
        n = sum(v for c, v in ad.items() if c != "outside")
        print(f"   check, words labelled adult: {n} scored | adult said it {ad['adult said it'] / max(n, 1):.2f}, in adult speech "
              f"{ad['in adult speech'] / max(n, 1):.2f}, key child said it {ad['correct'] / max(n, 1):.2f}, other "
              f"{1 - (ad['adult said it'] + ad['in adult speech'] + ad['correct']) / max(n, 1):.2f}; outside {ad['outside']}")
        return wd

    # ---- A. 2024 pipeline: ASR words of each row, matched within the row's own span
    def hyp24(f, x):
        return [(w_, (r.start_time + r.end_time) / 2, r.old) for r in x.itertuples() for w_ in r.asr]
    run(d, hyp24, 0.0, "A. 2024 pipeline, all snippets")

    # ---- B. 2026.1 on the same snippets
    A = pd.read_csv(OUT + "videos_airtable_2026-07-24.csv", dtype=str, low_memory=False)
    A["sid8"] = A.subject_id.astype(str).str.extract(r"(\d+)")[0].str.zfill(8)
    name2rec = {}
    for c in ["supersed_gcp_name_dec24", "superseded_gcp_name_feb25"]:
        x = A[A[c].notna()].assign(nm=lambda q: norm(q[c])).drop_duplicates("nm", keep=False)
        name2rec.update(dict(zip(x.nm, x.record_id)))
    k2 = A.drop_duplicates(["sid8", "gopro_video_id"], keep=False).set_index(["sid8", "gopro_video_id"]).record_id
    R = pd.read_csv(OUT + "release_index.tsv", sep="\t", dtype=str).drop_duplicates("rec_id", keep=False).set_index("rec_id").video_id
    files = pd.DataFrame({"file": d.file.unique()})
    files["rec"] = files.file.map(name2rec)
    fb = files.rec.isna()
    parts = files.file.str.split("_")
    files.loc[fb, "rec"] = [k2.get((p[0].zfill(8), p[1])) if len(p) > 1 else None for p in parts[fb]]
    files["video_id"] = files.rec.map(R)
    vid = dict(zip(files.file, files.video_id))
    t = pd.read_csv(OUT + "merged_transcripts_parsed.csv",
                    usecols=["video_id", "token_id", "token", "token_start_time", "token_end_time", "speaker"],
                    dtype={"video_id": str, "token": str, "speaker": str}, low_memory=False)
    t = t[t.video_id.isin(set(files.video_id.dropna()))].drop_duplicates(["video_id", "token_id"])
    for c in ["token_start_time", "token_end_time"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t = t.dropna(subset=["token_start_time", "token_end_time"])
    t["mid"] = (t.token_start_time + t.token_end_time) / 2
    t["lab"] = t.speaker.fillna("NA").replace({"OCH": "CHI", "unknown": "NA"})
    tv = {v: x for v, x in t.groupby("video_id")}
    have = {f for f, v in vid.items() if v in tv}
    print(f"\nsnippets {len(files)}: mapped to a 2026.1 video {files.video_id.notna().sum()}, with a 2026.1 transcript {len(have)}")
    dm = d[d.file.isin(have)]

    def hyp26(f, x):
        tt = tv[vid[f]]
        tt = tt[(tt.mid >= x.w0.iloc[0]) & (tt.mid < x.w1.iloc[0])]
        return [(w_, r.mid, r.lab) for r in tt.itertuples() for w_ in words(r.token)]
    run(dm, hyp24, 0.0, "B1. 2024 pipeline, snippets that are in 2026.1")
    for tol in sorted({0.5, a.tol, 3.0}):
        run(dm, hyp26, tol, f"B2. 2026.1, same snippets, match within {tol} s")

    n24 = sum(len(r.asr) for r in dm.itertuples() if r.old == "KCHI")
    n26 = sum(sum(1 for h in hyp26(f, x) if h[2] == "KCHI") for f, x in dm.groupby("file"))
    print(f"\nwords labelled key child in these snippets: 2024 pipeline {n24}, 2026.1 {n26}")


if __name__ == "__main__":
    main()
