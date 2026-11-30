"""Aim 2 (pilot 2): summarise the keyword search from 14_kws_score.py. Aggregates only.

A hit is a segment whose best score for a keyword is at least -tau per phoneme (tau = 0.1 is
close to "the greedy decode contains the keyword before a pause"; larger tau admits less
certain matches). Counts are compared per 1,000 hits of the verb stem:

  overreg / stem     regularised irregulars ("goed")
  decoy / stem       stem + a different consonant, averaged over a lemma's decoys
  past / stem        correct irregular forms
  reg_past / reg_stem and reg_decoy / reg_stem   regular verbs: the positive control

Only lemmas with a stem, a target that is not a real-word homophone, and a decoy are used.
Intervals are child-level bootstrap 95%.

Usage: python 15_kws_summary.py --work /data2/mcfrank/tp_babyview
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
EDGES = [0, 12, 18, 22, 26, 30, 99]


def boot(c, num, den, sub=None, B=2000, k=1000.0):
    """k * (sum(num) - sum(sub)) / sum(den) over children, with a bootstrap 95% interval."""
    n = c[num].values.astype(float) - (c[sub].values if sub else 0.0)
    d = c[den].values.astype(float)
    if d.sum() == 0:
        return "–"
    i = np.random.default_rng(0).integers(0, len(c), (B, len(c)))
    with np.errstate(divide="ignore", invalid="ignore"):
        bs = k * n[i].sum(1) / d[i].sum(1)
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    return f"{k * n.sum() / d.sum():.1f} [{lo:.1f}, {hi:.1f}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--tag", default="kws")
    a = ap.parse_args()
    W, P2 = a.work, a.work / "p2"
    kw = pd.read_csv(P2 / f"{a.tag}_keywords.csv")
    hits = pd.read_csv(P2 / f"{a.tag}_hits.csv")
    au = pd.read_csv(P2 / f"{a.tag}_audio.csv")
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    age = dict(zip(lst.video_id, lst.age_month))
    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))

    # lemma sets with a full family, and weights that average a lemma's decoys
    ok = {}
    for grp, pre, tgt in [("irregular", "", "overreg"), ("regular", "reg_", "reg_past")]:
        g = kw[kw.group == grp]
        have = lambda t, extra=True: set(g.lemma[(g.type == t) & extra])
        ok[grp] = have(pre + "stem") & have(tgt, ~g.real_word) & have(pre + "decoy")
    kw = kw[kw.apply(lambda r: r.lemma in ok[r.group], axis=1)].copy()
    kw = kw[~(kw.type.isin(["overreg", "overreg_past"]) & kw.real_word)]
    kw["w"] = 1.0
    dec = kw.type.str.endswith("decoy")
    kw.loc[dec, "w"] = 1.0 / kw[dec].groupby(["lemma", "type"]).kw.transform("size")
    print("lemmas used: irregular", len(ok["irregular"]), " regular", len(ok["regular"]))
    print(kw.groupby("type").agg(keywords=("kw", "size"), mean_L=("L", "mean")).round(2).to_string())

    for d in (hits, au):
        d["child_id"] = d.video_id.str.split("_").str[0].map(cid)
        d["band"] = pd.cut(d.video_id.map(age), EDGES, right=False).astype(str)
        d["who"] = d.label.replace({"FEM": "ADULT", "MAL": "ADULT"})
    hits = hits.merge(kw[["kw", "lemma", "type", "L", "w"]], on="kw")
    hrs = (au.groupby(["who", "band", "child_id"]).frames.sum() / 50 / 3600).rename("hours")
    types = ["stem", "overreg", "decoy", "past", "overreg_past", "reg_stem", "reg_past", "reg_decoy"]
    order = [str(x) for x in pd.cut(pd.Series(EDGES[:-1]), EDGES, right=False)]

    def table(h):
        c = (h.groupby(["who", "band", "child_id", "type"]).w.sum().unstack("type")
             .reindex(columns=types).fillna(0))
        return hrs.to_frame().join(c).fillna(0).reset_index()

    for tau in [0.1, 1.0, 2.0]:
        c = table(hits[hits.score >= -tau * hits.L])
        print(f"\n===== tau = {tau} per phoneme =====")
        for who in ["KCHI", "OCH", "ADULT"]:
            rows = []
            for b in order:
                g = c[(c.who == who) & (c.band == b)]
                if not len(g):
                    continue
                rows.append(dict(band=b, kids=len(g), hours=round(g.hours.sum(), 1),
                                 stem=int(g.stem.sum()), overreg=int(g.overreg.sum()),
                                 decoy=round(g.decoy.sum(), 1),
                                 overreg_per_k=boot(g, "overreg", "stem"),
                                 decoy_per_k=boot(g, "decoy", "stem"),
                                 excess_per_k=boot(g, "overreg", "stem", "decoy"),
                                 past_per_k=boot(g, "past", "stem"),
                                 reg_stem=int(g.reg_stem.sum()),
                                 reg_past_per_k=boot(g, "reg_past", "reg_stem"),
                                 reg_decoy_per_k=boot(g, "reg_decoy", "reg_stem"),
                                 reg_excess_per_k=boot(g, "reg_past", "reg_stem", "reg_decoy")))
            print(f"\n-- {who} segments --")
            print(pd.DataFrame(rows).to_string(index=False))

    # parent report (CDI Words & Sentences): any overregularised verb form ever ticked
    ci = pd.read_csv(W / "export" / "cdi_items.csv", dtype={"value": str})
    wv = ci[ci.item_kind == "word_endings_verbs"]
    rep = wv.assign(p=wv.value == "produces").groupby("child_id").agg(n=("p", "sum"), last_age=("age_month", "max"))
    print(f"\n===== parent report: {len(rep)} children have the overregularisation checklist; "
          f"{(rep.n > 0).sum()} have at least one form ticked =====")
    for tau in [0.1, 1.0, 2.0]:
        c = table(hits[hits.score >= -tau * hits.L])
        c = c[(c.who == "KCHI") & c.band.isin(order[3:]) & c.child_id.isin(rep.index)]
        c = c.groupby("child_id")[["hours"] + types].sum().reset_index()
        c["reports"] = c.child_id.map(rep.n > 0)
        rows = []
        for r, g in c.groupby("reports"):
            rows.append(dict(tau=tau, parent_reports=r, kids=len(g), hours=round(g.hours.sum(), 1),
                             stem=int(g.stem.sum()), overreg=int(g.overreg.sum()), decoy=round(g.decoy.sum(), 1),
                             excess_per_k=boot(g, "overreg", "stem", "decoy"),
                             reg_excess_per_k=boot(g, "reg_past", "reg_stem", "reg_decoy")))
        print(pd.DataFrame(rows).to_string(index=False))

    # which forms carry the hits (pooled over children, key-child segments, 22+ months)
    h = hits[(hits.who == "KCHI") & hits.band.isin(order[3:]) & (hits.score >= -1.0 * hits.L)]
    f = h.groupby(["lemma", "type"]).w.sum().unstack("type").reindex(columns=types).fillna(0)
    f = f[f.stem > 0].sort_values("overreg", ascending=False)
    print("\n===== pooled over children, KCHI segments at 22+ months, tau = 1: top lemmas by regularised hits =====")
    print(f[["stem", "overreg", "decoy", "past"]].head(15).round(1).to_string())


if __name__ == "__main__":
    main()
