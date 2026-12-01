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
from gold_io import AD, classify, load_gold, rows_of, video_words, words  # noqa: E402

CLASSES = ["correct", "adult said it", "in adult speech", "other child said it", "in other child speech",
           "no speaker", "babble", "wrong word"]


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

    d, d1, S1 = load_gold(G)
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

    def run(dsub, hyp_of, tol, title):
        wd, ref, ad = [], [], Counter()
        for f, x in dsub.groupby("file"):
            hyp = hyp_of(f, x)
            if hyp is None:
                continue
            cls, hit = classify(hyp, rows_of(x), tol)
            g0, c0 = x.grp.iloc[0], x.child.iloc[0]
            wd += [(c, c0, g0) for c, h in zip(cls, hyp) if h[3] == "KCHI"]
            ad.update(c for c, h in zip(cls, hyp) if h[3] in AD)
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
        return [(w_, m, m, r.old) for r in x.itertuples() for m in [(r.start_time + r.end_time) / 2] for w_ in r.asr]
    run(d, hyp24, 0.0, "A. 2024 pipeline, all snippets")

    # ---- B. 2026.1 on the same snippets
    vid, tv = video_words(d)
    dm = d[d.file.isin(vid)]

    def hyp26(f, x):
        tt = tv[vid[f]]
        tt = tt[(tt.mid >= x.w0.iloc[0]) & (tt.mid < x.w1.iloc[0])]
        return [(w_, r.mid, r.mid, r.lab) for r in tt.itertuples() for w_ in words(r.token)]
    run(dm, hyp24, 0.0, "B1. 2024 pipeline, snippets that are in 2026.1")
    for tol in sorted({0.5, a.tol, 3.0}):
        run(dm, hyp26, tol, f"B2. 2026.1, same snippets, match within {tol} s")

    n24 = sum(len(r.asr) for r in dm.itertuples() if r.old == "KCHI")
    n26 = sum(sum(1 for h in hyp26(f, x) if h[3] == "KCHI") for f, x in dm.groupby("file"))
    print(f"\nwords labelled key child in these snippets: 2024 pipeline {n24}, 2026.1 {n26}")


if __name__ == "__main__":
    main()
