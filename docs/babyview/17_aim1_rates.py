"""Aim 1 follow-ups on the tables from 16_aim1_tables.py. Prints aggregates only.

  A. False child-labelled verb tokens under three exposures: per adult verb token, per hour
     of child speech in the VTC rerun, per hour of the transcript's child-labelled stretches.
     Stable = the same children's rate does not change from under 12 months to 12-18 months,
     ages when parents report almost no verbs.
  B. A two-exposure model fitted to recordings under 12 months,
         K = lambda * (adult verb tokens) + mu * (seconds of child speech),
     and how well it predicts later recordings (observed / expected).
  C. CDI verbs: observed / expected by parent report, and how many verbs exceed the expected
     false count, for verbs the adults say often enough.
  D. Do child-labelled counts of verbs the parent has NOT ticked predict which verbs are
     ticked at the child's next CDI, among verbs the adults say equally often? Real but
     unreported productions should; false tokens should not.

Intervals are child-level bootstrap 95% (the model in B is not refitted in the bootstrap).

Usage: python 17_aim1_rates.py --work /data2/mcfrank/tp_babyview
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
EDGES = [0, 10, 12, 14, 18, 22, 26, 30, 99]
CDI_EDGES = [0, 14, 18, 22, 26, 99]


def boot(c, num, den, B=2000, fmt="{:.3f}"):
    """sum(num)/sum(den) over the rows of c (one row per child), with a bootstrap interval."""
    n, d = c[num].values.astype(float), c[den].values.astype(float)
    if len(c) == 0 or d.sum() == 0:
        return "–"
    i = np.random.default_rng(0).integers(0, len(c), (B, len(c)))
    with np.errstate(divide="ignore", invalid="ignore"):
        bs = n[i].sum(1) / d[i].sum(1)
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    return (fmt + " [" + fmt + ", " + fmt + "]").format(n.sum() / d.sum(), lo, hi)


def by_child(d, cols):
    return d.groupby("child_id")[cols].sum().reset_index()


def fit(y, X, iters=30):
    """Non-negative Poisson fit of y = X b (identity link, no intercept) by reweighted least squares."""
    b = np.full(X.shape[1], 0.0)
    for j in range(X.shape[1]):
        b[j] = y.sum() / X[:, j].sum() / X.shape[1]
    for _ in range(iters):
        w = 1.0 / np.maximum(X @ b, 0.5)
        active = np.ones(X.shape[1], bool)
        while True:
            Xa = X[:, active] * np.sqrt(w)[:, None]
            sol = np.linalg.lstsq(Xa, y * np.sqrt(w), rcond=None)[0]
            if (sol >= 0).all() or active.sum() == 1:
                break
            idx = np.flatnonzero(active)
            active[idx[np.argmin(sol)]] = False
        b = np.zeros(X.shape[1])
        b[active] = np.maximum(sol, 0)
    return b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    W, P2 = a.work, a.work / "p2"
    v = pd.read_csv(P2 / "aim1_video.csv")
    vv = pd.read_csv(P2 / "aim1_video_verb.csv")
    v["band"] = pd.cut(v.age, EDGES, right=False).astype(str)
    v["kchi_h"], v["orig_h"], v["A_k"] = v.kchi_sec / 3600, v.orig_sec / 3600, v.A_verb / 1000
    order = [str(x) for x in pd.cut(pd.Series(EDGES[:-1]), EDGES, right=False)]
    expo = [("per 1,000 adult verb tokens", "A_k"), ("per hour of rerun child speech", "kchi_h"),
            ("per hour of transcript child stretches", "orig_h")]

    print("A. Child-labelled verb tokens (K) under three exposures, by age band")
    rows = []
    for b in order:
        g = v[v.band == b]
        c = by_child(g, ["K_verb", "A_k", "kchi_h", "orig_h", "kchi_sec", "adult_sec"])
        r = dict(band=b, kids=len(c), K_verb=int(c.K_verb.sum()),
                 child_per_adult_speech=round(c.kchi_sec.sum() / c.adult_sec.sum(), 3))
        for name, col in expo:
            r[name] = boot(c, "K_verb", col, fmt="{:.1f}")
        rows.append(r)
    print(pd.DataFrame(rows).to_string(index=False))

    print("\n   Within-child change from under 12 months (ratio of rates; children with at least "
          "1,000 adult verb tokens in both windows)")
    v["g"] = np.select([v.age < 12, v.age < 14, v.age < 18], ["u12", "12-14", "14-18"], "later")
    s = v.groupby(["child_id", "g"])[["K_verb", "A_verb", "A_k", "kchi_h", "orig_h"]].sum()
    rows = []
    for later in ["12-14", "14-18"]:
        y, l = s.xs("u12", level="g"), s.xs(later, level="g")
        ids = [c for c in y.index.intersection(l.index) if y.A_verb[c] >= 1000 and l.A_verb[c] >= 1000]
        y, l = y.loc[ids], l.loc[ids]
        i = np.random.default_rng(0).integers(0, len(ids), (2000, len(ids)))
        for name, col in expo:
            bs = ((l.K_verb.values[i].sum(1) / l[col].values[i].sum(1))
                  / (y.K_verb.values[i].sum(1) / y[col].values[i].sum(1)))
            est = (l.K_verb.sum() / l[col].sum()) / (y.K_verb.sum() / y[col].sum())
            child = (l.K_verb / l[col]) / (y.K_verb / y[col])
            rows.append(dict(window=later, exposure=name, kids=len(ids),
                             ratio=f"{est:.2f} [{np.percentile(bs, 2.5):.2f}, {np.percentile(bs, 97.5):.2f}]",
                             median_child_ratio=round(float(child.median()), 2),
                             kids_increasing=int((child > 1).sum())))
    print(pd.DataFrame(rows).to_string(index=False))

    # ---- B. models fitted under 12 months ---------------------------------------------
    def models(kcol, acol):
        y = v[v.age < 12]
        out = {"adult tokens only": (fit(y[kcol].values.astype(float), y[[acol]].values.astype(float)), [acol]),
               "child seconds only": (fit(y[kcol].values.astype(float), y[["kchi_sec"]].values), ["kchi_sec"]),
               "both": (fit(y[kcol].values.astype(float), y[[acol, "kchi_sec"]].values.astype(float)),
                        [acol, "kchi_sec"])}
        return out

    print("\nB. Models fitted to recordings under 12 months (whitelist verbs), then applied to every band")
    ms = models("K_verb", "A_verb")
    for name, (b, cols) in ms.items():
        print(f"   {name}: " + ", ".join(f"{c} = {x:.5f}" for c, x in zip(cols, b)))
        v["E_" + name] = v[cols].values @ b
    b_both = ms["both"][0]
    y = v[v.age < 12]
    print(f"   under 12 months, share of expected false tokens from child speech (both): "
          f"{b_both[1] * y.kchi_sec.sum() / (y[['A_verb', 'kchi_sec']].values @ b_both).sum():.2f}")
    rows = []
    for b in order:
        c = by_child(v[v.band == b], ["K_verb"] + ["E_" + n for n in ms])
        r = dict(band=b, kids=len(c))
        for n in ms:
            r["obs/exp, " + n] = boot(c, "K_verb", "E_" + n, fmt="{:.2f}")
        rows.append(r)
    print(pd.DataFrame(rows).to_string(index=False))
    # child-specific scale from the child's own under-12-month recordings
    cs = by_child(v[v.age < 12], ["K_verb", "E_both"])
    cs = cs[cs.E_both >= 200]
    scale = dict(zip(cs.child_id, cs.K_verb / cs.E_both))
    v["E_scaled"] = v.E_both * v.child_id.map(scale)
    rows = []
    for b in order[2:]:
        c = by_child(v[(v.band == b) & v.child_id.isin(scale)], ["K_verb", "E_both", "E_scaled"])
        rows.append(dict(band=b, kids=len(c), pooled=boot(c, "K_verb", "E_both", fmt="{:.2f}"),
                         child_scaled=boot(c, "K_verb", "E_scaled", fmt="{:.2f}")))
    print(f"\n   'both' model with a child-specific scale ({len(scale)} children with under-12-month data; "
          f"scale range {min(scale.values()):.2f} to {max(scale.values()):.2f})")
    print(pd.DataFrame(rows).to_string(index=False))

    # ---- C. CDI verbs -------------------------------------------------------------------
    mc = models("K_cdi", "A_cdi")
    lam0 = mc["adult tokens only"][0][0]
    lam, mu = mc["both"][0]
    y = v[v.age < 12].assign(E=lambda d: lam * d.A_cdi + mu * d.kchi_sec)
    cs = by_child(y, ["K_cdi", "E"])
    cs = cs[cs.E >= 100]
    cscale = dict(zip(cs.child_id, cs.K_cdi / cs.E))
    ci = pd.read_csv(W / "export" / "cdi_items.csv", dtype={"value": str})
    ci = ci[(ci.item_kind == "word") & (ci.category == "action_words")].copy()
    ci["lemma"] = ci.item_definition.str.replace(" (action)", "", regex=False).str.strip()
    ci["pos"] = ci.value == "produces"
    ci = ci.groupby(["child_id", "age_month", "lemma"]).pos.any().reset_index()
    rows = []
    for (c, am), items in ci.groupby(["child_id", "age_month"]):
        w = v[(v.child_id == c) & (v.age >= am - 2) & (v.age < am + 3)]
        if w.A_all.sum() < 10000:
            continue
        x = vv[(vv.child_id == c) & (vv.age >= am - 2) & (vv.age < am + 3)].groupby("lemma")[["K", "A"]].sum()
        m = items.merge(x, left_on="lemma", right_index=True, how="left").fillna({"K": 0, "A": 0})
        r_w = (lam * w.A_cdi.sum() + mu * w.kchi_sec.sum()) / max(w.A_cdi.sum(), 1)
        rows.append(m.assign(E_old=lam0 * m.A, E_new=r_w * m.A, E_child=r_w * cscale.get(c, np.nan) * m.A))
    va = pd.concat(rows)
    va["cband"] = pd.cut(va.age_month, CDI_EDGES, right=False).astype(str)
    print(f"\nC. CDI verbs (fit on CDI verbs: adult-only rate {lam0:.4f}; both: {lam:.4f} per adult token "
          f"+ {mu * 3600:.1f} per hour of child speech)")
    print("   observed / expected false tokens, by CDI age and parent report")
    rows = []
    for (cb, pos), g in va.groupby(["cband", "pos"]):
        c = by_child(g, ["K", "E_old", "E_new"])
        g2 = g[g.E_child.notna()]
        c2 = by_child(g2, ["K", "E_child"])
        rows.append(dict(cdi_age=cb, ticked=pos, kids=len(c), verb_rows=len(g), K=int(g.K.sum()),
                         adult_only=boot(c, "K", "E_old", fmt="{:.2f}"),
                         adult_plus_child_speech=boot(c, "K", "E_new", fmt="{:.2f}"),
                         kids_scaled=len(c2), child_scaled=boot(c2, "K", "E_child", fmt="{:.2f}")))
    print(pd.DataFrame(rows).to_string(index=False))

    young = va[(va.age_month < 18) & ~va.pos & (va.E_new > 1)]
    phi = float(((young.K - young.E_new) ** 2 / young.E_new).mean())
    va["det"] = ((va.K >= 3) & (va.K > va.E_new + 2 * np.sqrt(phi * va.E_new))).astype(int)
    va["one"] = 1
    va["abin"] = pd.cut(va.A, [-1, 9, 49, 1e9], labels=["0-9", "10-49", "50+"]).astype(str)
    print(f"\n   verbs above the expected false count (K >= 3 and K > E + 2 sqrt(phi E); overdispersion "
          f"phi = {phi:.1f} from unticked verbs under 18 months)")
    rows = []
    for (ab, cb, pos), g in va[va.abin != "0-9"].groupby(["abin", "cband", "pos"]):
        c = by_child(g, ["det", "one"])
        rows.append(dict(adult_tokens=ab, cdi_age=cb, ticked=pos, kids=len(c), verb_rows=len(g),
                         share_above=boot(c, "det", "one", fmt="{:.2f}")))
    print(pd.DataFrame(rows).to_string(index=False))
    o = va[va.age_month >= 18]
    per = o.groupby(["child_id", "age_month"]).apply(
        lambda g: pd.Series(dict(verbs=len(g), ticked=g.pos.sum(), a50=(g.A >= 50).sum(),
                                 ticked_a50=(g.pos & (g.A >= 50)).sum(), a10=(g.A >= 10).sum(),
                                 ticked_a10=(g.pos & (g.A >= 10)).sum())))
    print(f"\n   coverage at 18+ months ({len(per)} administrations): median verbs with 50+ adult tokens "
          f"{per.a50.median():.0f} of {per.verbs.median():.0f}; with 10+ {per.a10.median():.0f}; "
          f"share of ticked verbs with 50+ {per.ticked_a50.sum() / per.ticked.sum():.2f}, "
          f"with 10+ {per.ticked_a10.sum() / per.ticked.sum():.2f}")

    # ---- D. do counts of unticked verbs predict the next CDI? -----------------------------
    for label, before_only in [("up to the next CDI", False), ("before the first CDI only", True)]:
        rows = []
        for c, g in ci.groupby("child_id"):
            ages = sorted(g.age_month.unique())
            for t1, t2 in zip(ages[:-1], ages[1:]):
                hi = t1 if before_only else min(t1 + 3, t2)
                w = v[(v.child_id == c) & (v.age >= t1 - 2) & (v.age < hi)]
                if w.A_all.sum() < 5000:
                    continue
                i1, i2 = g[g.age_month == t1], g[g.age_month == t2]
                m = i1[~i1.pos][["lemma"]].merge(i2[["lemma", "pos"]], on="lemma").rename(columns={"pos": "new"})
                x = vv[(vv.child_id == c) & (vv.age >= t1 - 2) & (vv.age < hi)].groupby("lemma")[["K", "A"]].sum()
                m = m.merge(x, left_on="lemma", right_index=True, how="left").fillna({"K": 0, "A": 0})
                rows.append(m.assign(child_id=c, t1=t1, t2=t2))
        lg = pd.concat(rows)
        lg["l2"] = np.floor(np.log2(lg.A + 1)).astype(int)
        lg["grp"] = np.select([lg.t1 < 18, lg.t1 < 22], ["<18", "18-21"], "22+")
        lg["abin"] = pd.cut(lg.A, [-1, 9, 49, 1e9], labels=["0-9", "10-49", "50+"]).astype(str)
        print(f"\nD ({label}; recordings from 2 months before the first CDI). Verbs unticked at one CDI: does "
              f"the child-labelled count predict which get ticked at the next?\n   {lg.groupby(['child_id', 't1']).ngroups} consecutive CDI pairs, "
              f"{lg.child_id.nunique()} children, {len(lg)} unticked verb rows, {int(lg.new.sum())} newly ticked; "
              f"median gap {(lg.t2 - lg.t1).median():.0f} months")
        prs = []
        for (c, t1), m in lg.groupby(["child_id", "t1"]):
            p, n = m[m.new], m[~m.new]
            if len(p) == 0 or len(n) == 0:
                continue
            same = p.l2.values[:, None] == n.l2.values[None, :]
            wK = (p.K.values[:, None] > n.K.values[None, :]) + 0.5 * (p.K.values[:, None] == n.K.values[None, :])
            wA = (p.A.values[:, None] > n.A.values[None, :]) + 0.5 * (p.A.values[:, None] == n.A.values[None, :])
            for ab in ["0-9", "10-49", "50+"]:
                sel = same & (p.abin.to_numpy(dtype=object)[:, None] == ab)
                prs.append(dict(child_id=c, grp=m.grp.iloc[0], abin=ab, w=(wK * sel).sum(), n=sel.sum(),
                                wA=wA.sum() if ab == "0-9" else 0, nA=wA.size if ab == "0-9" else 0))
        pr = pd.DataFrame(prs)
        rows = [dict(subset="all", kids=pr.child_id.nunique(), matched_pairs=int(pr.n.sum()),
                     P_new_has_higher_K=boot(by_child(pr, ["w", "n"]), "w", "n", fmt="{:.2f}"),
                     P_new_has_higher_A_unmatched=boot(by_child(pr, ["wA", "nA"]), "wA", "nA", fmt="{:.2f}"))]
        for col in ["grp", "abin"]:
            for key, g in pr.groupby(col):
                if g.n.sum() > 0:
                    rows.append(dict(subset=f"{col}={key}", kids=g[g.n > 0].child_id.nunique(),
                                     matched_pairs=int(g.n.sum()),
                                     P_new_has_higher_K=boot(by_child(g, ["w", "n"]), "w", "n", fmt="{:.2f}"),
                                     P_new_has_higher_A_unmatched=""))
        print(pd.DataFrame(rows).to_string(index=False))
        rows = []
        for (grp, new), g in lg[lg.A > 0].groupby(["grp", "new"]):
            c = by_child(g, ["K", "A"])
            rows.append(dict(t1=grp, newly_ticked=new, kids=len(c), verb_rows=len(g), K_per_A=boot(c, "K", "A")))
        print("\n   child-labelled tokens per adult token in that window")
        print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
