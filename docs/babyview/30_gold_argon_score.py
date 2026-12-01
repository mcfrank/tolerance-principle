"""Score Gemini's transcripts and word verdicts (29_gold_argon.py) against the coders' text.

Run on ccn2. Aggregates only.

T. Transcriber. Gemini's words in utterances it gives to the target child are classed against
   the coders' text exactly as the pipelines' words are in 27_gold_content.py, and the coders'
   key-child words are counted as found or not. Gemini's times are per utterance, so a word
   matches a coder row within --tol s of the utterance.
V. Verifier. Each item is a 2026.1 word labelled as the key child, or an adult-labelled
   control. Truth: the coders' text for a key-child utterance has the word ("correct" in 27).
   Items outside every coded utterance cannot be scored. Reports how well Gemini's 0-100
   confidence separates true from false (AUC), what is kept at a threshold, and its speaker
   answer, for each context (30 s snippet, or 3 s either side) and prompt.

Usage: python 30_gold_argon_score.py --work /data2/mcfrank/tp_babyview [--tol 1.5]
"""

import argparse
import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gold_io import classify, load_gold, rows_of, words  # noqa: E402

LAB = {"TARGET_CHILD": "KCHI", "OTHER_CHILD": "CHI", "ADULT_F": "FEM", "ADULT_M": "MAL"}
GOLD_WHO = {"correct": "key child", "babble": "key child", "wrong word": "key child", "adult said it": "adult",
            "in adult speech": "adult", "other child said it": "other child", "in other child speech": "other child",
            "no speaker": "none"}


