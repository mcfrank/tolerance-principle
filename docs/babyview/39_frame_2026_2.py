"""2026.2 transcripts: coverage, the speaker-rule fix, and the judge frame for the whole release.

Run on ccn2 (prints counts only; the frame is private). 2026.2 = 2026.1's recordings plus the ones
tagged 2026.2 in the registry. Its transcripts come in two tables from the transcription pipeline
(tanawm), both labelled with the fixed overlap rule (bvtx/align.py: a word takes the voice type of
the VTC segment that overlaps it most; up to 2026.1 the overlap was miscomputed as 0, so a word
touching several segments took whichever sorted first):
  FIX1  2026.1's words, relabelled        NEW  the recordings new in 2026.2
Sections: (1) coverage of NEW against the 2026.2 index and registry; (2) what the fix changes in
2026.1's labels, in the earlier judge frame, and in the coded listening batches; (3) key-child word
rates by age, FIX1 against NEW; (4) the frame, <work>/judge/frame_2026_2.csv.gz (item, video_id,
token_id, on, off, word, part, age, mp3), same filters and item ids as 35_judge_scale.py --build-frame.

Usage: python 39_frame_2026_2.py --work /data2/mcfrank/tp_babyview [--no-frame]
"""

import argparse
import importlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
S = importlib.import_module("37_second_coder")
R1, R2 = "/ccn2b/dataset/babyview/2026.1", "/ccn2b/dataset/babyview/2026.2"
OLD = f"{R1}/outputs/merged_transcripts_parsed.csv"
FIX1 = "/data2/tanawm/bv2026.1/relabel/fixed/merged_transcripts_parsed_2026.1.csv"
NEW = "/data2/tanawm/bv2026.2/transcription/fixed/merged_transcripts_parsed.csv"
COLS = ["video_id", "token_id", "token", "token_start_time", "token_end_time", "speaker", "score", "spacy_is_alpha"]
EDGES, BANDS = [0, 12, 18, 22, 26, 30, 99], ["<12", "12-18", "18-22", "22-26", "26-30", "30+"]
USD_PER_1000 = 1.85  # Argon, 8 words per call, 3 s either side (38_other_child_pilot.py)


