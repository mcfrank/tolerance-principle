"""Third listening batch: in homes with another child, whose voice is the child-labelled token?

Run on ccn2. Sampling frame: tokens the existing transcript labels KCHI, of CDI checklist
verbs, in recordings at 22+ months, from children in multi-child homes (the VTC rerun's
other-child share of all child speech is --och-share or more; see 22_aim1_siblings.py).

Strata (coders see neither):
  I_flagged     60 tokens with other-child (OCH) speech in the VTC rerun overlapping the token
                (+/- 0.25 s)
  J_unflagged   60 tokens without
Random within stratum, with at most 2 tokens per child and verb and a cap per child. Tokens
longer than 3 s and tokens already in batches 1 and 2 are left out. Clips carry --ctx s of
context on each side (default 5 s), longer than the earlier batches, so that a coder can
compare voices.

Outputs in --out (protected audio and transcript words; they stay on ccn2 unless Mike moves
them to the Stanford Drive folder):
  clips/s###.wav   16 kHz mono
  sheet.csv        coder-facing: speaker and other_child_in_clip only; shuffled; no stratum or age
  key.csv          clip -> stratum, child, age, verb, rerun measures (not for coders)
Prints counts only.

Usage: python 24_listening_speaker.py --work /data2/mcfrank/tp_babyview \
           --out /data2/mcfrank/tp_babyview/listening/batch3
"""

import argparse
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

BV = "/ccn2b/dataset/babyview/2026.1"


def draw(df, n, seed):
    df = df.sample(frac=1, random_state=seed)
    df = df.groupby(["child_id", "lemma"]).head(2)
    cap = int(np.ceil(1.5 * n / df.child_id.nunique()))
    return df.groupby("child_id").head(cap).head(n)


