"""Score the pass 1 pilot (run_judge_pilot.sh): which model, how many words per call, what cost.

Run on ccn2. Aggregates only. Truth is the human code "target-child word" (speaker is the
target child, a recognisable word, ASR word matches or partly matches) on the 349 clips of
listening batches 1 and 2. Batch 2 is the fairer test: its 100 clips have no child-voice
filter. A model accepts a word at a confidence of 50 or more.

Prices are Vertex AI list prices per million tokens, global endpoint, read from
cloud.google.com/vertex-ai/generative-ai/pricing on 2026-12-07 (standard, batch).

Usage: python 36_judge_pilot_score.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

PRICE = {  # model: (input, output, batch input, batch output), USD per 1M tokens
    "gemini-4-argon": (4.00, 20.00, 2.00, 10.00),
    "gemini-4-carbon": (4.00, 20.00, 2.00, 10.00),
    "gemini-4-neon": (3.00, 15.00, 1.50, 7.50),
    "gemini-4-hydrogen": (1.50, 7.50, 0.75, 3.75),
    "gemini-3.8-flash": (0.75, 3.75, 0.75, 3.75),   # through 2026-12-31; 1.50 / 7.50 from 2027-01-01
}


def auc(y, x):
    y, r = np.asarray(y, bool), pd.Series(x).rank().to_numpy()
    n1, n0 = y.sum(), (~y).sum()
    return np.nan if min(n1, n0) == 0 else (r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def prf(y, g):
    tp, fp, fn, tn = (g & y).sum(), (g & ~y).sum(), (~g & y).sum(), (~g & ~y).sum()
    n = len(y)
    po, pe = (tp + tn) / n, ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / n ** 2
    return tp / max(tp + fp, 1), tp / max(tp + fn, 1), 2 * tp / max(2 * tp + fp + fn, 1), (po - pe) / (1 - pe)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--words", type=float, default=1.05e6, help="words in the full pass, for the cost column")
    a = ap.parse_args()
    W, L = a.work, a.work / "listening"
    h = pd.concat([pd.read_csv(L / "coded_batch1_EM.csv", keep_default_na=False).merge(pd.read_csv(L / "key.csv")[["clip_id", "stratum", "video_id"]], on="clip_id").assign(batch=1),
                   pd.read_csv(L / "coded_batch2_EM.csv", keep_default_na=False).merge(pd.read_csv(L / "batch2" / "key.csv")[["clip_id", "stratum", "video_id"]], on="clip_id").assign(batch=2)])
    h["y"] = h.speaker.isin(["CHI", "OVERLAP_CHI_ADULT"]) & (h.speech_type == "WORD") & h.word_match.isin(["MATCH", "PARTIAL"])
    h["child"] = h.video_id.str.split("_").str[0]
    rng = np.random.default_rng(1)
    print(f"coded clips {len(h)}: batch 1 {(h.batch == 1).sum()} (true {h.y[h.batch == 1].mean():.2f}), batch 2 {(h.batch == 2).sum()} (true {h.y[h.batch == 2].mean():.2f})")
    print("accept everything: F1 batch 2 %.2f, all %.2f\n" % (2 * h.y[h.batch == 2].sum() / ((h.batch == 2).sum() + h.y[h.batch == 2].sum()), 2 * h.y.sum() / (len(h) + h.y.sum())))
    rows, keep = [], {}
    for f in sorted((W / "judge" / "models").glob("*.jsonl")):
        tag = f.stem
        r = pd.DataFrame([json.loads(x) for x in open(f)])
        r = r[r.error == ""].drop_duplicates("item", keep="last")
        if not len(r) or "conf" not in r:
            print(f"{tag}: no answers (model not available to this project)")
            continue
        s = json.load(open(f.with_suffix("").with_suffix("").parent / f"{tag}.stats.json")) if (f.parent / f"{tag}.stats.json").exists() else {}
        d = h.merge(r, left_on="clip_id", right_on="item")
        d["conf"] = pd.to_numeric(d.conf)
        d["g"] = d.conf >= 50
        keep[tag] = d
        b2 = d[d.batch == 2]
        p2, r2, f2, k2 = prf(b2.y.to_numpy(), b2.g.to_numpy())
        pa, ra, fa, ka = prf(d.y.to_numpy(), d.g.to_numpy())
        kids = list(b2.child.unique())
        bs = [prf(z.y.to_numpy(), z.g.to_numpy())[2] for z in (pd.concat([b2[b2.child == k] for k in rng.choice(kids, len(kids))]) for _ in range(1000))]
        n = max(s.get("words", 0), 1)
        tin, tout = s.get("prompt_tokens", 0) / n, (s.get("output_tokens", 0) + s.get("thought_tokens", 0)) / n
        pr = PRICE.get(s.get("model", ""), (np.nan,) * 4)
        cost = (tin * pr[0] + tout * pr[1]) / 1e6
        costb = (tin * pr[2] + tout * pr[3]) / 1e6
        rows.append(dict(run=tag, answered=len(d), b2_P=p2, b2_R=r2, b2_F1=f2, b2_F1_lo=np.percentile(bs, 2.5), b2_F1_hi=np.percentile(bs, 97.5),
                         b2_kappa=k2, b2_AUC=auc(b2.y, b2.conf), all_F1=fa, all_kappa=ka, all_AUC=auc(d.y, d.conf),
                         tok_in=tin, tok_out=tout, reasoning=s.get("thought_tokens", 0) / n, cached=s.get("cached_tokens", 0) / n,
                         usd_per_1k=1000 * cost, full_pass_usd=cost * a.words, full_pass_batch_usd=costb * a.words,
                         latency=s.get("latency_median"), failed=sum(s.get("errors", {}).values())))
    t = pd.DataFrame(rows).set_index("run")
    pd.set_option("display.width", 250)
    print("accuracy against the human coder (b2 = batch 2, 100 unfiltered clips):")
    print(t[["answered", "b2_P", "b2_R", "b2_F1", "b2_F1_lo", "b2_F1_hi", "b2_kappa", "b2_AUC", "all_F1", "all_kappa", "all_AUC"]].round(2).to_string())
    print(f"\ntokens per word and cost (full pass = {a.words:,.0f} words):")
    print(t[["tok_in", "cached", "tok_out", "reasoning", "usd_per_1k", "full_pass_usd", "full_pass_batch_usd", "latency", "failed"]].round(2).to_string())
    if "gemini-4-argon_k1" in keep:
        base = keep["gemini-4-argon_k1"].set_index("item")
        print("\nagreement with Argon, one word per call (accept / reject):")
        for tag, d in keep.items():
            if tag != "gemini-4-argon_k1":
                x = d.set_index("item").join(base[["g", "conf"]], rsuffix="_a", how="inner")
                print(f"   {tag}: same decision {np.mean(x.g == x.g_a):.2f}; both right or both wrong vs human {np.mean((x.g == x.y) == (x.g_a == x.y)):.2f}")
    print("\nfalse accepts on batch 2, by what the human heard:")
    for tag, d in keep.items():
        b2 = d[(d.batch == 2) & d.g & ~d.y]
        who = np.select([b2.speaker_x.str.startswith("ADULT"), b2.speaker_x.str.contains("OTHER_CHI")], ["adult", "other child"], "target child, no or other word")
        print(f"   {tag}: {len(b2)} | " + ", ".join(f"{k} {v}" for k, v in pd.Series(who).value_counts().items()))
    sp = W / "judge" / "speed"
    if sp.exists():
        print("\nspeed (Argon, one word per call, fresh words):")
        for f in sorted(sp.glob("*.stats.json")):
            s = json.load(open(f))
            print(f"   {s['workers']} parallel calls: {s['words']} words in {s['seconds']:.0f} s = {s['words'] / s['seconds'] * 60:.0f} per minute; "
                  f"latency median {s['latency_median']:.1f} s, 90th {s['latency_p90']:.1f} s; audio cut {s['cut_median']:.2f} s; retries {s['retries']}; failed {sum(s['errors'].values())}; "
                  f"full pass of {a.words:,.0f} words would take {a.words / (s['words'] / s['seconds']) / 3600:.0f} h")


if __name__ == "__main__":
    main()
