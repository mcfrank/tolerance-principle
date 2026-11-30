"""Follow-up checks on 12_leakage.py's saved tables (aggregates only).

  a. Within-child stability: the same children's false-token rate per adult token under 12
     months and at 12-14 and 14-18 months (ages with almost no CDI-reported verbs).
  b. CDI-negative verbs against each child's own under-12-month rate (observed / expected
     if the rate were stable).
  c. Matched discrimination (CDI-positive vs CDI-negative verb, same administration, same
     log2 bin of adult count) split by how frequent the verb is in the adults' speech.

Usage: python 13_leakage_checks.py --work /data2/mcfrank/tp_babyview
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.width", 250)


def boot(n, d, B=2000, seed=0):
    """sum(n)/sum(d) over children with a bootstrap 95% interval."""
    n, d = np.asarray(n, float), np.asarray(d, float)
    i = np.random.default_rng(seed).integers(0, len(n), (B, len(n)))
    with np.errstate(divide="ignore", invalid="ignore"):
        bs = n[i].sum(1) / d[i].sum(1)
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    return f"{n.sum() / d.sum():.3f} [{lo:.3f}, {hi:.3f}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    P2 = a.work / "p2"
    tb = pd.read_csv(P2 / "aim1_band_sums.csv")
    tb["lo"] = tb.band.str.extract(r"\[(\d+)").astype(int)
    tb["g"] = np.select([tb.lo < 12, tb.lo == 12, tb.lo == 14], ["u12", "12-14", "14-18"], "later")
    s = tb.groupby(["child_id", "g"]).sum(numeric_only=True)

    print("a. Within-child change in child-labelled tokens per adult token (later / under 12 months)")
    print("   children need at least 1,000 adult verb tokens in both windows")
    rows = []
    for later in ["12-14", "14-18"]:
        y, l = s.xs("u12", level="g"), s.xs(later, level="g")
        ids = y.index.intersection(l.index)
        ids = [c for c in ids if y.A_verb[c] >= 1000 and l.A_verb[c] >= 1000]
        y, l = y.loc[ids], l.loc[ids]
        for name, k, den in [("verbs, raw", "K_verb", "A_verb"), ("verbs, filtered", "Kf_verb", "A_verb"),
                             ("all words, raw", "K_all", "A_all"),
                             ("rerun-adult flag", "k_adultflag", "A_all")]:
            ry, rl = y[k] / y[den], l[k] / l[den]
            ratio = rl / ry
            # pooled ratio of rates, bootstrapped over children
            i = np.random.default_rng(0).integers(0, len(ids), (2000, len(ids)))
            bs = (l[k].values[i].sum(1) / l[den].values[i].sum(1)) / (y[k].values[i].sum(1) / y[den].values[i].sum(1))
            est = (l[k].sum() / l[den].sum()) / (y[k].sum() / y[den].sum())
            rows.append(dict(window=later, measure=name, kids=len(ids),
                             rate_u12=round(y[k].sum() / y[den].sum(), 4),
                             rate_later=round(l[k].sum() / l[den].sum(), 4),
                             ratio=f"{est:.2f} [{np.percentile(bs, 2.5):.2f}, {np.percentile(bs, 97.5):.2f}]",
                             kids_increasing=int((ratio > 1).sum()),
                             median_child_ratio=round(float(ratio.median()), 2),
                             rank_corr=round(float(ry.rank().corr(rl.rank())), 2)))
    print(pd.DataFrame(rows).to_string(index=False))

    va = pd.read_csv(P2 / "aim1_verb_admin.csv")
    y = s.xs("u12", level="g")
    lam = (y.K_cdi / y.A_cdi)[y.A_cdi >= 500]
    lamf = (y.Kf_cdi / y.A_cdi)[y.A_cdi >= 500]
    va["cb"] = pd.cut(va.age_month, [0, 14, 18, 22, 26, 99], right=False).astype(str)
    neg = va[~va.pos & va.child_id.isin(lam.index)].copy()
    neg["E"] = neg.child_id.map(lam) * neg.A
    neg["Ef"] = neg.child_id.map(lamf) * neg.A
    print(f"\nb. CDI-negative verbs: observed K over expected from the child's own under-12-month rate "
          f"({len(lam)} children with that rate)")
    rows = []
    for cb, g in neg.groupby("cb"):
        c = g.groupby("child_id")[["K", "Kf", "E", "Ef"]].sum()
        rows.append(dict(cdi_age=cb, kids=len(c), raw=boot(c.K, c.E), filtered=boot(c.Kf, c.Ef)))
    print(pd.DataFrame(rows).to_string(index=False))

    print("\nc. Matched discrimination at 18+ months by the verb's adult count in the window")
    print("   (probability the CDI-positive verb has the higher child-labelled count; ties = 0.5)")
    o = va[va.age_month >= 18].copy()
    o["abin"] = pd.cut(o.A, [-1, 0, 9, 49, 199, 1e9], labels=["0", "1-9", "10-49", "50-199", "200+"]).astype(str)
    rows = []
    for (c, am, form), m in o.groupby(["child_id", "age_month", "form"]):
        for ab, mm in m.groupby("abin"):
            p, n = mm[mm.pos], mm[~mm.pos]
            if len(p) == 0 or len(n) == 0:
                continue
            same = p.l2.values[:, None] == n.l2.values[None, :]
            r = dict(child_id=c, abin=ab, pairs=same.sum())
            for sc in ["K", "Kf"]:
                sp, sn = p[sc].values[:, None], n[sc].values[None, :]
                r["w_" + sc] = (((sp > sn) + 0.5 * (sp == sn)) * same).sum()
                r["tie_" + sc] = ((sp == sn) * same).sum()
            rows.append(r)
    au = pd.DataFrame(rows)
    out = []
    for ab in ["0", "1-9", "10-49", "50-199", "200+"]:
        c = au[au.abin == ab].groupby("child_id").sum(numeric_only=True)
        c = c[c.pairs > 0]
        out.append(dict(adult_count=ab, kids=len(c), pairs=int(c.pairs.sum()),
                        K=boot(c.w_K, c.pairs), Kf=boot(c.w_Kf, c.pairs),
                        ties_K=round(c.tie_K.sum() / c.pairs.sum(), 3)))
    print(pd.DataFrame(out).to_string(index=False))
    z = o.assign(zero=o.K == 0).groupby("pos").agg(rows=("K", "size"), share_K0=("zero", "mean"),
                                                   median_A=("A", "median"), median_K=("K", "median"))
    print("\n   18+ months, verb-administration rows by parent report")
    print(z.round(3).to_string())


if __name__ == "__main__":
    main()
