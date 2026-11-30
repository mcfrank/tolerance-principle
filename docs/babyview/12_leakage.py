"""Aim 1 scoping (pilot 2): are false child-labelled verb tokens stable with age, per adult token?

Run on ccn2 after 11_babar_full.py. Prints aggregates only (age bands, child-level bootstrap
intervals); writes two private tables to <work>/p2. See PILOT2.md for the pre-stated checks.

Quantities, per child and age window, over the CDI checklist verbs:
  K   tokens the existing transcript labels KCHI
  Kf  K after the acoustic filter: the VTC 2.0 rerun has KCHI and no adult at the token
      midpoint, and BabAR returned phonemes for the stretch
  A   tokens labelled FEM or MAL

Estimators of false child-labelled tokens per adult token:
  1. Young-infant null: K / A under 12 months (no true production).
  2. CDI-negative verbs: K / A for verbs the parent does not mark "produces", in recordings
     from 2 months before to 3 months after the CDI age (CDI age is in whole months).
  3. Acoustic (leakage only, not invented words): KCHI tokens that sound adult, per adult
     token. Two versions: the rerun puts an adult and no KCHI at the midpoint; and a mixture
     estimate from how often BabAR returns nothing, within segment-duration bins.

Go / no-go: CDI-positive verbs must beat CDI-negative verbs on K at matched A (pairs within
the same administration and the same log2 bin of A).

Usage: python 12_leakage.py --work /data2/mcfrank/tp_babyview
"""

import argparse
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

BV = "/ccn2b/dataset/babyview/2026.1"
LABS = ["KCHI", "OCH", "FEM", "MAL"]
DUR_EDGES = np.array([0.3, 0.6, 1.0, 2.0, 5.0])
AGE_EDGES = [0, 10, 12, 14, 18, 22, 26, 30, 99]
CDI_EDGES = [0, 14, 18, 22, 26, 99]
P2 = None
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)


def per_video(job):
    """Flags for one recording's tokens, and BabAR empty counts for its segments."""
    vid, start, end, is_k = job
    mid = (start + end) / 2
    flags = np.zeros((len(mid), 4), bool)
    p = P2 / "vtc_rttm" / f"{vid}.rttm"
    if p.exists():
        segs = [s for s in (line.split() for line in open(p)) if len(s) >= 8]
        for j, lab in enumerate(LABS):
            on = np.array([float(s[3]) for s in segs if s[7] == lab])
            if len(on):
                off = on + np.array([float(s[4]) for s in segs if s[7] == lab])
                flags[:, j] = ((mid[:, None] >= on) & (mid[:, None] <= off)).any(1)
    s = pd.read_csv(P2 / "seg" / f"{vid}.csv", keep_default_na=False)
    s["emp"] = s.phonemes.astype(str).str.strip() == ""
    s["dbin"] = np.searchsorted(DUR_EDGES, (s.offset - s.onset).values, side="right")
    counts = (s[s.frame0 >= 0].groupby(["label", "dbin"])["emp"].agg(["size", "sum"])
              .reset_index().assign(video_id=vid))
    tok_empty = np.full(len(mid), np.nan)
    tok_dbin = np.full(len(mid), -1)
    o = s[s.label == "ORIG"].sort_values("onset")
    if len(o) and is_k.any():
        ki = np.flatnonzero(is_k)
        idx = np.searchsorted(o.onset.values, start[ki] + 2e-3, side="right") - 1
        ic = np.clip(idx, 0, None)
        good = (idx >= 0) & (end[ki] <= o.offset.values[ic] + 2e-3) & (o.frame0.values[ic] >= 0)
        tok_empty[ki[good]] = o["emp"].values[ic[good]]
        tok_dbin[ki[good]] = o.dbin.values[ic[good]]
    return flags, tok_empty, tok_dbin, counts


def boot_ratio(d, num, den, by, B=1000, seed=0):
    """sum(num) / sum(den) per group, with a child-level bootstrap 95% interval."""
    rng = np.random.default_rng(seed)
    rows = []
    for key, g in d.groupby(by, observed=True):
        c = g.groupby("child_id")[[num, den]].sum()
        n, dd = c[num].values.astype(float), c[den].values.astype(float)
        i = rng.integers(0, len(c), (B, len(c)))
        with np.errstate(divide="ignore", invalid="ignore"):
            bs = n[i].sum(1) / dd[i].sum(1)
            est = n.sum() / dd.sum()
        lo, hi = np.nanpercentile(bs, [2.5, 97.5]) if np.isfinite(bs).any() else (np.nan, np.nan)
        key = key if isinstance(key, tuple) else (key,)
        rows.append(key + (len(c), int(dd.sum()), f"{est:.4f} [{lo:.4f}, {hi:.4f}]"))
    by = [by] if isinstance(by, str) else list(by)
    return pd.DataFrame(rows, columns=by + ["kids", "den", f"{num}/{den}"])


