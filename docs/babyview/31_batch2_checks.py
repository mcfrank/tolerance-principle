"""Checks on the human codes for listening batch 2 (ticked and unticked CDI verbs, 22+ months).

Batch 2 is drawn from child-labelled tokens with no child-voice filter, so it also gives an
unfiltered look at who is speaking. Aggregates only; run on ccn2.

"Target-child word" = speaker is the target child (alone or over an adult), a recognisable
word, and the ASR word matches (MATCH or PARTIAL).

Usage: python 31_batch2_checks.py --work /data2/mcfrank/tp_babyview --human listening/coded_batch2_EM.csv
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    c, h = (p + z * z / (2 * n)) / (1 + z * z / n), z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def boot(d, fn, rng, B=2000):
    kids = d.child_id.unique()
    by = {k: g for k, g in d.groupby("child_id")}
    v = [fn(pd.concat([by[k] for k in rng.choice(kids, len(kids))])) for _ in range(B)]
    return tuple(np.nanpercentile(v, [2.5, 97.5]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--human", type=Path, required=True)
    ap.add_argument("--och-share", type=float, default=0.10)
    a = ap.parse_args()
    W = a.work
    rng = np.random.default_rng(1)
    pd.set_option("display.width", 200)
    h = pd.read_csv(a.human, keep_default_na=False).merge(pd.read_csv(W / "listening" / "batch2" / "key.csv"), on="clip_id")
    v = pd.read_csv(W / "p2" / "aim1_video.csv")
    c = v.groupby("child_id")[["kchi_sec", "och_sec"]].sum()
    multi = set(c.index[c.och_sec / (c.och_sec + c.kchi_sec) >= a.och_share])
    h["home"] = np.where(h.child_id.isin(multi), "multi", "single")
    tc = h.speaker.isin(["CHI", "OVERLAP_CHI_ADULT"])
    h["who"] = np.select([tc, h.speaker.str.contains("OTHER_CHI"), h.speaker.str.startswith("ADULT")], ["target child", "other child", "adult"], "none")
    h["word"] = tc & (h.speech_type == "WORD") & h.word_match.isin(["MATCH", "PARTIAL"])
    h["strict"] = tc & (h.speech_type == "WORD") & (h.word_match == "MATCH")
    h["cls"] = np.select([h.who == "adult", h.who == "other child", h.who == "none", tc & (h.speech_type != "WORD"),
                          tc & (h.word_match == "NO_MATCH")], ["adult", "other child", "none", "target child, no word", "target child, other word"],
                         "target-child word")
    h["band"] = pd.cut(h.age, [22, 26, 30, 99], right=False)
    print(f"clips {len(h)}, children {h.child_id.nunique()} ({h[h.home == 'multi'].child_id.nunique()} multi-child), verbs {h.lemma.nunique()}")

    def tab(by):
        g = h.groupby(by, observed=True)
        t = g.agg(n=("word", "size"), children=("child_id", "nunique"), target_child=("who", lambda x: (x == "target child").mean()),
                  other_child=("who", lambda x: (x == "other child").mean()), adult=("who", lambda x: (x == "adult").mean()),
                  word=("word", "mean"), strict=("strict", "mean"))
        t["word_ci"] = [("[%.2f, %.2f]" % wilson(int(x.word.sum()), len(x))) for _, x in g]
        print(t.round(2).to_string())
    for by in ["stratum", ["stratum", "home"], "home", "band"]:
        print(f"\nby {by}:")
        tab(by)
    print("\nwhat each clip was, by stratum (shares):")
    print(pd.crosstab(h.stratum, h.cls, normalize="index").round(2).to_string())
    print("all 100 clips:", h.cls.value_counts(normalize=True).round(2).to_dict())

    f = lambda d: d.word[d.stratum.str.startswith("G")].mean() - d.word[d.stratum.str.startswith("H")].mean()
    print("\nunticked minus ticked, target-child word: %.2f, children resampled [%.2f, %.2f]" % ((f(h),) + boot(h, f, rng)))
    for name, col in [("all clips", "word")]:
        fo = lambda d: d[col].mean()
        print("target-child word, all clips: %.2f [%.2f, %.2f]; target child speaking: %.2f [%.2f, %.2f]" % (
            (fo(h),) + boot(h, fo, rng) + ((h.who == "target child").mean(),) + boot(h, lambda d: (d.who == "target child").mean(), rng)))

    g = h[h.stratum.str.startswith("G")]
    pairs = g.groupby(["child_id", "lemma"]).word.agg(["size", "max"])
    print(f"\nunticked verbs: {len(pairs)} child-verb pairs from {g.child_id.nunique()} children; the coder heard the target child say the verb "
          f"in at least one clip for {int(pairs['max'].sum())} pairs ({pairs['max'].mean():.2f})")
    kid = g.groupby("child_id").word.agg(["size", "sum"])
    print(f"   children with at least one confirmed unticked verb: {(kid['sum'] > 0).sum()} of {len(kid)}")
    print("   months between the CDI and the recording, unticked clips (quartiles):", (g.age - g.cdi_age).quantile([.25, .5, .75]).round(1).tolist())
    late = (g.age - g.cdi_age) > 1
    print(f"   confirmed share when the recording is within a month of the CDI {g.word[~late].mean():.2f} (n {(~late).sum()}), later {g.word[late].mean():.2f} (n {late.sum()})")

    print("\nclassifier rerun at the token, against the human code:")
    for col in ["rerun_kchi", "rerun_adult"]:
        x = h.assign(flag=h[col] > 0)
        print(f"   {col} > 0:", x.groupby("flag").agg(n=("word", "size"), target_child=("who", lambda q: (q == "target child").mean()),
                                                   adult=("who", lambda q: (q == "adult").mean()), other_child=("who", lambda q: (q == "other child").mean()),
                                                   word=("word", "mean")).round(2).to_dict("index"))

    p = W / "listening" / "gemini_gemini-4-argon.csv"
    if p.exists():
        m = pd.read_csv(p, keep_default_na=False)
        m = m[(m.batch == 2) & (m.error == "")]
        m["g_word"] = m.speaker.isin(["CHI", "OVERLAP_CHI_ADULT"]) & (m.speech_type == "WORD") & m.word_match.isin(["MATCH", "PARTIAL"])
        x = h.merge(m[["clip_id", "g_word", "speaker"]].rename(columns={"speaker": "g_speaker"}), on="clip_id")
        tp, fp, fn, tn = (x.g_word & x.word).sum(), (x.g_word & ~x.word).sum(), (~x.g_word & x.word).sum(), (~x.g_word & ~x.word).sum()
        po = (tp + tn) / len(x)
        pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / len(x) ** 2
        print(f"\nArgon (coder task) against the human on batch 2: n {len(x)}, sensitivity {tp / (tp + fn):.2f}, specificity {tn / (tn + fp):.2f}, "
              f"precision {tp / (tp + fp):.2f}, kappa {(po - pe) / (1 - pe):.2f}")
        print("   Argon's false alarms by what the human heard:", x.cls[x.g_word & ~x.word].value_counts().to_dict())


if __name__ == "__main__":
    main()
