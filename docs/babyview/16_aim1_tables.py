"""Per-recording tables for the Aim 1 follow-ups (17_aim1_rates.py). Run on ccn2.

Writes two private tables to <work>/p2 and prints only their sizes:
  aim1_video.csv        one row per recording: child, age, token counts by speaker label
                        (A = FEM or MAL, K = KCHI; all words, whitelist verbs, CDI verbs),
                        seconds of speech by VTC 2.0 rerun label, and seconds of the existing
                        transcript's child-labelled stretches
  aim1_video_verb.csv   one row per recording and CDI checklist verb: K and A

Usage: python 16_aim1_tables.py --work /data2/mcfrank/tp_babyview
"""

import argparse
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

BV = "/ccn2b/dataset/babyview/2026.1"
P2 = None


def rttm_seconds(vid):
    out = dict(video_id=vid, kchi_sec=0.0, och_sec=0.0, adult_sec=0.0)
    p = P2 / "vtc_rttm" / f"{vid}.rttm"
    if p.exists():
        for line in open(p):
            s = line.split()
            if len(s) >= 8:
                k = {"KCHI": "kchi_sec", "OCH": "och_sec", "FEM": "adult_sec", "MAL": "adult_sec"}.get(s[7])
                if k:
                    out[k] += float(s[4])
    return out


def main():
    global P2
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    W = a.work
    P2 = W / "p2"
    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    age = dict(zip(lst.video_id, lst.age_month))
    lex = pd.read_csv(W / "verb_lexicon.csv")
    verbs, cdi_verbs = set(lex.lemma), set(lex.lemma[lex.cdi_checklist == 1])

    t = pd.read_csv(f"{BV}/outputs/merged_transcripts_parsed.csv",
                    usecols=["video_id", "speaker", "spacy_token_lemma", "spacy_pos", "spacy_is_punct"],
                    dtype=str)
    t = t[t.video_id.isin(age) & (t.spacy_is_punct.str.lower() != "true")].copy()
    t["lemma"] = t.spacy_token_lemma.str.lower()
    k, ad = t.speaker == "KCHI", t.speaker.isin(["FEM", "MAL"])
    verb = t.spacy_pos.isin(["VERB", "AUX"]) & t.lemma.isin(verbs)
    cdi = verb & t.lemma.isin(cdi_verbs)
    for name, m in [("A_all", ad), ("K_all", k), ("A_verb", ad & verb), ("K_verb", k & verb),
                    ("A_cdi", ad & cdi), ("K_cdi", k & cdi)]:
        t[name] = m
    cols = ["A_all", "K_all", "A_verb", "K_verb", "A_cdi", "K_cdi"]
    v = t.groupby("video_id")[cols].sum().reindex(lst.video_id).fillna(0).astype(int).reset_index()
    with Pool(16) as pool:
        v = v.merge(pd.DataFrame(pool.map(rttm_seconds, v.video_id, chunksize=100)), on="video_id")
    seg = pd.read_csv(P2 / "orig_segments.csv")
    v["orig_sec"] = v.video_id.map((seg.offset - seg.onset).groupby(seg.video_id).sum()).fillna(0)
    v.insert(0, "child_id", v.video_id.str.split("_").str[0].map(cid))
    v.insert(2, "age", v.video_id.map(age))
    v.to_csv(P2 / "aim1_video.csv", index=False)
    vv = (t[cdi & (k | ad)].groupby(["video_id", "lemma"])
          .agg(K=("K_cdi", "sum"), A=("A_cdi", "sum")).reset_index())
    vv.insert(0, "child_id", vv.video_id.str.split("_").str[0].map(cid))
    vv["age"] = vv.video_id.map(age)
    vv.to_csv(P2 / "aim1_video_verb.csv", index=False)
    print(f"recordings: {len(v)}  children: {v.child_id.nunique()}  recording-verb rows: {len(vv)}")
    print("hours by rerun label:", (v[["kchi_sec", "och_sec", "adult_sec", "orig_sec"]].sum() / 3600).round(1).to_dict())


if __name__ == "__main__":
    main()