def show(title, parts):
    print("\n" + title)
    out = parts[0]
    for p in parts[1:]:
        out = out.merge(p.drop(columns=["kids", "den"]), on=[c for c in p.columns if c in out.columns
                                                              and c not in ("kids", "den")
                                                              and "/" not in c])
    print(out.to_string(index=False))


def main():
    global P2
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--procs", type=int, default=16)
    a = ap.parse_args()
    W = a.work
    P2 = W / "p2"

    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    age = dict(zip(lst.video_id, lst.age_month))
    lex = pd.read_csv(W / "verb_lexicon.csv")
    verbs, cdi_verbs = set(lex.lemma), set(lex.lemma[lex.cdi_checklist == 1])

    t = pd.read_csv(f"{BV}/outputs/merged_transcripts_parsed.csv",
                    usecols=["video_id", "token_start_time", "token_end_time", "speaker",
                             "spacy_token_lemma", "spacy_pos", "spacy_is_punct"], dtype=str)
    t = t[t.video_id.isin(age) & (t.spacy_is_punct.str.lower() != "true")].copy()
    for c in ["token_start_time", "token_end_time"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t = t.dropna(subset=["token_start_time", "token_end_time"]).sort_values(["video_id", "token_start_time"])
    t = t.reset_index(drop=True)
    t["child_id"] = t.video_id.str.split("_").str[0].map(cid)
    t["age"] = t.video_id.map(age)
    t["lemma"] = t.spacy_token_lemma.str.lower()
    t["k"] = t.speaker == "KCHI"
    t["adult"] = t.speaker.isin(["FEM", "MAL"])
    t["verb"] = t.spacy_pos.isin(["VERB", "AUX"]) & t.lemma.isin(verbs)
    t["cdi"] = t.verb & t.lemma.isin(cdi_verbs)
    print(f"tokens: {len(t)}  recordings: {t.video_id.nunique()}  children: {t.child_id.nunique()}")

    grp = t.groupby("video_id", sort=False).indices
    jobs = ((v, t.token_start_time.values[i], t.token_end_time.values[i], t.k.values[i])
            for v, i in grp.items())
    flags = np.zeros((len(t), 4), bool)
    tok_empty = np.full(len(t), np.nan)
    tok_dbin = np.full(len(t), -1)
    counts = []
    with Pool(a.procs) as pool:
        for (v, i), (f, e, d, c) in zip(grp.items(), pool.imap(per_video, jobs, chunksize=20)):
            flags[i], tok_empty[i], tok_dbin[i] = f, e, d
            counts.append(c)
    for j, lab in enumerate(LABS):
        t["v_" + lab] = flags[:, j]
    t["emp"], t["dbin"] = tok_empty, tok_dbin
    v_adult = t.v_FEM | t.v_MAL
    t["kf"] = t.k & t.v_KCHI & ~v_adult & (t.emp == 0)
    t["k_adultflag"] = t.k & v_adult & ~t.v_KCHI
    t["k_scored"] = t.k & t.emp.notna()
    t["k_empty"] = t.k & (t.emp == 1)
    t["band"] = pd.cut(t.age, AGE_EDGES, right=False)

    # ---- per child x band sums --------------------------------------------------------
    for pre, m in [("all", np.ones(len(t), bool)), ("verb", t.verb.values), ("cdi", t.cdi.values)]:
        t["A_" + pre], t["K_" + pre], t["Kf_" + pre] = t.adult & m, t.k & m, t.kf & m
    num = [c for c in t.columns if c[:2] in ("A_", "K_") or c[:3] == "Kf_"] + ["k_adultflag", "k_scored", "k_empty"]
    tb = t.groupby(["child_id", "band"], observed=True)[num].sum().reset_index()
    tb = tb.merge(t.groupby(["child_id", "band"], observed=True).video_id.nunique().rename("n_rec")
                  .reset_index(), on=["child_id", "band"])
    tb.to_csv(P2 / "aim1_band_sums.csv", index=False)

    print("\n== Estimator 1 and overall K/A by age band (child-labelled tokens per adult token) ==")
    print("   Under 12 months this is false tokens only; later it also holds true production.")
    print(tb.groupby("band", observed=True).agg(recs=("n_rec", "sum"), kids=("child_id", "nunique"),
                                                A_all=("A_all", "sum"), K_all=("K_all", "sum"),
                                                Kf_all=("Kf_all", "sum")).to_string())
    for pre in ["all", "verb", "cdi"]:
        show(f"   {pre}: raw and filtered",
             [boot_ratio(tb, f"K_{pre}", f"A_{pre}", "band"), boot_ratio(tb, f"Kf_{pre}", f"A_{pre}", "band")])
    young = tb[np.array([b.right <= 12 for b in tb.band])]
    lam_r = young.K_cdi.sum() / young.A_cdi.sum()
    lam_f = young.Kf_cdi.sum() / young.A_cdi.sum()
    print(f"\n   under-12-month rate on CDI verbs: raw {lam_r:.4f}, filtered {lam_f:.4f} "
          f"({young.child_id.nunique()} children)")

    # ---- estimator 3: acoustic ---------------------------------------------------------
    print("\n== Estimator 3: acoustic leakage per adult token, by age band ==")
    cn = pd.concat(counts)
    cn["band"] = pd.cut(cn.video_id.map(age), AGE_EDGES, right=False)
    cn["cls"] = cn.label.map({"KCHI": "K", "FEM": "A", "MAL": "A"})
    e = (cn.dropna(subset=["cls"]).groupby(["band", "dbin", "cls"], observed=True)[["size", "sum"]].sum()
         .assign(rate=lambda x: x["sum"] / x["size"]).rate.unstack("cls"))
    ko = (t[t.k_scored].groupby(["band", "dbin"], observed=True)
          .agg(n=("k", "size"), e_O=("k_empty", "mean")).join(e))
    ko["pi"] = ((ko.e_O - ko.K) / (ko.A - ko.K)).clip(0, 1)
    ko["leak"] = ko.pi * ko.n
    m3 = ko.groupby("band", observed=True).agg(scored=("n", "sum"), leak=("leak", "sum"))
    tot = tb.groupby("band", observed=True)[["A_all", "K_all", "k_scored", "k_adultflag"]].sum()
    seg_rates = (cn.dropna(subset=["cls"]).groupby(["band", "cls"], observed=True)[["size", "sum"]].sum()
                 .assign(rate=lambda x: x["sum"] / x["size"]).rate.unstack("cls"))
    m3 = m3.join(tot).join(seg_rates.rename(columns={"K": "empty_vtcKCHI", "A": "empty_vtcAdult"}))
    m3["empty_ORIG_tok"] = t[t.k_scored].groupby("band", observed=True).k_empty.mean()
    m3["pi_adult"] = m3.leak / m3.scored
    m3["mix_per_A"] = m3.pi_adult * m3.K_all / m3.A_all
    m3["flag_share_of_K"] = m3.k_adultflag / m3.K_all
    m3["flag_per_A"] = m3.k_adultflag / m3.A_all
    print(m3[["K_all", "A_all", "empty_vtcKCHI", "empty_vtcAdult", "empty_ORIG_tok", "pi_adult",
              "mix_per_A", "flag_share_of_K", "flag_per_A"]].round(4).to_string())
    show("   with child-level intervals: rerun-adult flag per adult token",
         [boot_ratio(tb, "k_adultflag", "A_all", "band")])

    # ---- estimator 2: CDI-negative verbs -----------------------------------------------
    sub = t[t.cdi & (t.k | t.adult)]
    vv = (sub.groupby(["child_id", "video_id", "lemma"]).agg(K=("k", "sum"), Kf=("kf", "sum"),
                                                              A=("adult", "sum")).reset_index())
    vv["age"] = vv.video_id.map(age)
    vt = t.groupby(["child_id", "video_id"]).adult.sum().rename("A_tot").reset_index()
    vt["age"] = vt.video_id.map(age)
    ci = pd.read_csv(W / "export" / "cdi_items.csv", dtype={"value": str})
    ci = ci[(ci.item_kind == "word") & (ci.category == "action_words")].copy()
    ci["lemma"] = ci.item_definition.str.replace(" (action)", "", regex=False).str.strip()
    ci["pos"] = ci.value == "produces"
    ci = ci.groupby(["child_id", "age_month", "form", "lemma"]).pos.any().reset_index()
    rows = []
    for (c, am, form), items in ci.groupby(["child_id", "age_month", "form"]):
        lo, hi = am - 2, am + 3
        w = vv[(vv.child_id == c) & (vv.age >= lo) & (vv.age < hi)].groupby("lemma")[["K", "Kf", "A"]].sum()
        x = vt[(vt.child_id == c) & (vt.age >= lo) & (vt.age < hi)]
        m = items.merge(w, left_on="lemma", right_index=True, how="left").fillna({"K": 0, "Kf": 0, "A": 0})
        rows.append(m.assign(A_tot=x.A_tot.sum(), n_rec=len(x)))
    va = pd.concat(rows)
    n_adm = va.groupby(["child_id", "age_month", "form"]).ngroups
    va = va[va.A_tot >= 10000].copy()
    va["one"] = 1
    va["adm"] = va.child_id + "_" + va.age_month.astype(str) + va.form
    va["cband"] = pd.cut(va.age_month, CDI_EDGES, right=False)
    va["abin"] = pd.cut(va.A, [-1, 0, 9, 49, 199, 1e9], labels=["0", "1-9", "10-49", "50-199", "200+"])
    va["l2"] = np.floor(np.log2(va.A + 1)).astype(int)
    va.to_csv(P2 / "aim1_verb_admin.csv", index=False)
    adm = va.groupby(["child_id", "age_month", "form"]).ngroups
    print(f"\n== Estimator 2: CDI verbs by parent report ==\n   administrations: {n_adm}; with at least "
          f"10,000 adult tokens in the window: {adm}; verb-administration rows: {len(va)}")
    print(va.groupby(["cband", "form"], observed=True).agg(
        admins=("adm", "nunique"), rows=("one", "sum"), kids=("child_id", "nunique"),
        share_pos=("pos", "mean")).round(3).to_string())
    show("   K/A and Kf/A by CDI age band and parent report (pos = produces)",
         [boot_ratio(va, "K", "A", ["cband", "pos"]), boot_ratio(va, "Kf", "A", ["cband", "pos"])])
    va["older"] = np.where(va.age_month >= 18, "18+", "<18")
    show("   by adult frequency of the verb in the window (A bin)",
         [boot_ratio(va[va.A > 0], "K", "A", ["older", "abin", "pos"]),
          boot_ratio(va[va.A > 0], "Kf", "A", ["older", "abin", "pos"])])
    show("   verbs with no adult token in the window: mean K, mean Kf",
         [boot_ratio(va[va.A == 0], "K", "one", ["older", "pos"]),
          boot_ratio(va[va.A == 0], "Kf", "one", ["older", "pos"])])

    # ---- go / no-go: do CDI-positive verbs beat CDI-negative ones? ---------------------
    va["zK"] = (va.K - lam_r * va.A) / np.sqrt(lam_r * va.A + 1)
    va["zKf"] = (va.Kf - lam_f * va.A) / np.sqrt(lam_f * va.A + 1)
    va["detK"] = ((va.K >= 2) & (va.K > lam_r * va.A + 2 * np.sqrt(lam_r * va.A))).astype(int)
    va["detKf"] = ((va.Kf >= 2) & (va.Kf > lam_f * va.A + 2 * np.sqrt(lam_f * va.A))).astype(int)
    scores = [("A", False), ("K", False), ("Kf", False), ("zK", False), ("zKf", False),
              ("K", True), ("Kf", True)]
    rows = []
    for (c, am, form), m in va.groupby(["child_id", "age_month", "form"]):
        p, n = m[m.pos], m[~m.pos]
        if len(p) == 0 or len(n) == 0:
            continue
        r = dict(child_id=c, cband=m.cband.iloc[0])
        same = p.l2.values[:, None] == n.l2.values[None, :]
        for s, strat in scores:
            sp, sn = p[s].values[:, None], n[s].values[None, :]
            w = (sp > sn) + 0.5 * (sp == sn)
            mask = same if strat else np.ones_like(same)
            tag = s + ("_matched" if strat else "")
            r["w_" + tag], r["n_" + tag] = (w * mask).sum(), mask.sum()
        rows.append(r)
    au = pd.DataFrame(rows)
    print("\n== Go / no-go: probability a CDI-positive verb outscores a CDI-negative verb "
          "(same administration; 0.5 = chance) ==")
    print("   A = adult count alone (baseline); zK = K corrected with the under-12-month rate;")
    print("   _matched = pairs restricted to the same log2 bin of A")
    for s, strat in scores:
        tag = s + ("_matched" if strat else "")
        for by in ["cband"]:
            r = boot_ratio(au, "w_" + tag, "n_" + tag, by)
            print(f"   {tag:12s} " + "  ".join(f"{b}: {v}" for b, v in zip(r[by], r.iloc[:, -1])))
        au["all"] = "all"
        r = boot_ratio(au, "w_" + tag, "n_" + tag, "all")
        print(f"   {tag:12s} all ages: {r.iloc[0, -1]}  (pairs: {r.den.iloc[0]})")
    show("   share of verbs 'detected' (count at least 2 and above the under-12-month rate + 2 sd)",
         [boot_ratio(va, "detK", "one", ["cband", "pos"]), boot_ratio(va, "detKf", "one", ["cband", "pos"])])


if __name__ == "__main__":
    main()