def auc(y, x):
    y, r = np.asarray(y, bool), pd.Series(x).rank().to_numpy()
    n1, n0 = y.sum(), (~y).sum()
    return np.nan if min(n1, n0) == 0 else (r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def boot(d, fn, rng, B=1000):
    kids = d.child.unique()
    by = {k: g for k, g in d.groupby("child")}
    v = [fn(pd.concat([by[k] for k in rng.choice(kids, len(kids))])) for _ in range(B)]
    v = [x for x in v if np.isfinite(x)]
    return tuple(np.percentile(v, [2.5, 97.5])) if v else (np.nan, np.nan)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--tol", type=float, default=1.5)
    a = ap.parse_args()
    G = a.work / "gold"
    rng = np.random.default_rng(1)
    pd.set_option("display.width", 220)
    m27 = importlib.import_module("27_gold_content")
    d, _, _ = load_gold(G)
    snips = pd.read_csv(G / "argon_snippets.csv")
    items = pd.read_csv(G / "argon_items.csv", keep_default_na=False).merge(snips[["snip", "child", "grp"]], on="snip")
    by_file = {f: x for f, x in d.groupby("file")}

    # ---- T. transcriber
    for prompt in ["plain", "informed"]:
        p = G / f"argon_transcribe_{prompt}.csv"
        if not p.exists():
            continue
        t = pd.read_csv(p, keep_default_na=False)
        t = t[t.error == ""].merge(snips, left_on="key", right_on="snip")
        kinds = []
        for tol in sorted({a.tol, 3.0}):
            wd, ref = [], []
            for r in t.itertuples():
                x = by_file[r.file]
                utts = json.loads(r.answer)
                hyp = [(w_, r.w0 + u["start_s"], r.w0 + u["end_s"], LAB.get(u["speaker"], "NA"))
                       for u in utts if u["kind"] == "WORDS" for w_ in words(u["text"])]
                cls, hit = classify(hyp, rows_of(x), tol)
                wd += [(c, r.child, r.grp) for c, h in zip(cls, hyp) if h[3] == "KCHI"]
                tot = int(x.hum[x.human == "KCHI"].map(len).sum())
                ref.append((r.child, r.grp, tot, hit.get("KCHI", 0), sum(v for k, v in hit.items() if k != "KCHI")))
                if tol == a.tol:
                    kinds += [(r.grp, u["kind"]) for u in utts if u["speaker"] == "TARGET_CHILD"]
            m27.report(f"T. Gemini as transcriber, {prompt} prompt, {len(t)} snippets, match within {tol} s",
                       pd.DataFrame(wd, columns=["cls", "child", "grp"]),
                       pd.DataFrame(ref, columns=["child", "grp", "total", "as_key", "as_other"]), rng)
        k = pd.DataFrame(kinds, columns=["grp", "kind"])
        print("   utterances Gemini gives to the target child, by kind:")
        print(pd.crosstab(k.grp, k.kind).to_string())

    # ---- V. verifier
    res = {}
    for mode in ["verify30", "verify3"]:
        for prompt in ["plain", "informed"]:
            p = G / f"argon_{mode}_{prompt}.csv"
            if not p.exists():
                continue
            v = pd.read_csv(p, keep_default_na=False)
            rec = [dict(item=i, **ans) for x in v.answer[v.error == ""] for i, ans in json.loads(x).items()]
            if not rec:
                continue
            v = items.merge(pd.DataFrame(rec), on="item", how="left")
            res[(mode, prompt)] = v
            key = v[(v.kind == "key") & v.target_child_said.notna()]
            s = key[key.cls != "outside"].assign(y=lambda q: q.cls == "correct")
            print(f"\n== V. {mode}, {prompt} prompt: answered {v.target_child_said.notna().sum()} of {len(v)} items ==")
            for grp, g in list(s.groupby("grp")) + [("all ages", s)]:
                lo, hi = boot(g, lambda q: auc(q.y, q.target_child_said), rng)
                line = f"{grp}: {len(g)} scorable key-child words, {g.y.sum()} true ({g.y.mean():.2f}) | AUC {auc(g.y, g.target_child_said):.2f} [{lo:.2f}, {hi:.2f}]"
                for th in [50, 80]:
                    kept = g[g.target_child_said >= th]
                    line += f" | conf >= {th}: keeps {len(kept)}, {kept.y.mean() if len(kept) else float('nan'):.2f} true, finds {kept.y.sum() / max(g.y.sum(), 1):.2f} of the true"
                print(line)
            c = key.groupby("cls").target_child_said.agg(n="size", mean_conf="mean", at_least_50=lambda q: (q >= 50).mean()).round(2)
            print("   key-child words by class against the coders:")
            print(c.sort_values("n", ascending=False).to_string())
            ctl = v[(v.kind == "adult") & v.target_child_said.notna()]
            print(f"   adult controls: {len(ctl)} | conf >= 50 for {(ctl.target_child_said >= 50).mean():.2f}; among 'adult said it' "
                  f"{(ctl.target_child_said[ctl.cls == 'adult said it'] >= 50).mean():.2f}")
            sp = key[key.cls != "outside"].assign(
                gold=lambda q: q.cls.map(GOLD_WHO),
                gem=lambda q: q.speaker.map({"TARGET_CHILD": "key child", "OTHER_CHILD": "other child", "ADULT_F": "adult",
                                             "ADULT_M": "adult"}).fillna("none or unclear"))
            print("   speaker: coders (rows) against Gemini (columns), key-child words")
            print(pd.crosstab(sp.gold, sp.gem).to_string())
            print(f"   speaker agreement {(sp.gold == sp.gem).mean():.2f}; said = YES for {(s.said == 'YES')[s.y].mean():.2f} of true words "
                  f"and {(s.said == 'YES')[~s.y].mean():.2f} of the rest")

    # ---- paired comparisons
    def paired(k1, k2, name):
        if k1 not in res or k2 not in res:
            return
        x = res[k1][["item", "child", "kind", "cls", "target_child_said"]].merge(
            res[k2][["item", "target_child_said"]], on="item", suffixes=("_1", "_2")).dropna()
        x = x[(x.kind == "key") & (x.cls != "outside")].assign(y=lambda q: q.cls == "correct")
        f = lambda q: auc(q.y, q.target_child_said_1) - auc(q.y, q.target_child_said_2)
        lo, hi = boot(x, f, rng)
        print(f"{name}: AUC difference {f(x):+.3f} [{lo:+.3f}, {hi:+.3f}] on {len(x)} words")
    print("\n== paired comparisons (first minus second) ==")
    paired(("verify30", "informed"), ("verify30", "plain"), "informed vs plain prompt, 30 s context")
    paired(("verify3", "informed"), ("verify3", "plain"), "informed vs plain prompt, 3 s context")
    paired(("verify30", "plain"), ("verify3", "plain"), "30 s vs 3 s context, plain prompt")
    paired(("verify30", "informed"), ("verify3", "informed"), "30 s vs 3 s context, informed prompt")


if __name__ == "__main__":
    main()
