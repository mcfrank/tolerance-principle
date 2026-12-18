"""Verbs known, by the checklist-calibrated richness estimator of the vocab_correct project.

For one CDI administration, using the child's accepted verb tokens from 12 months up to the
CDI month ("tokens so far"):
    Chao1(counts) = types + singletons^2 / (2 * doubletons)      (bias-corrected form)
    calibration   = ticked verbs / Chao1(tokens of ticked verbs)
    off-list verbs known = Chao1(tokens of off-checklist verbs) * calibration
    verbs known N = ticked verbs + off-list verbs known
The calibration corrects Chao1's undercount using verbs the parent says the child knows.
Single-child homes only: in homes with siblings the accepted tokens include another child.

A hand-check in vocab_correct (661 tokens of words with one or two accepted tokens) found
71-80% of such tokens real, about equally for ticked and off-checklist words, so thinning
them changes the estimate little. No thinning is applied here.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "data")
import bv_v2_checks as C

pd.set_option("display.width", 230)
pd.set_option("display.max_rows", 200)


def chao1(n):
    n = np.asarray(n)
    n = n[n > 0]
    s, f1, f2 = len(n), np.sum(n == 1), np.sum(n == 2)
    return s + f1 * (f1 - 1) / (2 * (f2 + 1))


if __name__ == "__main__":
    counts, totals, items, ws, lex = C.load()
    home = totals.groupby("child_id").multi_child_home.first()
    irr = set(lex.index[lex.irregular == 1])
    check = set(ws.lemma)
    over = items[(items.form == "WS") & (items.item_kind == "word_endings_verbs")].assign(
        yes=lambda d: d.value.isin(["produces", "sometimes", "often"])).groupby(["child_id", "age_month"]).yes.sum()
    rows = []
    for (cid, age), g in ws.groupby(["child_id", "age_month"]):
        if age < 18:
            continue
        w = counts[(counts.child_id == cid) & counts.age_month.between(12, age) & counts.lemma.isin(lex.index)]
        n = w.groupby("lemma").n_acc50.sum()
        n = n[n > 0]
        m = int(n.sum())
        ticked = set(g.lemma[g.known])
        if m < 1000 or len(ticked) < 10:
            continue
        on_t = n[n.index.isin(ticked)]
        off = n[~n.index.isin(check)]
        cal = len(ticked) / chao1(on_t)
        N_off = chao1(off) * cal
        e_off = chao1(off[off.index.isin(irr)]) * cal
        t_irr = len(ticked & irr)
        on_all = n[n.index.isin(check)]
        rows.append(dict(child=cid, age=age, siblings=home.get(cid), m=m, ticked=len(ticked), ticked_irr=t_irr,
                         ticked_seen=len(on_t), unticked_seen=len(on_all) - len(on_t), off_seen=len(off),
                         calibration=cal, N_off=N_off, N=len(ticked) + N_off, e=t_irr + e_off,
                         N_generous=min(103, chao1(on_all) * cal) + N_off,
                         e_generous=min(46, chao1(on_all[on_all.index.isin(irr)]) * cal) + e_off,
                         overreg_forms=int(over.get((cid, age), 0))))
    r = pd.DataFrame(rows)
    for s in ("", "_generous"):
        r["share" + s] = r["e" + s] / r["N" + s]
        r["TP_limit" + s] = r["N" + s] / np.log(r["N" + s])
    r.to_csv("data/babyview/v2/richness_estimates.csv", index=False)

    one = r[r.siblings == 0]
    print(f"{len(r)} administrations qualify (1,000+ accepted verb tokens so far, 10+ verbs ticked); "
          f"{len(one)} from {one.child.nunique()} single-child homes\n")
    print("Single-child homes")
    print(one[["child", "age", "m", "ticked", "unticked_seen", "off_seen", "calibration", "N_off", "N", "e", "share", "TP_limit", "overreg_forms"]]
          .round(2).to_string(index=False))

    print("\nGrowth check (single-child homes)")
    for col, lab in [("m", "log tokens so far"), ("age", "age"), ("ticked", "verbs ticked")]:
        x = np.log(one[col]) if col == "m" else one[col]
        print(f"  correlation of log N with {lab}: {np.corrcoef(np.log(one.N), x)[0, 1]:.2f}   (off-list part alone: {np.corrcoef(np.log(one.N_off), x)[0, 1]:.2f})")
    import statsmodels.api as sm
    X = sm.add_constant(np.column_stack([np.log(one.m), one.ticked]))
    f = sm.OLS(np.log(one.N_off).values, X).fit()
    print(f"  log off-list estimate ~ log tokens + ticked: tokens {f.params[1]:.2f} (se {f.bse[1]:.2f}); per 10 ticked {10 * f.params[2]:.3f} (se {10 * f.bse[2]:.3f})")
    gr = [(g.N.iloc[-1] / g.N.iloc[0], g.N_off.iloc[-1] / g.N_off.iloc[0], g.ticked.iloc[-1] / g.ticked.iloc[0], g.m.iloc[-1] / g.m.iloc[0], g.age.iloc[-1] - g.age.iloc[0])
          for _, g in one.sort_values("age").groupby("child") if len(g) >= 2]
    gr = np.array(gr)
    print(f"  same child, first to last ({len(gr)} children, median {np.median(gr[:, 4]):.0f} months apart): N x{np.median(gr[:, 0]):.2f}, "
          f"off-list x{np.median(gr[:, 1]):.2f}, ticked x{np.median(gr[:, 2]):.2f}, tokens x{np.median(gr[:, 3]):.2f}")

    print("\nIrregular share against thresholds (single-child homes)")
    for s, lab in [("", "parent's ticks for checklist verbs"), ("_generous", "transcripts for checklist verbs")]:
        d = one
        print(f"  {lab}: median N {d['N' + s].median():.0f}, e {d['e' + s].median():.0f}, share {d['share' + s].median():.2f} "
              f"(range {d['share' + s].min():.2f}-{d['share' + s].max():.2f}); within N/ln N: {int((d['e' + s] <= d['TP_limit' + s]).sum())} of {len(d)}; "
              f"under 30%: {int((d['share' + s] < .3).sum())}; under 50%: {int((d['share' + s] < .5).sum())}")
    d = one.assign(needs=lambda x: x.e / x.TP_limit)
    print(f"  exceptions as a multiple of the N/ln N limit: median {d.needs.median():.2f} (range {d.needs.min():.2f}-{d.needs.max():.2f})")
    print(f"  parent reports an overregularised verb form in {int((one.overreg_forms > 0).sum())} of {len(one)}; "
          f"among those, within N/ln N: {int(((one.overreg_forms > 0) & (one.e <= one.TP_limit)).sum())}")
    print("\nHomes with siblings, for comparison (not trusted):")
    sib = r[r.siblings == 1]
    print(f"  {len(sib)} administrations; median N {sib.N.median():.0f}, share {sib.share.median():.2f}; corr(log N, ticked) {np.corrcoef(np.log(sib.N), sib.ticked)[0, 1]:.2f}")
