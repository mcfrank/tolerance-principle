"""BabyView export v2: detection curve from parent-ticked verbs, and estimates of verbs known.

Stage 3. Among checklist verbs the parent ticked, how does the chance of seeing the verb in
         m accepted verb tokens depend on the verb's input frequency?
Stage 4. Estimate verbs known (N) and irregular verbs known (e) per administration by
         counting each verb seen as 1 / P(seen), under two rules for "seen":
           A  at least one accepted token
           B  accepted tokens in at least two recordings
         Each rule has its own detection curve. If single-token types were mostly false,
         rule A would give a much larger N than rule B.
Stage 5. Growth check, and the irregular share against the candidate thresholds.
"""
import warnings

import numpy as np
import pandas as pd
from scipy.optimize import minimize

warnings.filterwarnings("ignore")
pd.set_option("display.width", 240)
pd.set_option("display.max_rows", 200)
V2 = "data/babyview/v2/"
W_MAX = 20.0


def detect(m, r, w):
    kappa, gamma, alpha = np.exp(w[0]), w[1], np.exp(w[2])
    return 1 - (1 + m * kappa * r**gamma / alpha) ** (-alpha)


def fit(seen, m, r):
    def nll(w):
        p = detect(m, r, w).clip(1e-9, 1 - 1e-9)
        return -(np.log(p[seen]).sum() + np.log(1 - p[~seen]).sum())
    best = None
    bounds = [(np.log(1e-3), np.log(200)), (0.1, 1.5), (np.log(0.05), np.log(50))]
    for start in ([0.0, 0.7, 0.0], [2.0, 1.0, -1.0], [-2.0, 0.4, 1.0]):
        o = minimize(nll, start, method="L-BFGS-B", bounds=bounds)
        if best is None or o.fun < best.fun:
            best = o
    return best.x


