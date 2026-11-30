"""Second listening batch: are child-labelled tokens of verbs the parent has NOT ticked real?

Run on ccn2. Sampling frame: tokens the existing transcript labels KCHI, of CDI checklist
verbs, in recordings from 2 months before to 3 months after a CDI given at 22+ months. Each
token takes the ticked / unticked status of its verb at the nearest such CDI.

Strata (coders see neither):
  G_unticked   60 tokens of verbs the parent did not tick
  H_ticked     40 tokens of verbs the parent ticked (comparison)
Random within stratum, with at most 2 tokens per child and verb and a cap per child, so that
no single child or verb dominates. Tokens longer than 3 s are left out.

Outputs in --out (protected audio and transcript words; they stay on ccn2 unless Mike moves
them to the Stanford Drive folder):
  clips/u###.wav   target word with --ctx s of context on each side (16 kHz mono)
  sheet.csv        coder-facing, same columns as the first batch; shuffled; no stratum or age
  key.csv          clip -> stratum, verb, CDI status, counts, rerun labels (not for coders)
Prints counts only.

Usage: python 18_listening_unticked.py --work /data2/mcfrank/tp_babyview \
           --out /data2/mcfrank/tp_babyview/listening/batch2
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


def rerun_labels(p2, vid, mid):
    """Which VTC 2.0 rerun labels cover time `mid` in recording `vid`."""
    labs = set()
    f = p2 / "vtc_rttm" / f"{vid}.rttm"
    if f.exists():
        for line in open(f):
            s = line.split()
            if len(s) >= 8 and float(s[3]) <= mid <= float(s[3]) + float(s[4]):
                labs.add(s[7])
    return labs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ctx", type=float, default=1.5)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--min-age", type=int, default=22)
    ap.add_argument("--double", type=float, default=0.2)
    a = ap.parse_args()
    W, P2 = a.work, a.work / "p2"
    rng = np.random.default_rng(a.seed)

    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    age, mp3 = dict(zip(lst.video_id, lst.age_month)), dict(zip(lst.video_id, lst.mp3))
    lex = pd.read_csv(W / "verb_lexicon.csv")
    cdi_verbs = set(lex.lemma[lex.cdi_checklist == 1])

    ci = pd.read_csv(W / "export" / "cdi_items.csv", dtype={"value": str})
    ci = ci[(ci.item_kind == "word") & (ci.category == "action_words") & (ci.age_month >= a.min_age)].copy()
    ci["lemma"] = ci.item_definition.str.replace(" (action)", "", regex=False).str.strip()
    ci["ticked"] = ci.value == "produces"
    ci = ci.groupby(["child_id", "age_month", "lemma"]).ticked.any().reset_index()
    adm = ci[["child_id", "age_month"]].drop_duplicates()

    t = pd.read_csv(f"{BV}/outputs/merged_transcripts_parsed.csv",
                    usecols=["video_id", "token", "token_start_time", "token_end_time", "speaker",
                             "spacy_token_lemma", "spacy_pos", "spacy_is_punct"], dtype=str)
    t = t[t.video_id.isin(age) & (t.speaker == "KCHI") & (t.spacy_is_punct.str.lower() != "true")
          & t.spacy_pos.isin(["VERB", "AUX"])].copy()
    t["lemma"] = t.spacy_token_lemma.str.lower()
    t = t[t.lemma.isin(cdi_verbs)]
    for c in ["token_start_time", "token_end_time"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t = t.dropna(subset=["token_start_time", "token_end_time"])
    t["dur"] = t.token_end_time - t.token_start_time
    t["child_id"] = t.video_id.str.split("_").str[0].map(cid)
    t["age"] = t.video_id.map(age)
    t["tok_id"] = np.arange(len(t))

    m = t.merge(adm, on="child_id")
    m = m[(m.age >= m.age_month - 2) & (m.age < m.age_month + 3)]
    m["d"] = (m.age - m.age_month - 0.5).abs()
    m = m.sort_values("d").drop_duplicates("tok_id").merge(ci, on=["child_id", "age_month", "lemma"])
    n_long = int((m.dur > 3).sum())
    m = m[(m.dur > 0) & (m.dur <= 3)]
    old = W / "listening" / "key.csv"
    if old.exists():                       # leave out anything already in the first batch
        o = pd.read_csv(old, usecols=["video_id", "token_start_time"])
        seen = set(zip(o.video_id, o.token_start_time.round(2)))
        m = m[[(v, round(s, 2)) not in seen for v, s in zip(m.video_id, m.token_start_time)]]
    print("sampling frame (tokens over 3 s left out: %d)" % n_long)
    print(m.groupby("ticked").agg(tokens=("tok_id", "size"), children=("child_id", "nunique"),
                                  verbs=("lemma", "nunique")).to_string())

    p = pd.concat([draw(m[~m.ticked], 60, a.seed).assign(stratum="G_unticked"),
                   draw(m[m.ticked], 40, a.seed + 1).assign(stratum="H_ticked")])
    p = p.sample(frac=1, random_state=a.seed).reset_index(drop=True)
    p["clip_id"] = [f"u{i:03d}" for i in range(1, len(p) + 1)]
    print("\nsample")
    print(p.groupby("stratum").agg(clips=("tok_id", "size"), children=("child_id", "nunique"),
                                   verbs=("lemma", "nunique"), max_per_child=("child_id", lambda s: s.value_counts().max()),
                                   median_age=("age", "median")).round(1).to_string())

    # window counts and rerun labels for the key
    vv = pd.read_csv(P2 / "aim1_video_verb.csv")
    KA = []
    for r in p.itertuples():
        x = vv[(vv.child_id == r.child_id) & (vv.lemma == r.lemma)
               & (vv.age >= r.age_month - 2) & (vv.age < r.age_month + 3)]
        labs = rerun_labels(P2, r.video_id, (r.token_start_time + r.token_end_time) / 2)
        KA.append((int(x.K.sum()), int(x.A.sum()), "KCHI" in labs, bool(labs & {"FEM", "MAL"})))
    p[["K_window", "A_window", "rerun_kchi", "rerun_adult"]] = KA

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
        "speaker": "", "speech_type": "",
        "asr_word": p.token.str.lower().str.strip(" .,!?\"'"), "word_match": "", "irregular_form": "",
        "what_said": "", "coder": "", "notes": ""})
    sheet.to_csv(a.out / "sheet.csv", index=False)
    p[["clip_id", "stratum", "video_id", "child_id", "age", "age_month", "lemma", "ticked", "token",
       "K_window", "A_window", "rerun_kchi", "rerun_adult", "token_start_time", "token_end_time"]
      ].rename(columns={"age_month": "cdi_age"}).to_csv(a.out / "key.csv", index=False)
    sizes = [f.stat().st_size for f in (a.out / "clips").glob("u*.wav")]
    print(f"\nclips written: {len(sizes)}; double-coded: {int(sheet.double_code.sum())}; "
          f"median clip length {np.median(sizes) / 32000:.1f} s; total {sum(sizes) / 1e6:.1f} MB")
    print(p.groupby("stratum")[["rerun_kchi", "rerun_adult"]].mean().round(2).to_string())


if __name__ == "__main__":
    main()
