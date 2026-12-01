"""Follow-up checks on the RA's batch 1 codes. Aggregates only; run on ccn2.

  python 21_human_checks.py --listening listening --human listening/coded_batch1_EM.csv
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def grp(s):
    return np.select([s.isin(["CHI", "OVERLAP_CHI_ADULT"]), s.isin(["OTHER_CHILD", "OVERLAP_OTHER_CHILD"]),
                      s.isin(["ADULT_F", "ADULT_M"])], ["child", "other_child", "adult"], "other")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listening", type=Path, required=True)
    ap.add_argument("--human", type=Path, required=True)
    a = ap.parse_args()
    L = a.listening
    key = pd.read_csv(L / "key.csv", usecols=["clip_id", "stratum", "video_id", "vtc_kchi", "support"])
    key["child"] = key.video_id.str.split("_").str[0]
    key["stratum"] = key.stratum.str.replace(r"E_26_irreg_.*", "E_26_irreg", regex=True)
    h = pd.read_csv(a.human, keep_default_na=False).merge(key, on="clip_id")
    h["g"] = grp(h.speaker)
    h["match"] = h.word_match.isin(["MATCH", "PARTIAL"])
    h["child_word"] = (h.g == "child") & (h.speech_type == "WORD") & h.match
    h["any_child_word"] = h.child_word | ((h.g == "other_child") & h.match)

    print("== other-child clips by child, per stratum (children are not named) ==")
    for s, g in h.groupby("stratum"):
        c = g.groupby("child").agg(n=("g", "size"), och=("g", lambda x: (x == "other_child").sum()))
        top = c.och.sort_values(ascending=False)
        print(f"{s}: {len(c)} children, {int((c.och > 0).sum())} with any other-child clip; other-child clips "
              f"{int(c.och.sum())}/{int(c.n.sum())}; top child holds {int(top.iloc[0])}, top two {int(top.iloc[:2].sum())}")
    A = h[h.stratum == "A_lt14_pass"]
    c = A.groupby("child").agg(n=("g", "size"), och=("g", lambda x: (x == "other_child").mean()),
                               cw=("child_word", "sum"))
    has = c.och > 0
    print(f"stratum A: children with other-child clips: {has.sum()}, their clips {int(c.n[has].sum())}, "
          f"target-child words among them {int(c.cw[has].sum())}; children without: {(~has).sum()}, "
          f"clips {int(c.n[~has].sum())}, target-child words {int(c.cw[~has].sum())}")
    print(f"stratum A: target-child-word clips come from {int((c.cw > 0).sum())} children")

    for m in ["gemini-4-argon", "gemini-2.5-flash"]:
        d = pd.read_csv(L / f"gemini_{m}.csv", keep_default_na=False)
        d = d[(d.error == "") & (d.batch == 1)]
        x = h.merge(d, on="clip_id", suffixes=("_h", "_m"))
        x["gm"] = grp(x.speaker_m)
        print(f"\n== speaker, human (rows) x {m} (columns), {len(x)} clips ==")
        print(pd.crosstab(x.g, x.gm).to_string())
        y = (x.gm == "child") & (x.speech_type_m == "WORD") & x.word_match_m.isin(["MATCH", "PARTIAL"])
        yany = x.gm.isin(["child", "other_child"]) & x.word_match_m.isin(["MATCH", "PARTIAL"]) & \
            ((x.speech_type_m == "WORD") | (x.gm == "other_child"))
        for lab, yy, t in [("target-child word", y, x.child_word), ("any-child word", yany, x.any_child_word)]:
            yy, t = yy.to_numpy(bool), t.to_numpy(bool)
            tp, fp, fn, tn = (yy & t).sum(), (yy & ~t).sum(), (~yy & t).sum(), (~yy & ~t).sum()
            po = (yy == t).mean()
            pe = yy.mean() * t.mean() + (1 - yy.mean()) * (1 - t.mean())
            print(f"   {lab}: sens {tp / (tp + fn):.2f}, spec {tn / (tn + fp):.2f}, precision {tp / (tp + fp):.2f}, "
                  f"kappa {(po - pe) / (1 - pe):.2f}")
        no_sib = x[~x.child.isin(h.child[h.g == "other_child"])]
        yy = ((no_sib.gm == "child") & (no_sib.speech_type_m == "WORD")
              & no_sib.word_match_m.isin(["MATCH", "PARTIAL"])).to_numpy(bool)
        t = no_sib.child_word.to_numpy(bool)
        print(f"   children with no other-child clip ({no_sib.child.nunique()} children, {len(no_sib)} clips): "
              f"sens {(yy & t).sum() / max(t.sum(), 1):.2f}, spec {(~yy & ~t).sum() / max((~t).sum(), 1):.2f}, "
              f"precision {(yy & t).sum() / max(yy.sum(), 1):.2f}")
        r = x[x.irregular_form_m == "REGULARISED"]
        print(f"   clips {m} coded REGULARISED: {len(r)}; human speaker {r.g.tolist()}, "
              f"human form {r.irregular_form_h.tolist()}, human match {r.word_match_h.tolist()}")
        e = x[x.stratum == "E_26_irreg"]
        print("   irregular-verb stratum, human form (rows) x model form (columns):")
        print(pd.crosstab(e.irregular_form_h.replace("", "(blank)"), e.irregular_form_m.replace("", "(blank)")).to_string())

    print("\n== human child-word share by acoustic support (26+ months, strata C, D, E) ==")
    o = h[h.stratum.isin(["C_26_pass", "D_26_fail", "E_26_irreg"])].copy()
    o["sb"] = pd.cut(o.support, [0, 0.5, 0.9, 1.01], right=False)
    print(o.groupby("sb", observed=True).agg(n=("child_word", "size"), child=("g", lambda v: (v == "child").mean()),
                                             child_word=("child_word", "mean")).round(2).to_string())


if __name__ == "__main__":
    main()
