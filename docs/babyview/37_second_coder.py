"""Second coder (AE): agreement with the first coder on batches 1 and 2, and a first look at batch 4.

Run on ccn2. Aggregates only. Reads the categorical columns of the coded sheets
(listening/coded_batch{1,2}_EM.csv, coded_batch{1,2,4}_AE.csv, coded_batch4_windows_AE.csv).
The second coder saw only the rows marked for double coding: 51 clips of batch 1, 27 of
batch 2, 75 clips and 8 windows of batch 4. On 2026-12-07 the first coder's batch 4 sheets
were still empty, so batch 4 is scored here from the second coder alone.

"Target-child word" = speaker is the target child (alone or overlapping), a recognisable word,
and the ASR word matches or partly matches. CHILD_UNSURE ("a child, can't tell which") counts
as not the target child in the strict version and as the target child in the lenient one.

Usage: python 37_second_coder.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

TARGET = ["CHI", "OVERLAP_CHI_ADULT", "OVERLAP_CHI_OTHER_CHILD"]
GROUP = {**{s: "target child" for s in TARGET}, "OTHER_CHILD": "other child", "CHILD_UNSURE": "child, unsure which",
         "ADULT_F": "adult", "ADULT_M": "adult", "MEDIA": "media/none/unclear", "NONE": "media/none/unclear", "UNCLEAR": "media/none/unclear"}


def code(d, sfx=""):
    sp, ty, wm = d["speaker" + sfx].str.strip(), d["speech_type" + sfx].str.strip(), d["word_match" + sfx].str.strip()
    ok = (ty == "WORD") & wm.isin(["MATCH", "PARTIAL"])
    d["grp" + sfx] = sp.map(GROUP).fillna("media/none/unclear")
    d["tc" + sfx] = sp.isin(TARGET)
    d["y" + sfx] = d["tc" + sfx] & ok
    d["ylen" + sfx] = (d["tc" + sfx] | (sp == "CHILD_UNSURE")) & ok
    return d


def kappa(a, b):
    a, b = pd.Series(list(a)), pd.Series(list(b))
    po = (a == b).mean()
    pe = sum((a == c).mean() * (b == c).mean() for c in set(a) | set(b))
    return po, (po - pe) / (1 - pe) if pe < 1 else np.nan


def kci(a, b, rng, n=2000):
    a, b = np.asarray(a), np.asarray(b)
    ks = [kappa(a[i], b[i])[1] for i in (rng.integers(0, len(a), len(a)) for _ in range(n))]
    return np.nanpercentile(ks, [2.5, 97.5])


def prf(y, g):
    y, g = np.asarray(y, bool), np.asarray(g, bool)
    tp, fp, fn = (g & y).sum(), (g & ~y).sum(), (~g & y).sum()
    return tp / max(tp + fp, 1), tp / max(tp + fn, 1), 2 * tp / max(2 * tp + fp + fn, 1)


def auc(y, x):
    y, r = np.asarray(y, bool), pd.Series(list(x)).rank().to_numpy()
    n1, n0 = y.sum(), (~y).sum()
    return np.nan if min(n1, n0) == 0 else (r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    W, L = a.work, a.work / "listening"
    rd = lambda f: pd.read_csv(f, keep_default_na=False, dtype=str)
    rng = np.random.default_rng(1)

    print("== A. Two coders on the same clips (batches 1 and 2) ==")
    parts = []
    for b in (1, 2):
        d = rd(L / f"coded_batch{b}_EM.csv").merge(rd(L / f"coded_batch{b}_AE.csv"), on="clip_id", suffixes=("_1", "_2"))
        parts.append(d.assign(batch=b))
    d = code(code(pd.concat(parts, ignore_index=True), "_1"), "_2")
    for name, g in [("batch 1", d[d.batch == 1]), ("batch 2", d[d.batch == 2]), ("both", d)]:
        po, k = kappa(g.y_1, g.y_2)
        lo, hi = kci(g.y_1, g.y_2, rng)
        pl, kl = kappa(g.y_1, g.ylen_2)
        ps, ks = kappa(g.tc_1, g.tc_2)
        pg, kg = kappa(g.grp_1.replace("child, unsure which", "other child"), g.grp_2.replace("child, unsure which", "other child"))
        print(f"{name}: n {len(g)} | target-child word: coder 1 says yes {g.y_1.mean():.0%}, coder 2 {g.y_2.mean():.0%}; agree {po:.0%}, kappa {k:.2f} [{lo:.2f}, {hi:.2f}]"
              f" (lenient coder 2: agree {pl:.0%}, kappa {kl:.2f}) | target child speaking: agree {ps:.0%}, kappa {ks:.2f} | who is speaking (4 groups): agree {pg:.0%}, kappa {kg:.2f}")
    print("\ntarget-child word, coder 1 (rows) by coder 2 (columns), both batches:")
    print(pd.crosstab(d.y_1, d.y_2).to_string())
    dis = d[d.y_1 != d.y_2]
    why = np.where(dis.tc_1 != dis.tc_2, "who is speaking", np.where(dis.speech_type_1.str.strip() != dis.speech_type_2.str.strip(), "word vs babble/vocal", "whether the word matches"))
    print("\nwhy they disagree on target-child word:", pd.Series(why).value_counts().to_dict())
    print("who is speaking, coder 1 (rows) by coder 2 (columns):")
    print(pd.crosstab(d.grp_1, d.grp_2).to_string())
    tcb = d[d.tc_1 & d.tc_2]
    print(f"\nwhen both say target child (n {len(tcb)}): speech type agree {kappa(tcb.speech_type_1.str.strip(), tcb.speech_type_2.str.strip())[0]:.0%}, "
          f"kappa {kappa(tcb.speech_type_1.str.strip(), tcb.speech_type_2.str.strip())[1]:.2f}")

    print("coder 2 scored against coder 1 as if coder 2 were a system: P %.2f R %.2f F1 %.2f (the human ceiling for an F score)" % prf(d.y_1, d.y_2))
    f = W / "judge" / "models" / "gemini-4-argon_k8.jsonl"
    r = pd.DataFrame([json.loads(x) for x in open(f)])
    r = r[r.error == ""].drop_duplicates("item", keep="last")
    j = d.merge(r[["item", "conf"]], left_on="clip_id", right_on="item")
    j["g"] = pd.to_numeric(j.conf) >= 50
    print(f"\nArgon judge (8 words per call) on these {len(j)} double-coded clips:")
    for nm, y in [("coder 1", j.y_1), ("coder 2", j.y_2), ("coder 2 lenient", j.ylen_2), ("both coders say yes", j.y_1 & j.y_2), ("either coder says yes", j.y_1 | j.y_2)]:
        p, rc, f1 = prf(y, j.g)
        print(f"  truth = {nm}: true {y.mean():.0%} | P {p:.2f} R {rc:.2f} F1 {f1:.2f} | accept-all F1 {2 * y.sum() / (len(y) + y.sum()):.2f} | AUC {auc(y, pd.to_numeric(j.conf)):.2f}")
    print(f"  judge vs coder 1 kappa {kappa(j.g, j.y_1)[1]:.2f}, judge vs coder 2 kappa {kappa(j.g, j.y_2)[1]:.2f}, coder 1 vs coder 2 kappa {kappa(j.y_1, j.y_2)[1]:.2f}")
    ag = j[j.y_1 == j.y_2]
    p, rc, f1 = prf(ag.y_1, ag.g)
    print(f"  on the {len(ag)} clips where the coders agree: P {p:.2f} R {rc:.2f} F1 {f1:.2f}; on the {len(j) - len(ag)} where they disagree the judge accepts {j.g[j.y_1 != j.y_2].mean():.0%}")

    print("\n== B. Batch 4, second coder only ==")
    k = pd.read_csv(L / "batch4" / "key.csv")
    b = code(rd(L / "coded_batch4_AE.csv")).merge(k, on="clip_id")
    b["g"] = b.conf >= 50
    b["part"] = np.where(b.stratum == "under18_accepted", "under 18 months, judge-accepted", "18 months and over")
    print(f"coded {len(b)} of {len(k)} clips; children {b.child_id.nunique()}; by stratum {b.stratum.value_counts().sort_index().to_dict()}")
    m = b[b.part == "18 months and over"]
    print(f"\nPart A (18+ months, unfiltered child-labelled words): n {len(m)}, children {m.child_id.nunique()}")
    print("  what the clip is:", (m.assign(what=np.where(m.y, "target-child word", np.where(m.tc, "target child, not that word", m.grp))).what.value_counts(normalize=True).round(2)).to_dict())
    lo, hi = wilson(m.y.sum(), len(m))
    print(f"  target-child word {m.y.mean():.0%} [{lo:.0%}, {hi:.0%}] (lenient {m.ylen.mean():.0%}); target child speaking {m.tc.mean():.0%}")
    for bd, g in m.groupby("band"):
        print(f"    band {bd}: n {len(g)}, target-child word {g.y.mean():.0%}, judge accepts {g.g.mean():.0%}, of accepted real {g.y[g.g].mean():.0%} (n {g.g.sum()})")
    for nm, y in [("strict", m.y), ("lenient", m.ylen)]:
        p, rc, f1 = prf(y, m.g)
        kids = list(m.child_id.unique())
        bs = [prf(z[nm], z.g)[2] for z in (pd.concat([m.assign(strict=m.y, lenient=m.ylen)[m.child_id == c] for c in rng.choice(kids, len(kids))]) for _ in range(1000))]
        print(f"  Argon judge at 50 ({nm}): P {p:.2f} R {rc:.2f} F1 {f1:.2f} [{np.percentile(bs, 2.5):.2f}, {np.percentile(bs, 97.5):.2f}] | accept-all F1 {2 * y.sum() / (len(y) + y.sum()):.2f} | AUC {auc(y, m.conf):.2f}")
    print("  other cut-offs (strict):", {c: "P %.2f R %.2f F1 %.2f keep %.0f%%" % (*prf(m.y, m.conf >= c), 100 * (m.conf >= c).mean()) for c in (30, 50, 70, 90)})
    print(f"  other signals, AUC for target-child word: ASR word score {auc(m.y, m.score.fillna(m.score.median())):.2f}, rerun key-child at the word {auc(m.y, m.kchi_at):.2f}, no other child at the word {auc(m.y, -m.och_at):.2f}")
    fp = m[m.g & ~m.y]
    print(f"  judge false accepts (n {len(fp)}):", np.where(fp.tc, "target child, not that word", fp.grp).tolist() and pd.Series(np.where(fp.tc, "target child, not that word", fp.grp)).value_counts().to_dict())
    fn = m[~m.g & m.y]
    print(f"  judge false rejects: {len(fn)} of {m.y.sum()} real words; their judge confidence quartiles {fn.conf.quantile([.25, .5, .75]).round(0).tolist() if len(fn) else []}")
    print("  by home:", {h: f"n {len(g)}, real {g.y.mean():.0%}, other child speaking {(g.grp == 'other child').mean():.0%}, child unsure {(g.grp == 'child, unsure which').mean():.0%}" for h, g in m.groupby("home")})

    u = b[b.part != "18 months and over"]
    lo, hi = wilson(u.y.sum(), len(u))
    print(f"\nPart B (12-18 months, only words the judge accepted): n {len(u)}, children {u.child_id.nunique()}")
    print(f"  target-child word {u.y.mean():.0%} [{lo:.0%}, {hi:.0%}] (lenient {u.ylen.mean():.0%}); target child speaking {u.tc.mean():.0%}")
    print("  what the clip is:", (u.assign(what=np.where(u.y, "target-child word", np.where(u.tc, "target child, not that word", u.grp))).what.value_counts(normalize=True).round(2)).to_dict())
    pc = u.groupby("child_id").y.agg(["sum", "size"])
    print("  per child (real of coded), sorted:", sorted([f"{int(s)}/{int(n)}" for s, n in zip(pc["sum"], pc["size"])]))

    print(f"  judge confidence within Part B: AUC {auc(u.y, u.conf):.2f}; real at 90+ {u.y[u.conf >= 90].mean():.0%} (n {(u.conf >= 90).sum()}), below 90 {u.y[u.conf < 90].mean():.0%} (n {(u.conf < 90).sum()})")
    print("  by home:", {h: f"n {len(g)}, real {g.y.mean():.0%}" for h, g in u.groupby("home")})
    print("\njudge's own speaker label (rows) by coder's speaker group (columns), all 75:")
    print(pd.crosstab(b.argon_speaker.fillna("(none)"), b.grp).to_string())
    print("\n'another child in the clip' (coder) against the detector, all 75:")
    b["oc"] = b.other_child_in_clip.str.strip()
    print(pd.crosstab(b.oc, [b.home]).to_string())
    print("  coder hears another child:", b.oc.value_counts(normalize=True).round(2).to_dict(), "| rerun other-child at the word > 0:", f"{(b.och_at > 0).mean():.0%}")
    print("  target-child word rate by coder's answer:", {o: f"{g.y.mean():.0%} (n {len(g)})" for o, g in b.groupby("oc")})

    print("\n== C. Windows (second coder, 8 of 40) ==")
    w = rd(L / "coded_batch4_windows_AE.csv").merge(pd.read_csv(L / "batch4" / "windows_key.csv"), on="clip_id")
    w["listed"] = w.chi_words.map(lambda s: len([x for x in s.replace(";", ",").split(",") if x.strip()]))
    w["missing"] = pd.to_numeric(w.chi_missing, errors="coerce").fillna(0)
    print(f"windows {len(w)} ({w.kind.value_counts().to_dict()}); windows where the coder heard target-child words: {((w.listed + w.missing) > 0).sum()}")
    print(f"target-child words heard: {int(w.listed.sum() + w.missing.sum())}, of which in the transcript {int(w.listed.sum())}, not in the transcript {int(w.missing.sum())}")
    print("by window kind:", {kd: f"heard {int(g.listed.sum() + g.missing.sum())}, missing {int(g.missing.sum())}" for kd, g in w.groupby('kind')})


if __name__ == "__main__":
    main()