def overlap(on, off, lo, hi):
    """Seconds of the segments (arrays on, off) inside each window [lo, hi] (arrays)."""
    return (np.minimum(off[None, :], hi[:, None]) - np.maximum(on[None, :], lo[:, None])).clip(min=0).sum(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ctx", type=float, default=5.0)
    ap.add_argument("--seed", type=int, default=21)
    ap.add_argument("--min-age", type=float, default=22)
    ap.add_argument("--och-share", type=float, default=0.10)
    ap.add_argument("--n", type=int, default=60, help="clips per stratum")
    ap.add_argument("--double", type=float, default=0.25)
    a = ap.parse_args()
    W, P2 = a.work, a.work / "p2"
    rng = np.random.default_rng(a.seed)

    v = pd.read_csv(P2 / "aim1_video.csv")
    c = v.groupby("child_id")[["kchi_sec", "och_sec"]].sum()
    c["share"] = c.och_sec / (c.och_sec + c.kchi_sec)
    multi = set(c.index[c.share >= a.och_share])
    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    age, mp3 = dict(zip(lst.video_id, lst.age_month)), dict(zip(lst.video_id, lst.mp3))
    lex = pd.read_csv(W / "verb_lexicon.csv")
    cdi_verbs = set(lex.lemma[lex.cdi_checklist == 1])

    t = pd.read_csv(f"{BV}/outputs/merged_transcripts_parsed.csv",
                    usecols=["video_id", "token", "token_start_time", "token_end_time", "speaker",
                             "spacy_token_lemma", "spacy_pos", "spacy_is_punct"], dtype=str)
    t = t[t.video_id.isin(age) & (t.speaker == "KCHI") & (t.spacy_is_punct.str.lower() != "true")
          & t.spacy_pos.isin(["VERB", "AUX"])].copy()
    t["lemma"] = t.spacy_token_lemma.str.lower()
    t = t[t.lemma.isin(cdi_verbs)]
    for col in ["token_start_time", "token_end_time"]:
        t[col] = pd.to_numeric(t[col], errors="coerce")
    t = t.dropna(subset=["token_start_time", "token_end_time"])
    t["dur"] = t.token_end_time - t.token_start_time
    t["child_id"] = t.video_id.str.split("_").str[0].map(cid)
    t["age"] = t.video_id.map(age)
    m = t[t.child_id.isin(multi) & (t.age >= a.min_age)].copy()
    n_long = int((m.dur > 3).sum())
    m = m[(m.dur > 0) & (m.dur <= 3)]
    seen = set()
    for old in [W / "listening" / "key.csv", W / "listening" / "batch2" / "key.csv"]:
        if old.exists():
            o = pd.read_csv(old, usecols=["video_id", "token_start_time"])
            seen |= set(zip(o.video_id, o.token_start_time.round(2)))
    m = m[[(vid, round(s, 2)) not in seen for vid, s in zip(m.video_id, m.token_start_time)]]

    parts = []
    for vid, g in m.groupby("video_id"):
        f = P2 / "seg" / f"{vid}.csv"
        if not f.exists():
            continue
        s = pd.read_csv(f, usecols=["label", "onset", "offset"])
        o, k = s[s.label == "OCH"], s[s.label == "KCHI"]
        st, en = g.token_start_time.to_numpy(), g.token_end_time.to_numpy()
        mid = (st + en) / 2
        parts.append(g.assign(och_at_token=overlap(o.onset.to_numpy(), o.offset.to_numpy(), st - 0.25, en + 0.25),
                              och_15=overlap(o.onset.to_numpy(), o.offset.to_numpy(), mid - 15, mid + 15),
                              kchi_at_token=overlap(k.onset.to_numpy(), k.offset.to_numpy(), st, en)))
    m = pd.concat(parts)
    m["flag"] = m.och_at_token > 0
    m["rerun_kchi"] = m.kchi_at_token > 0
    print(f"multi-child homes: {len(multi)} children; with CDI-verb tokens at {a.min_age:g}+ months: "
          f"{m.child_id.nunique()} (tokens over 3 s left out: {n_long})")
    print("sampling frame")
    print(m.groupby("flag").agg(tokens=("dur", "size"), children=("child_id", "nunique"), verbs=("lemma", "nunique"),
                                rerun_says_key_child=("rerun_kchi", "mean")).round(2).to_string())
    pc = m.groupby("child_id").flag.mean()
    print(f"share of tokens flagged: {m.flag.mean():.3f} overall; per child {pc.min():.2f} to {pc.max():.2f}")

    p = pd.concat([draw(m[m.flag], a.n, a.seed).assign(stratum="I_flagged"),
                   draw(m[~m.flag], a.n, a.seed + 1).assign(stratum="J_unflagged")])
    p = p.sample(frac=1, random_state=a.seed).reset_index(drop=True)
    p["clip_id"] = [f"s{i:03d}" for i in range(1, len(p) + 1)]
    print("\nsample")
    print(p.groupby("stratum").agg(clips=("dur", "size"), children=("child_id", "nunique"),
                                   verbs=("lemma", "nunique"),
                                   max_per_child=("child_id", lambda s: s.value_counts().max()),
                                   median_age=("age", "median"), rerun_says_key_child=("rerun_kchi", "mean"),
                                   och_within_15s=("och_15", lambda s: (s > 0).mean())).round(2).to_string())

    (a.out / "clips").mkdir(parents=True, exist_ok=True)
    p["clip_start"] = (p.token_start_time - a.ctx).clip(lower=0)
    p["clip_end"] = p.token_end_time + a.ctx
    for r in p.itertuples():
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", mp3[r.video_id],
                        "-ss", f"{r.clip_start:.3f}", "-to", f"{r.clip_end:.3f}", "-ac", "1", "-ar", "16000",
                        str(a.out / "clips" / f"{r.clip_id}.wav")], check=True)

    sheet = pd.DataFrame({
        "clip_id": p.clip_id,
        "file": "clips/" + p.clip_id + ".wav",
        "target_start_s": (p.token_start_time - p.clip_start).round(2),
        "target_end_s": (p.token_end_time - p.clip_start).round(2),
        "double_code": rng.random(len(p)) < a.double,
        "asr_word": p.token.str.lower().str.strip(" .,!?\"'"),
        "speaker": "", "other_child_in_clip": "", "coder": "", "notes": ""})
    sheet.to_csv(a.out / "sheet.csv", index=False)
    p[["clip_id", "stratum", "video_id", "child_id", "age", "lemma", "token", "och_at_token", "och_15",
       "rerun_kchi", "token_start_time", "token_end_time"]].to_csv(a.out / "key.csv", index=False)
    sizes = [f.stat().st_size for f in (a.out / "clips").glob("s*.wav")]
    print(f"\nclips written: {len(sizes)}; double-coded: {int(sheet.double_code.sum())}; "
          f"median clip length {np.median(sizes) / 32000:.1f} s; total {sum(sizes) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
