"""Aim 1: refit the under-12-month false-token model without homes where another child is heard.

The human listening codes (batch 1) showed that many child-labelled tokens under 14 months
are another child. Homes are split by the VTC rerun: the other-child (OCH) share of all
child speech (OCH + KCHI seconds) over all of a child's recordings. The share is bimodal, so
the split does not depend on the exact threshold.

  A. The split, and how it lines up with the human coder's other-child clips.
  B. Child-labelled verb tokens under 12 months, by home type.
  C. The two-exposure model of 17_aim1_rates.py, K = lambda * A + mu * (child-speech seconds),
     fitted under 12 months in single-child homes only, in multi-child homes only, and with a
     third exposure (OCH seconds) in all homes. Observed / expected by age band and home type.
  D. CDI verbs: observed / expected by parent report, by home type, under the single-child fit.

Intervals are child-level bootstrap 95% (models are not refitted in the bootstrap).
Prints aggregates only.

Usage: python 22_aim1_siblings.py --work /data2/mcfrank/tp_babyview [--human listening/coded_batch1_X.csv]
"""

import argparse
import importlib
from pathlib import Path

import numpy as np
import pandas as pd

r17 = importlib.import_module("17_aim1_rates")
fit, boot, by_child, EDGES, CDI_EDGES = r17.fit, r17.boot, r17.by_child, r17.EDGES, r17.CDI_EDGES


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--human", type=Path)
    ap.add_argument("--och-share", type=float, default=0.10)
    a = ap.parse_args()
    W, P2 = a.work, a.work / "p2"
    v = pd.read_csv(P2 / "aim1_video.csv")
    vv = pd.read_csv(P2 / "aim1_video_verb.csv")
    v["band"] = pd.cut(v.age, EDGES, right=False).astype(str)
    order = [str(x) for x in pd.cut(pd.Series(EDGES[:-1]), EDGES, right=False)]
    v["kchi_h"], v["A_k"] = v.kchi_sec / 3600, v.A_verb / 1000

    c = v.groupby("child_id")[["kchi_sec", "och_sec"]].sum()
    c["share"] = c.och_sec / (c.och_sec + c.kchi_sec)
    multi = set(c.index[c.share >= a.och_share])
    v["home"] = np.where(v.child_id.isin(multi), "multi-child", "single-child")
    lo, hi = c.share[c.share < a.och_share], c.share[c.share >= a.och_share]
    print(f"A. Other-child share of child speech (VTC rerun, all recordings): {len(lo)} children below "
          f"{a.och_share} (max {lo.max():.3f}), {len(hi)} at or above (min {hi.min():.3f}, median {hi.median():.2f})")
    if a.human:
        key = pd.read_csv(W / "listening" / "key.csv", usecols=["clip_id", "stratum", "video_id"])
        h = pd.read_csv(a.human, keep_default_na=False).merge(key, on="clip_id")
        h["child_id"] = h.video_id.map(dict(zip(v.video_id, v.child_id)))
        h["och"] = h.speaker.isin(["OTHER_CHILD", "OVERLAP_OTHER_CHILD"])
        h["home"] = np.where(h.child_id.isin(multi), "multi-child", "single-child")
        h["young"] = np.where(h.stratum.str.contains("lt14"), "<14 mo", "26+ mo")
        h = h[~h.stratum.str.startswith("F_")]
        t = h.groupby(["young", "home"]).agg(kids=("child_id", "nunique"), clips=("och", "size"),
                                             other_child_clips=("och", "sum"),
                                             share=("och", "mean")).round(2)
        print("   human coder, child-labelled clips (strata A to E):")
        print(t.to_string())

    print("\nB. Child-labelled verb tokens under 12 months, by home type")
    rows = []
    for hm in ["single-child", "multi-child"]:
        g = by_child(v[(v.age < 12) & (v.home == hm)], ["K_verb", "A_k", "kchi_h", "kchi_sec", "och_sec", "adult_sec"])
        rows.append(dict(home=hm, kids=len(g), K_verb=int(g.K_verb.sum()),
                         per_1000_adult_verb_tokens=boot(g, "K_verb", "A_k", fmt="{:.1f}"),
                         per_hour_child_speech=boot(g, "K_verb", "kchi_h", fmt="{:.0f}"),
                         kchi_hours=round(g.kchi_sec.sum() / 3600, 1), och_hours=round(g.och_sec.sum() / 3600, 1),
                         adult_hours=round(g.adult_sec.sum() / 3600, 1)))
    print(pd.DataFrame(rows).to_string(index=False))

    print("\nC. Models fitted to recordings under 12 months, applied to every band")
    y = v[v.age < 12]
    fits = {}
    for name, d, cols in [("all homes (as before)", y, ["A_verb", "kchi_sec"]),
                          ("single-child homes", y[y.home == "single-child"], ["A_verb", "kchi_sec"]),
                          ("multi-child homes", y[y.home == "multi-child"], ["A_verb", "kchi_sec"]),
                          ("all homes, with other-child speech", y, ["A_verb", "kchi_sec", "och_sec"])]:
        b = fit(d.K_verb.values.astype(float), d[cols].values.astype(float))
        fits[name] = (b, cols)
        E = d[cols].values @ b
        parts = ", ".join(f"{col} {x * (3600 if col.endswith('_sec') else 1):.4g}"
                          f"{' per hour' if col.endswith('_sec') else ' per token'}" for col, x in zip(cols, b))
        print(f"   {name} ({d.child_id.nunique()} children, {len(d)} recordings): {parts}; "
              f"share of expected from child speech {b[1] * d.kchi_sec.sum() / E.sum():.2f}")
        v["E_" + name] = v[cols].values @ b
    for hm in ["single-child", "multi-child"]:
        print(f"\n   observed / expected, {hm} homes")
        rows = []
        for bnd in order:
            g = v[(v.band == bnd) & (v.home == hm)]
            cc = by_child(g, ["K_verb"] + ["E_" + n for n in fits])
            r = dict(band=bnd, kids=len(cc), K_verb=int(cc.K_verb.sum()) if len(cc) else 0)
            for n in fits:
                r[n] = boot(cc, "K_verb", "E_" + n, fmt="{:.2f}")
            rows.append(r)
        print(pd.DataFrame(rows).to_string(index=False))

    print("\nD. CDI verbs: observed / expected false tokens by parent report (single-child fit on CDI verbs)")
    ys = y[y.home == "single-child"]
    lam, mu = fit(ys.K_cdi.values.astype(float), ys[["A_cdi", "kchi_sec"]].values.astype(float))
    lam_all, mu_all = fit(y.K_cdi.values.astype(float), y[["A_cdi", "kchi_sec"]].values.astype(float))
    print(f"   single-child fit: {lam:.4f} per adult token + {mu * 3600:.1f} per hour of child speech "
          f"(all homes: {lam_all:.4f} + {mu_all * 3600:.1f})")
    ci = pd.read_csv(W / "export" / "cdi_items.csv", dtype={"value": str})
    ci = ci[(ci.item_kind == "word") & (ci.category == "action_words")].copy()
    ci["lemma"] = ci.item_definition.str.replace(" (action)", "", regex=False).str.strip()
    ci["pos"] = ci.value == "produces"
    ci = ci.groupby(["child_id", "age_month", "lemma"]).pos.any().reset_index()
    rows = []
    for (ch, am), items in ci.groupby(["child_id", "age_month"]):
        w = v[(v.child_id == ch) & (v.age >= am - 2) & (v.age < am + 3)]
        if w.A_all.sum() < 10000:
            continue
        x = vv[(vv.child_id == ch) & (vv.age >= am - 2) & (vv.age < am + 3)].groupby("lemma")[["K", "A"]].sum()
        m = items.merge(x, left_on="lemma", right_index=True, how="left").fillna({"K": 0, "A": 0})
        den = max(w.A_cdi.sum(), 1)
        rows.append(m.assign(E_single=(lam * w.A_cdi.sum() + mu * w.kchi_sec.sum()) / den * m.A,
                             E_all=(lam_all * w.A_cdi.sum() + mu_all * w.kchi_sec.sum()) / den * m.A,
                             home="multi-child" if ch in multi else "single-child"))
    va = pd.concat(rows)
    va["cband"] = pd.cut(va.age_month, CDI_EDGES, right=False).astype(str)
    rows = []
    for (hm, cb, pos), g in va.groupby(["home", "cband", "pos"]):
        cc = by_child(g, ["K", "E_single", "E_all"])
        rows.append(dict(home=hm, cdi_age=cb, ticked=pos, kids=len(cc), verb_rows=len(g), K=int(g.K.sum()),
                         obs_exp_single_fit=boot(cc, "K", "E_single", fmt="{:.2f}"),
                         obs_exp_all_homes_fit=boot(cc, "K", "E_all", fmt="{:.2f}")))
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
