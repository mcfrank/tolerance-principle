"""List every recording of the selected children for the full BabAR run (pilot 2).

Run on ccn2 (needs id_key.csv from 02_build_tokens.py). Writes, in --work/p2:
  list.tsv            video_id, age_month, mp3   (shuffled, so shards and partial runs are
                      representative)
  orig_segments.csv   the existing transcript's KCHI stretches (consecutive KCHI tokens
                      within one utterance), same definition as 05_babar_alt.py
Both hold recording ids and stay on ccn2. Prints aggregates only.
"""

import argparse
import os

import pandas as pd

BV = "/ccn2b/dataset/babyview/2026.1"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    out = os.path.join(a.work, "p2")
    os.makedirs(out, exist_ok=True)

    key = pd.read_csv(os.path.join(a.work, "id_key.csv"))
    subj = set("S" + key.subject_num.astype(str).str.zfill(8))
    t = pd.read_csv(f"{BV}/outputs/merged_transcripts_parsed.csv",
                    usecols=["video_id", "utterance_id", "token_start_time", "token_end_time", "speaker"],
                    dtype=str)
    t = t[t.video_id.str.split("_").str[0].isin(subj)].copy()

    v = t.groupby("video_id").agg(n=("speaker", "size"),
                                  kchi=("speaker", lambda s: (s == "KCHI").sum())).reset_index()
    v["subject_id"] = v.video_id.str.split("_").str[0]
    d = pd.read_csv("/ccn2a/dataset/babyview/demogs.csv", encoding="utf-8-sig")
    dob = dict(zip(d.subject_id, pd.to_datetime(d.date_birth_rounded, errors="coerce")))
    v["age_month"] = ((pd.to_datetime(v.video_id.str.split("_").str[1], errors="coerce")
                       - v.subject_id.map(dob)).dt.days / 30.44).round(2)
    v["mp3"] = [f"{BV}/mp3/{s}/{vid}.mp3" for s, vid in zip(v.subject_id, v.video_id)]
    ok = v.mp3.map(os.path.exists) & v.age_month.notna()
    print(f"recordings with transcript: {len(v)}; with mp3 and age: {ok.sum()} "
          f"({v.n[ok].sum() / v.n.sum():.3f} of tokens)")
    v = v[ok].sample(frac=1, random_state=a.seed)
    gb = v.mp3.map(os.path.getsize).sum() / 1e9
    band = pd.cut(v.age_month, [0, 10, 14, 18, 22, 26, 30, 99], right=False)
    print(v.groupby(band, observed=True).agg(recs=("video_id", "size"), kids=("subject_id", "nunique"),
                                             tokens=("n", "sum"), kchi_tok=("kchi", "sum")))
    print(f"children: {v.subject_id.nunique()}  mp3 total: {gb:.1f} GB")
    v[["video_id", "age_month", "mp3"]].to_csv(os.path.join(out, "list.tsv"), sep="\t", index=False)

    t = t[t.video_id.isin(v.video_id)]
    for c in ["token_start_time", "token_end_time"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t = t.dropna(subset=["token_start_time", "token_end_time"]).sort_values(["video_id", "token_start_time"])
    t["is_k"] = t.speaker == "KCHI"
    t["run"] = ((t.is_k != t.is_k.shift()) | (t.utterance_id != t.utterance_id.shift())
                | (t.video_id != t.video_id.shift())).cumsum()
    seg = (t[t.is_k].groupby(["video_id", "run"])
           .agg(onset=("token_start_time", "min"), offset=("token_end_time", "max"),
                n_tok=("speaker", "size")).reset_index())
    seg = seg[seg.offset > seg.onset]
    seg.to_csv(os.path.join(out, "orig_segments.csv"), index=False)
    print("transcript KCHI stretches:", len(seg))


if __name__ == "__main__":
    main()
