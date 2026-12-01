"""Sampling frame for the audit of all child-labelled speech (AUDIT.md). Aggregates only.

Run on ccn2 after 11_babar_full.py and 16_aim1_tables.py. A "word" is one ASR token (distinct
video_id and token_id) with an alphabetic part and valid times. For every word of the
selected children, look up the VTC 2.0 rerun (p2/seg) within +/- 0.25 s of the word:
  kchi_at, och_at, adult_at   a rerun key-child / other-child / adult segment overlaps it

Prints counts for three frames:
  P   words the transcript labels KCHI                         (precision arm)
  R1  words the transcript gives another label or none         (recall: wrong speaker)
  R2  rerun key-child segments with no ASR token of any speaker (recall: not transcribed)

Writes two private tables to <work>/p2 (recording ids; they stay on ccn2):
  audit_frame.csv.gz           frame P, and the R1 words with kchi_at
  audit_untranscribed.csv.gz   frame R2

Usage: python 25_audit_frame.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

BV = "/ccn2b/dataset/babyview/2026.1"
EDGES = [0, 12, 18, 22, 26, 30, 99]
PAD = 0.25


def hit(on, off, lo, hi):
    """For each window [lo, hi]: does any segment (on, off) overlap it?"""
    if len(on) == 0:
        return np.zeros(len(lo), bool)
    o = np.argsort(on)
    on, off = on[o], np.maximum.accumulate(off[o])
    i = np.searchsorted(off, lo, side="right")
    return (i < len(on)) & (on[np.minimum(i, len(on) - 1)] < hi)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--och-share", type=float, default=0.10)
    a = ap.parse_args()
    W, P2 = a.work, a.work / "p2"
    pd.set_option("display.width", 200)

    v = pd.read_csv(P2 / "aim1_video.csv")
    c = v.groupby("child_id")[["kchi_sec", "och_sec"]].sum()
    multi = set(c.index[c.och_sec / (c.och_sec + c.kchi_sec) >= a.och_share])
    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    age = dict(zip(lst.video_id, lst.age_month))

    items = pd.read_csv(W / "cdi_items_raw.csv", usecols=["item_kind", "item_definition"]).drop_duplicates()
    cdi = set()
    for d in items.item_definition[items.item_kind.astype(str).str.contains("word")].astype(str):
        for w in re.sub(r"\(.*?\)|\*", "", d.lower()).split("/"):
            if re.fullmatch(r"[a-z']+", w.strip()):
                cdi.add(w.strip())

    t = pd.read_csv(f"{BV}/outputs/merged_transcripts_parsed.csv",
                    usecols=["video_id", "token_id", "token", "token_start_time", "token_end_time",
                             "speaker", "score", "spacy_token_lemma", "spacy_is_alpha"],
                    dtype={"video_id": str, "token": str, "speaker": str, "spacy_token_lemma": str},
                    low_memory=False)
    t = t[t.video_id.isin(age)].copy()
    for col in ["token_start_time", "token_end_time", "score"]:
        t[col] = pd.to_numeric(t[col], errors="coerce")
    t["alpha"] = t.spacy_is_alpha.astype(str).str.lower() == "true"
    t["cdi"] = t.spacy_token_lemma.str.lower().isin(cdi) | t.token.str.lower().str.strip(" .,!?").isin(cdi)
    g = t.groupby(["video_id", "token_id"], sort=False)
    w = g.agg(token=("token", "first"), on=("token_start_time", "first"), off=("token_end_time", "first"),
              speaker=("speaker", "first"), score=("score", "first"), alpha=("alpha", "any"),
              cdi=("cdi", "any")).reset_index()
    del t
    w = w.dropna(subset=["on", "off"])
    w["speaker"] = w.speaker.fillna("none")
    alltok = {vid: (d.on.to_numpy(), d.off.to_numpy()) for vid, d in w.groupby("video_id")}
    w = w[w.alpha].copy()
    w["child_id"] = w.video_id.str.split("_").str[0].map(cid)
    w["age"] = w.video_id.map(age)
    w["band"] = pd.cut(w.age, EDGES, right=False)
    w["home"] = np.where(w.child_id.isin(multi), "multi", "single")
    for col in ["kchi_at", "och_at", "adult_at"]:
        w[col] = False

    un = []
    seg_sec = []
    for vid, d in w.groupby("video_id"):
        f = P2 / "seg" / f"{vid}.csv"
        if not f.exists():
            continue
        s = pd.read_csv(f, usecols=["label", "onset", "offset"])
        lo, hi = d.on.to_numpy() - PAD, d.off.to_numpy() + PAD
        for col, labs in [("kchi_at", ["KCHI"]), ("och_at", ["OCH"]), ("adult_at", ["FEM", "MAL"])]:
            x = s[s.label.isin(labs)]
            w.loc[d.index, col] = hit(x.onset.to_numpy(), x.offset.to_numpy(), lo, hi)
        k = s[s.label == "KCHI"]
        if len(k):
            ton, toff = alltok[vid]
            bare = ~hit(ton, toff, k.onset.to_numpy() - PAD, k.offset.to_numpy() + PAD)
            seg_sec.append((vid, (k.offset - k.onset).sum(), (k.offset - k.onset)[bare].sum()))
            un.append(k[bare].assign(video_id=vid)[["video_id", "onset", "offset"]])
    un = pd.concat(un)
    un["child_id"] = un.video_id.str.split("_").str[0].map(cid)
    un["age"] = un.video_id.map(age)
    un["band"] = pd.cut(un.age, EDGES, right=False)
    un["home"] = np.where(un.child_id.isin(multi), "multi", "single")
    un["dur"] = un.offset - un.onset

    print(f"children {w.child_id.nunique()} ({len(multi & set(w.child_id))} multi-child homes), "
          f"recordings {w.video_id.nunique()}, words {len(w)}")
    print("\nwords by transcript label:")
    print(w.speaker.value_counts().to_string())

    k = w[w.speaker == "KCHI"].copy()
    k["rerun"] = np.select([k.och_at, k.kchi_at, k.adult_at], ["other child at word", "key child only", "adult only"],
                           "no speech segment")
    print("\n== P: words labelled KCHI ==")
    print(k.groupby(["home", "band"], observed=True).agg(
        words=("on", "size"), children=("child_id", "nunique"), recordings=("video_id", "nunique")).to_string())
    per = k.groupby(["home", "band", "child_id"], observed=True).size().groupby(["home", "band"], observed=True)
    print("\nwords per child (min, median, max):")
    print(per.agg(["min", "median", "max"]).to_string())
    print("\nshare of KCHI words by rerun status:")
    print(pd.crosstab([k.home, k.band], k.rerun, normalize="index").round(3).to_string())
    typ = k.token.str.lower().str.strip(" .,!?")
    vc = typ.value_counts()
    print(f"\ntypes {len(vc)}; share of words from the top 10 / 50 / 200 types: "
          f"{vc.head(10).sum() / len(k):.3f} / {vc.head(50).sum() / len(k):.3f} / {vc.head(200).sum() / len(k):.3f}")
    print("share that are CDI checklist words, by band:")
    print(k.groupby("band", observed=True).cdi.mean().round(3).to_string())
    print(f"longer than 3 s: {(k.off - k.on > 3).mean():.4f}; no ASR score: {k.score.isna().mean():.4f}")
    print("ASR score quantiles (10, 50, 90), KCHI vs other labels:")
    print(w.assign(k=w.speaker == "KCHI").groupby("k").score.quantile([.1, .5, .9]).unstack().round(3).to_string())

    r = w[w.speaker != "KCHI"]
    print("\n== R1: words with another label ==")
    print(r.groupby(["speaker", "kchi_at"]).size().unstack(fill_value=0).to_string())
    rk = r[r.kchi_at]
    print("\nR1 words with a rerun key-child segment at the word, by home and band:")
    print(rk.groupby(["home", "band"], observed=True).agg(words=("on", "size"), children=("child_id", "nunique")).to_string())
    print("of those, share with no rerun adult or other-child segment at the word:",
          round((~rk.adult_at & ~rk.och_at).mean(), 3))

    ss = pd.DataFrame(seg_sec, columns=["video_id", "kchi", "bare"])
    print("\n== R2: rerun key-child segments with no ASR token ==")
    print(f"rerun key-child speech {ss.kchi.sum() / 3600:.1f} h; with no ASR token {ss.bare.sum() / 3600:.1f} h "
          f"({ss.bare.sum() / ss.kchi.sum():.3f})")
    print(un.groupby(["home", "band"], observed=True).agg(
        segments=("dur", "size"), hours=("dur", lambda x: x.sum() / 3600), median_s=("dur", "median"),
        over_1s=("dur", lambda x: (x >= 1).sum()), children=("child_id", "nunique")).round(2).to_string())

    cols = ["video_id", "token_id", "child_id", "age", "home", "speaker", "on", "off", "kchi_at", "och_at",
            "adult_at", "score", "cdi"]
    pd.concat([k[cols], rk[cols]]).to_csv(P2 / "audit_frame.csv.gz", index=False)
    un.drop(columns=["band"]).to_csv(P2 / "audit_untranscribed.csv.gz", index=False)
    print("\nwrote audit_frame.csv.gz", len(k) + len(rk), "rows; audit_untranscribed.csv.gz", len(un), "rows")


if __name__ == "__main__":
    main()
