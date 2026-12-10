"""BabyView export v2 (judged child-speech layer): leak check and paired check.

Stage 1. How many verb tokens are still attributed to children too young to say verbs?
Stage 2. For CDI Words & Sentences administrations, how often is a checklist verb
         attributed to the child within two months, when the parent ticked it and when not?
"""
import numpy as np
import pandas as pd

pd.set_option("display.width", 230)
V2 = "data/babyview/v2/"
V1 = "data/babyview/"


def load():
    counts = pd.read_csv(V2 + "child_verb_counts.csv")
    totals = pd.read_csv(V2 + "child_totals.csv")
    items = pd.read_csv(V1 + "cdi_items.csv")
    lex = pd.read_csv("docs/verb_lexicon.csv").set_index("lemma")
    ws = items[(items.form == "WS") & (items.item_kind == "word") & (items.category == "action_words")].copy()
    ws["lemma"] = ws.item_definition.str.replace(r" \(.*\)", "", regex=True)
    ws["known"] = ws.value == "produces"
    return counts, totals, items, ws, lex


def paired(ws, counts, totals, half_width=2):
    """One row per administration and checklist verb, with counts in the window."""
    home = totals.groupby("child_id").multi_child_home.first()
    rows = []
    for (cid, age), g in ws.groupby(["child_id", "age_month"]):
        w = counts[(counts.child_id == cid) & counts.age_month.between(age - half_width, age + half_width)]
        agg = w.groupby("lemma")[["n_labelled", "n_acc50", "n_acc90", "n_rec_acc50"]].sum()
        gg = g[["lemma", "known"]].merge(agg, left_on="lemma", right_index=True, how="left").fillna(0)
        gg["child_id"], gg["age"] = cid, age
        gg["m"] = w.n_acc50.sum()
        gg["m_labelled"] = w.n_labelled.sum()
        gg["n_known"] = g.known.sum()
        gg["multi"] = home.get(cid, np.nan)
        rows.append(gg)
    return pd.concat(rows, ignore_index=True)


if __name__ == "__main__":
    counts, totals, items, ws, lex = load()

    # ---- Stage 1 ----
    t = totals.copy()
    t["band"] = pd.cut(t.age_month, [0, 12, 17, 21, 25, 29, 60], labels=["<=12", "13-17", "18-21", "22-25", "26-29", "30+"])
    g = t.groupby("band", observed=True)
    s1 = pd.DataFrame({"children": g.child_id.nunique(), "hours": g.hours_lb.sum().round(0),
                       "labelled verbs/hour": (g.n_verb_labelled.sum() / g.hours_lb.sum()).round(1),
                       "accepted verbs/hour": (g.n_verb_acc50.sum() / g.hours_lb.sum()).round(1),
                       "accepted at 90 /hour": (g.n_verb_acc90.sum() / g.hours_lb.sum()).round(1)})
    floor = s1.loc["<=12", "accepted verbs/hour"]
    s1["share above infant floor"] = (1 - floor / s1["accepted verbs/hour"]).clip(lower=0).round(2)
    print("Stage 1. Verb tokens attributed to the key child, per recorded hour")
    print(s1.to_string())
    y = t[t.age_month <= 12].groupby(["multi_child_home"]).apply(
        lambda x: pd.Series({"children": x.child_id.nunique(), "hours": x.hours_lb.sum(),
                             "accepted verbs/hour": x.n_verb_acc50.sum() / x.hours_lb.sum()}), include_groups=False)
    print("\n12 months and under, by home (1 = another child present):")
    print(y.round(1).to_string())
    c = counts.merge(totals[["child_id", "age_month", "hours_lb"]], on=["child_id", "age_month"])
    inf = c[c.age_month <= 12]
    typ = inf[inf.n_acc50 > 0].groupby(["child_id", "age_month"]).agg(types=("lemma", "nunique"),
                                                                       types2=("n_rec_acc50", lambda x: (x >= 2).sum()))
    hrs = totals[totals.age_month <= 12].set_index(["child_id", "age_month"]).hours_lb
    typ = typ.join(hrs)
    typ = typ[typ.hours_lb >= 3]
    print(f"\n12 months and under, child-months with 3+ hours (n = {len(typ)}): median hours {typ.hours_lb.median():.1f}; "
          f"accepted verb TYPES per month median {typ.types.median():.0f} (quartiles {typ.types.quantile(.25):.0f}-{typ.types.quantile(.75):.0f}); "
          f"types in 2+ recordings median {typ.types2.median():.0f} ({typ.types2.quantile(.25):.0f}-{typ.types2.quantile(.75):.0f})")

    # ---- Stage 2 ----
    p = paired(ws, counts, totals)
    p.to_csv(V2 + "paired_table.csv", index=False)
    adm = p.groupby(["child_id", "age"]).agg(m=("m", "first"), known=("known", "sum")).reset_index()
    print(f"\nStage 2. {len(adm)} WS administrations from {adm.child_id.nunique()} children; accepted verb tokens within 2 months: "
          f">=500: {(adm.m >= 500).sum()}, >=1000: {(adm.m >= 1000).sum()}, >=2000: {(adm.m >= 2000).sum()}")

    def rates(d, label):
        k = d.known
        out = {"sample": label, "admins": d.groupby(["child_id", "age"]).ngroups, "pairs ticked": int(k.sum()), "pairs unticked": int((~k).sum())}
        for name, col, thr in [("labelled", "n_labelled", 1), ("accepted", "n_acc50", 1), ("accepted 90", "n_acc90", 1), ("2+ recordings", "n_rec_acc50", 2)]:
            s = d[col] >= thr
            out[f"{name}: ticked"] = s[k].mean()
            out[f"{name}: unticked"] = s[~k].mean()
        return out

    big = p[(p.m >= 1000) & (p.age >= 18)]
    rows = [rates(big, "all, 1000+ tokens")]
    for lab, d in [("single-child homes", big[big.multi == 0]), ("homes with siblings", big[big.multi == 1]),
                   ("age 18-25", big[big.age <= 25]), ("age 26+", big[big.age >= 26])]:
        if len(d):
            rows.append(rates(d, lab))
    r = pd.DataFrame(rows).set_index("sample")
    print("\nShare of checklist verbs attributed to the child within two months of the CDI")
    print(r.round(2).T.to_string())

    big = big.copy()
    big["r"] = big.lemma.map(lex.n_input / lex.n_input.sum())
    big["fq"] = pd.qcut(big.r, 4, labels=["rarest quarter", "2nd", "3rd", "most frequent"])
    q = big.groupby(["fq", "known"], observed=True).agg(pairs=("lemma", "size"), accepted=("n_acc50", lambda x: (x >= 1).mean()),
                                                         two_rec=("n_rec_acc50", lambda x: (x >= 2).mean()),
                                                         mean_tokens=("n_acc50", "mean")).round(2)
    print("\nBy input frequency of the verb (administrations with 1000+ accepted verb tokens)")
    print(q.to_string())
