"""Score the 2026.1 speaker labels against the BabyView paper's hand-labelled snippets.

The paper (arXiv 2406.10447) had two coders label the speaker of every ASR utterance in
30 s snippets. This takes round 1 of those labels (1,947 utterances, 25 children), finds the
same snippets in the 2026.1 transcripts, and asks who the human heard at each word that
2026.1 labels as the key child. Aggregates only; run on ccn2.

Inputs in <work>/gold (private):
  gold_labels.csv   round, row, run, sample_row, utterance_no, on, off, speaker, human
                    (label and time columns of the Drive sheet; sample_row is the snippet's row
                    in sample_r1.csv, matched by time and order, -1 if not unique)
  sample_r1.csv     the paper's sample list (file names, ages, snippet windows)
Old file names are mapped to 2026.1 video ids through the Airtable export.

A 2026.1 word is given the human label of the utterance row whose time span holds the
word's midpoint. The 2024 utterance times are coarse (often whole seconds), so words near a
boundary can land in the wrong row; the utterance-level table (majority label of the words
in each row) is less sensitive to that.

Usage: python 26_gold_rescore.py --work /data2/mcfrank/tp_babyview
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

OUT = "/ccn2b/dataset/babyview/2026.1/outputs/"
AD = {"FEM", "MAL"}


def norm(s):
    return s.astype(str).str.replace(r"\.(MP4|mp4)$", "", regex=True).str.strip()


def coarse(x):
    return x.where(~x.isin(AD), "adult")


def boot(d, fn, rng, B=2000):
    kids = d.child.unique()
    by = {k: g for k, g in d.groupby("child")}
    v = []
    for _ in range(B):
        s = pd.concat([by[k] for k in rng.choice(kids, len(kids))])
        x = fn(s)
        if np.isfinite(x):
            v.append(x)
    return np.percentile(v, [2.5, 97.5]) if v else (np.nan, np.nan)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    G = a.work / "gold"
    rng = np.random.default_rng(1)
    pd.set_option("display.width", 200)

    g = pd.read_csv(G / "gold_labels.csv", keep_default_na=False)
    g = g[(g["round"] == 1) & (g.sample_row >= 0)].copy()
    S = pd.read_csv(G / "sample_r1.csv", dtype=str).reset_index(names="sample_row")
    S["name"] = norm(S.filename)
    S["sid8"] = S.name.str.split("_").str[0].str.extract(r"(\d+)")[0].str.zfill(8)
    S["gopro"] = S.name.str.split("_").str[1]
    A = pd.read_csv(OUT + "videos_airtable_2026-07-24.csv", dtype=str, low_memory=False)
    A["name"] = norm(A.supersed_gcp_name_dec24.fillna(""))
    A["sid8"] = A.subject_id.astype(str).str.extract(r"(\d+)")[0].str.zfill(8)
    k1 = A[A.name != ""].drop_duplicates("name", keep=False).set_index("name").record_id
    k2 = A.drop_duplicates(["sid8", "gopro_video_id"], keep=False).set_index(["sid8", "gopro_video_id"]).record_id
    S["rec_id"] = S.name.map(k1)
    fb = S.rec_id.isna()
    S.loc[fb, "rec_id"] = [k2.get((s, v)) for s, v in zip(S.sid8[fb], S.gopro[fb])]
    R = pd.read_csv(OUT + "release_index.tsv", sep="\t", dtype=str)
    S["video_id"] = S.rec_id.map(R.drop_duplicates("rec_id", keep=False).set_index("rec_id").video_id)
    dur = S.rec_id.map(A.drop_duplicates("record_id").set_index("record_id").duration_sec).astype(float)
    S["dur_ok"] = (dur - S.duration.astype(float)).abs() < 2
    print(f"sample rows {len(S)}: Airtable record by name {(~fb).sum()}, by subject and camera id "
          f"{(fb & S.rec_id.notna()).sum()}, none {S.rec_id.isna().sum()}; in 2026.1 release {S.video_id.notna().sum()}; "
          f"of those, duration within 2 s of the 2024 file {S.dur_ok[S.video_id.notna()].sum()}")

    g = g.merge(S[["sample_row", "video_id", "sub_id", "age_during_video", "start_time", "end_time", "dur_ok"]], on="sample_row")
    g["age"] = g.age_during_video.astype(float)
    g["child"] = g.sub_id
    print(f"hand-labelled rows in uniquely matched snippets {len(g)}; in the 2026.1 release {g.video_id.notna().sum()}")
    g = g[g.video_id.notna() & g.dur_ok].copy()

    t = pd.read_csv(OUT + "merged_transcripts_parsed.csv",
                    usecols=["video_id", "token_id", "token_start_time", "token_end_time", "speaker", "spacy_is_alpha"],
                    dtype={"video_id": str, "speaker": str}, low_memory=False)
    t = t[t.video_id.isin(set(g.video_id))]
    for c in ["token_start_time", "token_end_time"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t["alpha"] = t.spacy_is_alpha.astype(str).str.lower() == "true"
    w = (t.groupby(["video_id", "token_id"], sort=False)
         .agg(on=("token_start_time", "first"), off=("token_end_time", "first"), lab=("speaker", "first"),
              alpha=("alpha", "any")).reset_index().dropna(subset=["on", "off"]))
    w = w[w.alpha]
    w["lab"] = w.lab.fillna("NA").replace({"OCH": "CHI", "unknown": "NA"})
    w["mid"] = (w.on + w.off) / 2
    g = g[g.video_id.isin(set(w.video_id))].copy()
    g["grp"] = np.where(g.age <= 18, "18 months or less", "over 18 months")
    print(f"scored: rows {len(g)}, snippets {g.groupby(['video_id', 'run']).ngroups}, children {g.child.nunique()} "
          f"({g[g.age <= 18].child.nunique()} at 18 months or less, {g[g.age > 18].child.nunique()} over)")

    # one record per distinct utterance span; human label 'mixed' if coders split the span between speakers
    u = (g.groupby(["video_id", "run", "on", "off"], sort=False)
         .agg(human=("human", lambda x: x.iloc[0] if x.nunique() == 1 else "mixed"),
              old=("speaker", "first"), age=("age", "first"), child=("child", "first"), grp=("grp", "first"))
         .reset_index())
    u["uid"] = range(len(u))
    recs = []
    for vid, uu in u.groupby("video_id"):
        ww = w[w.video_id == vid]
        m, lab = ww.mid.to_numpy(), ww.lab.to_numpy()
        for r in uu.itertuples():
            for x in lab[(m >= r.on) & (m < r.off)]:
                recs.append((r.uid, x))
    ws = pd.DataFrame(recs, columns=["uid", "lab"]).merge(u, on="uid")
    ws["h"], ws["l"] = coarse(ws.human), coarse(ws.lab)
    win = g.groupby(["video_id", "run"]).agg(a=("start_time", "first"), b=("end_time", "first")).astype(float).reset_index()
    n_win = sum(((w.video_id == r.video_id) & (w.mid >= r.a) & (w.mid < r.b)).sum() for r in win.itertuples())
    print(f"2026.1 words in the snippet windows {n_win}; inside a hand-labelled utterance {len(ws)} "
          f"({len(ws) / max(n_win, 1):.2f}); utterances with at least one 2026.1 word "
          f"{ws.uid.nunique()} of {len(u)}")

    print("\n== A. Words 2026.1 labels as the key child: who the human heard ==")
    for grp, d in list(ws.groupby("grp")) + [("all ages", ws)]:
        k = d[d.lab == "KCHI"]
        sh = k.h.value_counts(normalize=True).reindex(["KCHI", "CHI", "adult", "NA", "mixed"]).fillna(0)
        f = lambda s: (s.h[s.lab == "KCHI"] == "KCHI").mean()
        lo, hi = boot(d, f, rng)
        print(f"{grp}: {len(k)} words, {k.child.nunique()} children | key child {sh.KCHI:.2f} [{lo:.2f}, {hi:.2f}], "
              f"other child {sh.CHI:.2f}, adult {sh.adult:.2f}, none {sh.NA:.2f}, split utterance {sh.mixed:.2f}")

    print("\n== B. Words inside utterances the human gave to the key child: 2026.1 label ==")
    for grp, d in list(ws.groupby("grp")) + [("all ages", ws)]:
        k = d[d.h == "KCHI"]
        sh = k.l.value_counts(normalize=True).reindex(["KCHI", "CHI", "adult", "NA"]).fillna(0)
        f = lambda s: (s.l[s.h == "KCHI"] == "KCHI").mean()
        lo, hi = boot(d, f, rng)
        hu = u[(u.human == "KCHI") & (u.grp == grp)] if grp != "all ages" else u[u.human == "KCHI"]
        print(f"{grp}: {len(k)} words | key child {sh.KCHI:.2f} [{lo:.2f}, {hi:.2f}], other child {sh.CHI:.2f}, "
              f"adult {sh.adult:.2f}, unlabelled {sh.NA:.2f} | human key-child utterances {len(hu)}, "
              f"with no 2026.1 word {(~hu.uid.isin(ws.uid)).sum()}")

    print("\n== C. Utterance level: 2024 label and 2026.1 majority label against the human ==")
    maj = ws.groupby("uid").lab.agg(lambda x: x.value_counts().index[0])
    u["new"] = u.uid.map(maj).fillna("no words")
    for grp, d in list(u.groupby("grp")) + [("all ages", u)]:
        for name, col in [("2024 pipeline", "old"), ("2026.1", "new")]:
            tp = ((d[col] == "KCHI") & (d.human == "KCHI")).sum()
            pred, act = (d[col] == "KCHI").sum(), (d.human == "KCHI").sum()
            fp = lambda s, c=col: ((s[c] == "KCHI") & (s.human == "KCHI")).sum() / max((s[c] == "KCHI").sum(), 1)
            fr = lambda s, c=col: ((s[c] == "KCHI") & (s.human == "KCHI")).sum() / max((s.human == "KCHI").sum(), 1)
            (pl, ph), (rl, rh) = boot(d, fp, rng), boot(d, fr, rng)
            wrong = coarse(d.human[d[col] == "KCHI"]).value_counts(normalize=True).reindex(["CHI", "adult", "NA", "mixed"]).fillna(0)
            print(f"{grp}, {name}: labelled key child {pred}, human key child {act} | precision {tp / max(pred, 1):.2f} "
                  f"[{pl:.2f}, {ph:.2f}], recall {tp / max(act, 1):.2f} [{rl:.2f}, {rh:.2f}] | errors: adult {wrong.adult:.2f}, "
                  f"other child {wrong.CHI:.2f}, none {wrong.NA:.2f}, split {wrong.mixed:.2f}")

    print("\n== D. Alignment check: words inside utterances the human gave to an adult ==")
    k = ws[ws.h == "adult"]
    print(f"{len(k)} words: 2026.1 adult {(k.l == 'adult').mean():.2f}, key child {(k.l == 'KCHI').mean():.2f}, "
          f"other child {(k.l == 'CHI').mean():.2f}, unlabelled {(k.l == 'NA').mean():.2f}")
    ws.drop(columns=["h", "l"]).to_csv(G / "rescore_words.csv", index=False)


if __name__ == "__main__":
    main()