def load(p):
    t = pd.read_csv(p, usecols=COLS, dtype={"video_id": str, "token": str, "speaker": str}, low_memory=False)
    assert not t.duplicated(["video_id", "token_id"]).any()  # one row per word
    t["alpha"] = t.spacy_is_alpha.astype(str).str.lower() == "true"
    for c, s in [("on", "token_start_time"), ("off", "token_end_time"), ("score", "score")]:
        t[c] = pd.to_numeric(t[s], errors="coerce")
    return t.drop(columns=["spacy_is_alpha", "token_start_time", "token_end_time"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--no-frame", action="store_true")
    a = ap.parse_args()
    W = a.work
    old, fix, new = load(OLD), load(FIX1), load(NEW)
    assert len(old) == len(fix) and (old.video_id.values == fix.video_id.values).all() and (old.token_id.values == fix.token_id.values).all()
    ri1 = pd.read_csv(f"{R1}/outputs/release_index.tsv", sep="\t", dtype=str)
    ri2 = pd.read_csv(f"{R2}/outputs/release_index.tsv", sep="\t", dtype=str)
    reg = pd.read_csv(W / "judge/r2026_2/videos_airtable_2026-12-07.csv", dtype=str, low_memory=False)
    reg["dur"] = pd.to_numeric(reg.duration_sec, errors="coerce")
    reg["age"] = (pd.to_datetime(reg.date, errors="coerce") - pd.to_datetime(reg.date_birth_rounded, errors="coerce")).dt.days / 30.44
    m = ri2.merge(reg[["unique_video_id", "dur", "age", "status"]], left_on="rec_id", right_on="unique_video_id", how="left")
    m["part"] = np.where(m.video_id.isin(set(ri1.video_id)), "2026.1", "new")
    vo, vn = set(fix.video_id), set(new.video_id)
    m["tx"] = m.video_id.isin(vo | vn)
    m["band"] = pd.cut(m.age, EDGES, right=False, labels=BANDS)

    print("== 1. coverage")
    print(f"2026.2 index {len(m)} recordings ({m.subject_id.nunique()} children, {m.dur.sum() / 3600:.0f} h); registry match {m.unique_video_id.notna().sum()}; age known {m.age.notna().sum()}")
    for p, d in m.groupby("part"):
        print(f"  {p}: {len(d)} recordings, {d.subject_id.nunique()} children, {d.dur.sum() / 3600:.0f} h; transcribed {d.tx.sum()} ({d[d.tx].dur.sum() / 3600:.0f} h); "
              f"not transcribed {(~d.tx).sum()} ({d[~d.tx].dur.sum() / 3600:.1f} h)")
    print(f"  NEW table: {len(new)} words, {len(vn)} recordings; outside the 2026.2 index {len(vn - set(m.video_id))}; also in 2026.1 {len(vn & vo)}")
    print("  new recordings not transcribed, by registry status:", m[(m.part == "new") & ~m.tx].status.value_counts().to_dict())

    print("== 2. the speaker-rule fix in 2026.1")
    w = old[old.alpha].assign(new=fix.speaker[old.alpha].values)
    print(f"alphabetic words {len(w)}; relabelled {(w.speaker != w.new).sum()} ({(w.speaker != w.new).mean():.1%})")
    print(pd.crosstab(w.speaker, w.new, rownames=["old"], colnames=["fixed"]).to_string())
    ko, kn = w.speaker == "KCHI", w.new == "KCHI"
    print(f"key child: old {ko.sum()}, fixed {kn.sum()}; lost {(ko & ~kn).sum()} ({(ko & ~kn).sum() / ko.sum():.1%} of old); gained {(~ko & kn).sum()} ({(~ko & kn).sum() / kn.sum():.1%} of fixed)")
    print("  lost go to:", w[ko & ~kn].new.value_counts(normalize=True).round(2).to_dict(), "; gained come from:", w[~ko & kn].speaker.value_counts(normalize=True).round(2).to_dict())
    lab = fix.set_index(["video_id", "token_id"]).speaker
    at = lambda d: lab.reindex(pd.MultiIndex.from_frame(d[["video_id", "token_id"]])).values == "KCHI"
    fr = pd.read_csv(W / "judge/frame.csv.gz", dtype={"video_id": str})
    print(f"earlier judge frame: {len(fr)} words, still key child {at(fr).sum()} ({at(fr).mean():.1%})")
    k = pd.read_csv(W / "listening/batch4/key.csv", dtype={"video_id": str})
    k["kept"] = at(k)
    conf = {}
    for line in open(W / "judge/other/base_k8.jsonl"):
        r = json.loads(line)
        conf[r["item"]] = r.get("conf")
    k["acc"] = pd.to_numeric(k.clip_id.map(conf), errors="coerce") >= 50
    print(f"batch 4: {len(k)} clips, still key child {k.kept.sum()} ({k.kept.mean():.0%}); the other {(~k.kept).sum()} become",
          lab.reindex(pd.MultiIndex.from_frame(k.loc[~k.kept, ["video_id", "token_id"]])).value_counts().to_dict())
    u = k[k.age >= 18]
    print(f"  18+ months (unselected): judge accepts {u[u.kept].acc.mean():.0%} of kept (n {u.kept.sum()}), {u[~u.kept].acc.mean():.0%} of lost (n {(~u.kept).sum()})")
    c = S.code(pd.read_csv(W / "listening/coded_batch4_AE.csv")).merge(k[["clip_id", "kept", "age"]], on="clip_id")
    print(f"  coder AE: kept {c.kept.sum()} clips, {int(c[c.kept].y.sum())} target-child words; lost {(~c.kept).sum()} clips, {int(c[~c.kept].y.sum())} target-child words")

    print("== 3. key-child words per hour by age (alphabetic), fixed 2026.1 against new")
    fa, na = fix[fix.alpha], new[new.alpha]
    hrs = m[m.tx].groupby(["part", "band"], observed=False).dur.sum() / 3600
    band = m.set_index("video_id").band
    rows = []
    for p, t in [("2026.1", fa), ("new", na)]:
        kc = t[t.speaker == "KCHI"]
        n = kc.groupby(kc.video_id.map(band), observed=False).size()
        allw = t.groupby(t.video_id.map(band), observed=False).size()
        for b in BANDS:
            rows.append((p, b, round(hrs.get((p, b), 0)), int(n.get(b, 0)), round(n.get(b, 0) / max(hrs.get((p, b), 0), 1e-9)) if hrs.get((p, b), 0) > 5 else None,
                         round(allw.get(b, 0) / max(hrs.get((p, b), 0), 1e-9)) if hrs.get((p, b), 0) > 5 else None))
        print(f"  {p}: all words/h {len(t) / hrs[p].sum():.0f}; key-child share {len(kc) / len(t):.3f}; mean ASR score {t.score.mean():.3f}, key child {kc.score.mean():.3f}")
    print(pd.DataFrame(rows, columns=["part", "age", "hours", "kchi_words", "kchi_per_h", "all_per_h"]).to_string(index=False))

    print("== 4. frame")
    t = pd.concat([fix.assign(part="2026.1"), new.assign(part="new")], ignore_index=True)
    t = t[t.speaker == "KCHI"]
    n0 = len(t)
    t = t[t.alpha & t.on.notna() & t.off.notna() & (t.off > t.on)]
    n1 = len(t)
    t = t[t.off - t.on <= 3]
    t["word"] = t.token.str.lower().str.strip(" .,!?\"'")
    t = t[t.word.notna() & (t.word != "")]
    t = t[t.video_id.isin(set(m.video_id))]
    t["age"] = t.video_id.map(m.set_index("video_id").age).round(1)
    t["band"] = pd.cut(t.age, EDGES, right=False, labels=BANDS)
    t["subj"] = t.video_id.str.split("_").str[0]
    have = {v: os.path.exists(f"{R1}/mp3/{v.split('_')[0]}/{v}.mp3") for v in t.video_id.unique()}
    t["mp3"] = t.video_id.map(have)
    t["item"] = t.video_id + "|" + t.token_id.astype(str)
    print(f"key-child-labelled words {n0}; alphabetic with times {n1}; 3 s or shorter, in the 2026.2 index {len(t)} ({t.subj.nunique()} children, {t.video_id.nunique()} recordings)")
    g = t.groupby(["part", "band"], observed=False).agg(words=("item", "size"), children=("subj", "nunique"), audio_on_ccn2=("mp3", "sum")).reset_index()
    g["usd"] = (g.words * USD_PER_1000 / 1000).round(0)
    print(g.to_string(index=False))
    print(f"age unknown: {t.age.isna().sum()} words")
    for lab_, d in [("all", t), ("12+ months", t[t.age >= 12]), ("18+ months", t[t.age >= 18])]:
        print(f"  {lab_}: {len(d)} words, about ${len(d) * USD_PER_1000 / 1000:,.0f} at ${USD_PER_1000} per 1,000; audio on ccn2 for {d.mp3.sum()} ({d.mp3.mean():.0%})")
    done = set(fr.item)
    print(f"  in the earlier 2026.1 frame: {t.item.isin(done).sum()}; new to the frame: {(~t.item.isin(done)).sum()}")
    if not a.no_frame:
        out = W / "judge/frame_2026_2.csv.gz"
        t.sample(frac=1, random_state=7)[["item", "video_id", "token_id", "on", "off", "word", "part", "age", "mp3"]].to_csv(out, index=False)
        os.chmod(out, 0o600)
        print("wrote", out.name)


if __name__ == "__main__":
    main()