if __name__ == "__main__":
    import sys
    sys.path.insert(0, "data")
    import bv_v2_checks as C
    counts, totals, items, ws, lex = C.load()
    lex["r"] = lex.n_input / lex.n_input.sum()
    p = C.paired(ws, counts, totals)
    p["r"] = p.lemma.map(lex.r)
    home = totals.groupby("child_id").multi_child_home.first()

    # ---- Stage 3: detection among ticked verbs ----
    cal = p[p.known & (p.m >= 300) & (p.age >= 18)]
    print(f"Stage 3. Calibration set: {len(cal)} ticked child-verb pairs from "
          f"{cal.groupby(['child_id', 'age']).ngroups} administrations ({cal.child_id.nunique()} children)")
    wA = fit((cal.n_acc50 >= 1).values, cal.m.values, cal.r.values)
    wB = fit((cal.n_rec_acc50 >= 2).values, cal.m.values, cal.r.values)
    for name, w in [("A (one accepted token)", wA), ("B (two recordings)", wB)]:
        print(f"  rule {name}: kappa {np.exp(w[0]):.2f}, gamma {w[1]:.2f}, alpha {np.exp(w[2]):.2f}")
    cal = cal.assign(pA=detect(cal.m.values, cal.r.values, wA), pB=detect(cal.m.values, cal.r.values, wB),
                     fq=pd.qcut(cal.r, 4, labels=["rarest", "2nd", "3rd", "most frequent"]),
                     mb=pd.cut(cal.m, [0, 1000, 3000, 1e9], labels=["300-1000", "1000-3000", "3000+"]))
    chk = cal.groupby(["mb", "fq"], observed=True).agg(pairs=("lemma", "size"),
                                                       seen_A=("n_acc50", lambda x: (x >= 1).mean()), fit_A=("pA", "mean"),
                                                       seen_B=("n_rec_acc50", lambda x: (x >= 2).mean()), fit_B=("pB", "mean")).round(2)
    print("  observed against fitted detection, by tokens in window and verb frequency:")
    print(chk.to_string())
    # is the curve the same in homes with and without siblings?
    for h, lab in [(0, "single-child"), (1, "siblings")]:
        d = cal[cal.child_id.map(home) == h]
        print(f"  {lab}: observed {np.mean(d.n_acc50 >= 1):.2f} vs fitted {d.pA.mean():.2f} (rule A); "
              f"{np.mean(d.n_rec_acc50 >= 2):.2f} vs {d.pB.mean():.2f} (rule B)")

    # ---- Stage 4: estimates per administration ----
    check = set(ws.lemma)
    irr = set(lex.index[lex.irregular == 1])
    onset = items[(items.form == "WS") & (items.item_kind == "word_endings_verbs")].assign(
        yes=lambda d: d.value.isin(["produces", "sometimes", "often"])).groupby(["child_id", "age_month"]).yes.sum()
    rows = []
    for (cid, age), g in p.groupby(["child_id", "age"]):
        m = g.m.iloc[0]
        if m < 500 or age < 18:
            continue
        w = counts[(counts.child_id == cid) & counts.age_month.between(age - 2, age + 2)]
        a = w.groupby("lemma")[["n_acc50", "n_rec_acc50"]].sum()
        a = a[a.index.isin(lex.index)]
        r = lex.r.reindex(a.index).values
        is_irr = a.index.isin(irr)
        out = dict(child=cid, age=age, m=int(m), siblings=home.get(cid), ticked=int(g.known.sum()),
                   ticked_irr=int((g.known & g.lemma.isin(irr)).sum()),
                   overreg_forms=int(onset.get((cid, age), 0)))
        for rule, wts, seen in [("A", wA, (a.n_acc50 >= 1).values), ("B", wB, (a.n_rec_acc50 >= 2).values)]:
            wt = np.minimum(1 / detect(m, r, wts), W_MAX)
            out[f"seen_{rule}"] = int(seen.sum())
            out[f"N_{rule}"] = wt[seen].sum()
            out[f"e_{rule}"] = wt[seen & is_irr].sum()
            out[f"N_{rule}_on"] = wt[seen & a.index.isin(check)].sum()
            out[f"far_{rule}"] = wt[seen & (wt > 5)].sum() / max(wt[seen].sum(), 1e-9)
        rows.append(out)
    e = pd.DataFrame(rows)
    e.to_csv(V2 + "estimates.csv", index=False)
    for rule in "AB":
        e[f"share_{rule}"] = e[f"e_{rule}"] / e[f"N_{rule}"]
        e[f"TP_{rule}"] = e[f"N_{rule}"] / np.log(e[f"N_{rule}"])
    show = e[["child", "age", "m", "siblings", "ticked", "seen_A", "N_A", "N_B", "N_A_on", "e_A", "e_B", "share_A", "share_B", "far_A", "overreg_forms"]]
    print(f"\nStage 4. Estimates for {len(e)} administrations with 500+ accepted verb tokens within two months")
    print(show.round(2).to_string(index=False))
    print(f"\nRule A against rule B, total verbs: median ratio {np.median(e.N_A / e.N_B):.2f} "
          f"(quartiles {np.quantile(e.N_A / e.N_B, .25):.2f}-{np.quantile(e.N_A / e.N_B, .75):.2f}); "
          f"correlation {np.corrcoef(np.log(e.N_A), np.log(e.N_B))[0, 1]:.2f}")
    print(f"Checklist verbs: estimated known (rule A) against ticked by parent: median ratio "
          f"{np.median(e.N_A_on / e.ticked.clip(lower=1)):.2f}; estimate capped at 103")
    print(f"Share of the rule-A estimate carried by verbs counted more than 5 times: median {e.far_A.median():.2f}")

    # ---- Stage 5: growth check ----
    print("\nStage 5. Does the estimate track anything other than sample size?")
    for col, lab in [("m", "log tokens in window"), ("age", "age"), ("ticked", "checklist verbs ticked")]:
        x = np.log(e[col]) if col == "m" else e[col]
        print(f"  correlation of log N (rule A / B) with {lab}: {np.corrcoef(np.log(e.N_A), x)[0,1]:.2f} / {np.corrcoef(np.log(e.N_B), x)[0,1]:.2f}"
              f"   | raw types seen: {np.corrcoef(np.log(e.seen_A), x)[0,1]:.2f}")
    import statsmodels.api as sm  # noqa
    for rule in "AB":
        X = sm.add_constant(np.column_stack([np.log(e.m), e.ticked]))
        fitm = sm.OLS(np.log(e[f"N_{rule}"]).values, X).fit()
        print(f"  rule {rule}: log N ~ log tokens + ticked: slope on log tokens {fitm.params[1]:.2f} (se {fitm.bse[1]:.2f}); "
              f"per 10 ticked verbs {10*fitm.params[2]:.3f} (se {10*fitm.bse[2]:.3f})")
    within = []
    for cid, g in e.sort_values("age").groupby("child"):
        if len(g) >= 2:
            within.append((g.N_A.iloc[-1] / g.N_A.iloc[0], g.N_B.iloc[-1] / g.N_B.iloc[0], g.age.iloc[-1] - g.age.iloc[0], g.seen_A.iloc[-1] / g.seen_A.iloc[0], g.m.iloc[-1] / g.m.iloc[0]))
    wv = np.array(within)
    print(f"  same child, first to last administration ({len(wv)} children, median gap {np.median(wv[:,2]):.0f} months): "
          f"N grows x{np.median(wv[:,0]):.2f} (rule A), x{np.median(wv[:,1]):.2f} (rule B); raw types x{np.median(wv[:,3]):.2f}; tokens x{np.median(wv[:,4]):.2f}")

    print("\n  By home:")
    for h, lab in [(0, "single-child homes"), (1, "homes with siblings")]:
        d = e[e.siblings == h]
        print(f"   {lab}: {len(d)} administrations, {d.child.nunique()} children; "
              f"corr(log N_A, log tokens) {np.corrcoef(np.log(d.N_A), np.log(d.m))[0,1]:.2f}, with ticked {np.corrcoef(np.log(d.N_A), d.ticked)[0,1]:.2f}, with age {np.corrcoef(np.log(d.N_A), d.age)[0,1]:.2f}; "
              f"median verb types seen {d.seen_A.median():.0f} against {d.ticked.median():.0f} ticked")
    low = e[e.ticked <= 15]
    print(f"   administrations where the parent ticks 15 or fewer of 103 verbs: {len(low)} (siblings in {int((low.siblings == 1).sum())}); "
          f"median accepted verb tokens {low.m.median():.0f}, verb types seen {low.seen_A.median():.0f}, in 2+ recordings {low.seen_B.median():.0f}")

    print("\nIrregular share against thresholds (administrations with 1000+ tokens)")
    b = e[e.m >= 1000]
    for rule in "AB":
        print(f"  rule {rule}: median N {b[f'N_{rule}'].median():.0f}, e {b[f'e_{rule}'].median():.0f}, share {b[f'share_{rule}'].median():.2f}; "
              f"within N/ln N: {np.mean(b[f'e_{rule}'] <= b[f'TP_{rule}']):.0%}; under 30%: {np.mean(b[f'share_{rule}'] < .3):.0%}; under 50%: {np.mean(b[f'share_{rule}'] < .5):.0%}")
    print(f"  of these {len(b)} administrations, parent reports at least one overregularised verb form in {int((b.overreg_forms > 0).sum())}")
