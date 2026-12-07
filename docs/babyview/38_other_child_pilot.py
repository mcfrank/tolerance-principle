"""Pilot: does asking the judge "is another child audible in this clip?" help? (run_other_pilot.sh)

Run on ccn2. Aggregates only. Three Argon runs over the 377 batch 4 clips, 8 words per call:
base_k8 (current prompt), other_k8 (extra question), other_k8_pad5 (extra question, 5 s of
context each side instead of 3). Truth is the second coder's codes on 75 of the clips
(coded_batch4_AE.csv): "target-child word" and "another child in the clip" (YES / UNSURE / NO).
The other 302 clips have no human code yet; for them the only check is the detector's home
split (single-child homes should almost never have another child).

Usage: python 38_other_child_pilot.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import importlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

S = importlib.import_module("37_second_coder")
PRICE = (4.00, 20.00)  # Argon, USD per 1M tokens in / out, Vertex list price read 2026-12-07


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--words", type=float, default=1.05e6)
    a = ap.parse_args()
    W = a.work
    k = pd.read_csv(W / "listening" / "batch4" / "key.csv")
    k["part"] = np.where(k.stratum == "under18_accepted", "u18", "18+")
    runs = {}
    for tag in ("base_k8", "other_k8", "other_k8_pad5"):
        r = pd.DataFrame([json.loads(x) for x in open(W / "judge" / "other" / f"{tag}.jsonl")])
        r = r[r.error == ""].drop_duplicates("item", keep="last")
        s = json.load(open(W / "judge" / "other" / f"{tag}.stats.json"))
        n = s["words"]
        cost = (s["prompt_tokens"] * PRICE[0] + (s["output_tokens"] + s["thought_tokens"]) * PRICE[1]) / 1e6 / n
        runs[tag] = r.rename(columns={"item": "clip_id"})
        print(f"{tag}: answered {len(r)}; tokens per word {s['prompt_tokens'] / n:.0f} in, {(s['output_tokens'] + s['thought_tokens']) / n:.0f} out; "
              f"${cost * 1000:.2f} per 1,000 words; full pass of {a.words:,.0f} words ${cost * a.words:,.0f}")
    h = S.code(pd.read_csv(W / "listening" / "coded_batch4_AE.csv", keep_default_na=False, dtype=str)).merge(k, on="clip_id")
    h["oc"] = h.other_child_in_clip.str.strip()
    print(f"\ncoded clips {len(h)}: another child YES {(h.oc == 'YES').sum()}, UNSURE {(h.oc == 'UNSURE').sum()}, NO {(h.oc == 'NO').sum()}")

    print("\n== 1. Does the extra question find the other child? (75 coded clips) ==")
    for tag in ("other_k8", "other_k8_pad5"):
        d = h.merge(runs[tag], on="clip_id")
        d["other"] = pd.to_numeric(d.other)
        for nm, y in [("YES", d.oc == "YES"), ("YES or UNSURE", d.oc != "NO")]:
            p, rc, f1 = S.prf(y, d.other >= 50)
            print(f"  {tag}, truth = coder says {nm} (n {y.sum()}): AUC {S.auc(y, d.other):.2f}; at 50: flags {(d.other >= 50).sum()}, P {p:.2f} R {rc:.2f} F1 {f1:.2f}")
        print(f"    median score by coder answer: {d.groupby('oc').other.median().to_dict()}; flagged at 50 by coder answer: {d.groupby('oc').other.apply(lambda x: f'{(x >= 50).sum()}/{len(x)}').to_dict()}")
        print(f"    flagged at 50 by home: {d.groupby('home').other.apply(lambda x: f'{(x >= 50).sum()}/{len(x)}').to_dict()}")

    print("\n== 2. Does asking it change the main answer? (75 coded clips) ==")
    for tag in ("pool_k1", "base_k8", "other_k8", "other_k8_pad5"):
        d = h.copy() if tag == "pool_k1" else h.drop(columns=["conf"]).merge(runs[tag], on="clip_id")
        d["conf"] = pd.to_numeric(d.conf)
        m, u = d[d.part == "18+"], d[d.part == "u18"]
        p, rc, f1 = S.prf(m.y, m.conf >= 50)
        print(f"  {tag}: 18+ (n {len(m)}) P {p:.2f} R {rc:.2f} F1 {f1:.2f} AUC {S.auc(m.y, m.conf):.2f}, keeps {(m.conf >= 50).mean():.0%} | "
              f"under 18 (n {len(u)}): still accepts {(u.conf >= 50).sum()}, of those real {u.y[u.conf >= 50].mean():.0%}")

    print("\n== 3. Using it as a filter: accept if judge >= 50 and other-child score below a cut-off ==")
    for tag in ("other_k8", "other_k8_pad5"):
        d = h.drop(columns=["conf"]).merge(runs[tag], on="clip_id")
        d["conf"], d["other"] = pd.to_numeric(d.conf), pd.to_numeric(d.other)
        for cut in (101, 50, 20):
            g = (d.conf >= 50) & (d.other < cut)
            m, u = d[d.part == "18+"], d[d.part == "u18"]
            p, rc, f1 = S.prf(m.y, g[m.index])
            gu = g[u.index]
            lab = "no filter" if cut == 101 else f"other < {cut}"
            print(f"  {tag}, {lab}: 18+ P {p:.2f} R {rc:.2f} F1 {f1:.2f} (accepts {g[m.index].sum()}) | under 18: accepts {gu.sum()} of {len(u)}, real {u.y[gu].mean():.0%}, "
                  f"keeps {u.y[gu].sum()} of {u.y.sum()} real words | both parts: precision {d.y[g].mean():.0%} (n {g.sum()}), real words kept {d.y[g].sum()}/{d.y.sum()}")
        acc = d[d.conf >= 50]
        print(f"    among judge-accepted clips (n {len(acc)}): AUC of (100 - other) for target-child word {S.auc(acc.y, -acc.other):.2f}; "
              f"not-real accepted clips flagged at 50: {(acc.other[~acc.y] >= 50).sum()}/{(~acc.y).sum()}; real ones flagged: {(acc.other[acc.y] >= 50).sum()}/{acc.y.sum()}")

    print("\n== 4. All 377 clips (no human code for 302): does the flag follow the detector's home split? ==")
    for tag in ("other_k8", "other_k8_pad5"):
        d = k.drop(columns=["conf"]).merge(runs[tag], on="clip_id")
        d["conf"], d["other"] = pd.to_numeric(d.conf), pd.to_numeric(d.other)
        print(f"  {tag}: flagged at 50: {d.groupby('home').other.apply(lambda x: f'{(x >= 50).mean():.0%} of {len(x)}').to_dict()}; "
              f"where the rerun hears another child at the word {(d.other[d.och_at > 0] >= 50).mean():.0%} (n {(d.och_at > 0).sum()}), where not {(d.other[d.och_at == 0] >= 50).mean():.0%}")
        print(f"    of judge-accepted words, flagged: 18+ {(d.other[(d.part == '18+') & (d.conf >= 50)] >= 50).mean():.0%}, under 18 {(d.other[(d.part == 'u18') & (d.conf >= 50)] >= 50).mean():.0%}; "
              f"single-child homes {(d.other[(d.home == 'single') & (d.conf >= 50)] >= 50).mean():.0%}, multi {(d.other[(d.home == 'multi') & (d.conf >= 50)] >= 50).mean():.0%}")
    x = runs["other_k8"].merge(runs["other_k8_pad5"], on="clip_id", suffixes=("_3", "_5"))
    o3, o5 = pd.to_numeric(x.other_3) >= 50, pd.to_numeric(x.other_5) >= 50
    print(f"  3 s against 5 s of context: same flag in {(o3 == o5).mean():.0%} of clips; flagged {o3.mean():.0%} vs {o5.mean():.0%}")
    b = runs["base_k8"].merge(runs["other_k8"], on="clip_id", suffixes=("_b", "_o"))
    print(f"  main answer with and without the extra question: same accept/reject in {((pd.to_numeric(b.conf_b) >= 50) == (pd.to_numeric(b.conf_o) >= 50)).mean():.0%} of 377; "
          f"accepts {(pd.to_numeric(b.conf_b) >= 50).mean():.0%} vs {(pd.to_numeric(b.conf_o) >= 50).mean():.0%}")


if __name__ == "__main__":
    main()
