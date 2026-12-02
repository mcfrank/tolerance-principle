"""How much do the F scores and the under-18-month yield vary across children? Aggregates only.

Run on ccn2 after 27 to 30. Uses the paper's hand-coded snippets. Children are never named: rows
are ordered by how much they contribute. Parts:
  A  under 18 months: real child words per child (coders), 2026.1 and Argon correct words, and
     CDI words produced at that age for our 23 children
  B  over 18 months: end-to-end P, R and F1 for each system, measured on the same words, with
     leave-one-child-out ranges and an "accept everything" baseline for the filters

Usage: python 32_child_variation.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gold_io import classify, load_gold, rows_of, video_words, words  # noqa: E402

LAB = {"TARGET_CHILD": "KCHI", "OTHER_CHILD": "CHI", "ADULT_F": "FEM", "ADULT_M": "MAL"}


def prf(c, n, r, tot):
    p, q = c / n if n else np.nan, r / tot if tot else np.nan
    return p, q, 2 * p * q / (p + q) if p + q else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--tol", type=float, default=1.5)
    a = ap.parse_args()
    G = a.work / "gold"
    rng = np.random.default_rng(1)
    d, _, _ = load_gold(G)
    vid, tv = video_words(d)
    dm = d[d.file.isin(vid)]
    snips = pd.read_csv(G / "argon_snippets.csv").set_index("file")

    def hyp26(f, x):
        t = tv[vid[f]]
        t = t[(t.mid >= x.w0.iloc[0]) & (t.mid < x.w1.iloc[0])]
        return [(w, r.mid, r.mid, r.lab) for r in t.itertuples() for w in words(r.token)]

    def hypA(prompt):
        t = pd.read_csv(G / f"argon_transcribe_{prompt}.csv", keep_default_na=False).set_index("key")

        def h(f, x):
            s = snips.loc[f]
            if s.snip not in t.index or t.error[s.snip] != "":
                return []
            return [(w, s.w0 + u["start_s"], s.w0 + u["end_s"], LAB.get(u["speaker"], "NA"))
                    for u in json.loads(t.answer[s.snip]) if u["kind"] == "WORDS" for w in words(u["text"])]
        return h

    def score(hf):
        out = []
        for f, x in dm.groupby("file"):
            if f not in snips.index:
                continue
            hyp = hf(f, x)
            cls, hit = classify(hyp, rows_of(x), a.tol)
            k = [c for c, h in zip(cls, hyp) if h[3] == "KCHI" and c != "outside"]
            out.append(dict(file=f, child=x.child.iloc[0], age=x.age.iloc[0], grp=x.grp.iloc[0], n=len(k),
                            c=sum(c == "correct" for c in k), tot=int(x.hum[x.human == "KCHI"].map(len).sum()), hit=hit.get("KCHI", 0)))
        return pd.DataFrame(out)

    S = {"2026.1": score(hyp26), "Argon transcriber, plain": score(hypA("plain")), "Argon transcriber, informed": score(hypA("informed"))}

    print("== A. under 18 months: real child words are concentrated? ==")
    for lo, hi in [(0, 12), (12, 18.0001)]:
        u = {k: v[(v.age >= lo) & (v.age < hi)] for k, v in S.items()}
        g = u["2026.1"].groupby("child").agg(snips=("file", "size"), words=("tot", "sum"), n=("n", "sum"), c=("c", "sum"))
        ac = u["Argon transcriber, plain"].groupby("child").c.sum()
        g["argon_c"] = ac
        g = g.sort_values("words", ascending=False)
        tot = g.words.sum()
        print(f"\n{lo}-{int(hi)} months: {len(g)} children, coder key-child words {tot}; top child {g.words.iloc[0] / max(tot, 1):.2f}, "
              f"top 3 {g.words.head(3).sum() / max(tot, 1):.2f}; children with none {(g.words == 0).sum()}")
        print("   per child (ordered; words the coders heard | 2026.1 child-labelled words, of which right | Argon right):",
              "; ".join(f"{r.words}|{r.n},{r.c}|{int(r.argon_c)}" for r in g.itertuples()))

    it = pd.read_csv(a.work / "cdi_items_raw.csv", dtype=str, low_memory=False)
    print("\nCDI value coding:", it.value.value_counts().to_dict())
    it["age_month"] = it.age_month.astype(float)
    prod = it[it.value.astype(str).str.contains("produces", case=False) & (it.item_kind.astype(str).str.contains("word"))]
    adm = prod.groupby(["subject_num", "age_month"]).size().rename("n").reset_index()
    all_adm = it.drop_duplicates(["subject_num", "age_month"])[["subject_num", "age_month"]].merge(adm, how="left").fillna({"n": 0})
    for lo, hi in [(8, 12), (12, 15), (15, 18), (18, 22), (22, 26)]:
        q = all_adm[(all_adm.age_month >= lo) & (all_adm.age_month < hi)]
        if len(q):
            print(f"   CDI words produced at {lo}-{hi} months: {q.subject_num.nunique()} children, {len(q)} forms, "
                  f"quartiles {q.n.quantile([.25, .5, .75]).round(0).astype(int).tolist()}, max {int(q.n.max())}")

    print("\n== B. over 18 months: end to end, same snippets ==")
    for name, v in S.items():
        o = v[v.grp == "over 18 months"]
        c, n, hit, tot = o.c.sum(), o.n.sum(), o.hit.sum(), o.tot.sum()
        # recall counts each coder word once; precision uses the scorable child-labelled words
        p, r, f1 = prf(c, n, hit, tot)
        kids = list(o.child.unique())
        loo = []
        for k in kids:
            q = o[o.child != k]
            loo.append(prf(q.c.sum(), q.n.sum(), q.hit.sum(), q.tot.sum())[2])
        bs = []
        by = {k: g for k, g in o.groupby("child")}
        for _ in range(2000):
            q = pd.concat([by[k] for k in rng.choice(kids, len(kids))])
            bs.append(prf(q.c.sum(), q.n.sum(), q.hit.sum(), q.tot.sum())[2])
        big = o.groupby("child").tot.sum().max() / max(tot, 1)
        print(f"{name}: P {p:.2f} R {r:.2f} F1 {f1:.2f} | bootstrap over children F1 {np.nanpercentile(bs, [2.5, 97.5]).round(2).tolist()}, "
              f"leave-one-child-out F1 {min(loo):.2f}-{max(loo):.2f} | {len(kids)} children, largest child has {big:.2f} of the coder words, "
              f"{int(tot)} coder words")

    print("\n-- filters on 2026.1's child-labelled words, over 18 months --")
    items = pd.read_csv(G / "argon_items.csv", keep_default_na=False).merge(pd.read_csv(G / "argon_snippets.csv")[["snip", "child", "grp"]], on="snip")
    base = S["2026.1"][S["2026.1"].grp == "over 18 months"]
    tot = base.tot.sum()
    key = items[(items.kind == "key") & (items.grp == "over 18 months") & (items.cls != "outside")].assign(y=lambda q: q.cls == "correct")
    hits = key.y.sum()
    print(f"scorable child-labelled words {len(key)}, true {hits}; coder key-child words {tot}; these are the same coder words end-to-end recall uses")
    b = prf(hits, len(key), hits, tot)
    print(f"no filter (accept everything): P {b[0]:.2f} R {b[1]:.2f} end-to-end F1 {b[2]:.2f}; as a judge of tokens, F1 of accepting all = {2 * hits / (len(key) + hits):.2f}")
    for mode in ["verify30", "verify3"]:
        for prompt in ["plain", "informed"]:
            v = pd.read_csv(G / f"argon_{mode}_{prompt}.csv", keep_default_na=False)
            rec = [dict(item=i, conf=x["target_child_said"]) for z in v.answer[v.error == ""] for i, x in json.loads(z).items()]
            q = key.merge(pd.DataFrame(rec), on="item")
            for th in [50, 80]:
                kept = q[q.conf >= th]
                tp = kept.y.sum()
                pj, rj, fj = prf(tp, len(kept), tp, hits)
                pe, re, fe = prf(tp, len(kept), tp, tot)
                kids = list(q.child.unique())
                bs = []
                for _ in range(1000):
                    z = pd.concat([q[q.child == k] for k in rng.choice(kids, len(kids))])
                    kp = z[z.conf >= th]
                    tpb = kp.y.sum()
                    bs.append(prf(tpb, len(kp), tpb, z.y.sum())[2])
                print(f"{mode} {prompt} conf>={th}: judge P {pj:.2f} R {rj:.2f} F1 {fj:.2f} [{np.nanpercentile(bs, 2.5):.2f}, {np.nanpercentile(bs, 97.5):.2f}] "
                      f"| end to end P {pe:.2f} R {re:.2f} F1 {fe:.2f}")
    # concentration of the scorable items across children
    g = key.groupby("child").agg(n=("y", "size"), true=("y", "sum")).sort_values("n", ascending=False)
    print("child shares of the scorable items (n, true), ordered:", "; ".join(f"{r.n},{r.true}" for r in g.itertuples()))


if __name__ == "__main__":
    main()
