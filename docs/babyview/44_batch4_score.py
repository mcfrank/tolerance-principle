"""Batch 4 scored against the first coder (EM): all 377 clips and 40 windows.

Run on ccn2. Aggregates only; reads the categorical columns of the coded sheets
(listening/coded_batch4_{EM,AE}.csv, coded_batch4_windows_{EM,AE}.csv) and the hidden keys.
The plan and the four checks are in AUDIT.md, stated before any codes existed.

"Target-child word" (the truth) = the coder hears the target child (alone or overlapping), a
recognisable word, and the transcript's word matches or partly matches. CHILD_UNSURE counts as
not the target child (strict) unless marked lenient. Codes outside the code list (a few
"UNSURE") count as unclear.

Three versions of the judge are scored on Part A (240 random child-labelled words at 18+ months):
  draw     the run made when the batch was drawn (1 word per call; the pre-stated test)
  layer    the released 2026.2 layer (8 words per call), on the clips that are still labelled
           as the child after the speaker-label fix
  pipeline label fix + layer on all 240 clips: a clip that lost the child label counts as rejected
Weights (child_n / child_drawn) turn the even-over-children draw back into "all words".

Usage: python 44_batch4_score.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sc = importlib.import_module("37_second_coder")
code, kappa, kci, auc, wilson = sc.code, sc.kappa, sc.kci, sc.auc, sc.wilson

REL1 = "/ccn2b/dataset/babyview/2026.1/outputs/merged_transcripts_parsed.csv"
FIX1 = "/data2/tanawm/bv2026.1/relabel/fixed/merged_transcripts_parsed_2026.1.csv"
LAYER = "/ccn2b/dataset/babyview/2026.2/outputs/annotations/child_speech/child_speech_2026.2.parquet"
BANDS = ["18-22", "22-26", "26-30", "30-99"]
NB = 1000


def wprf(y, g, w=None):
    """Precision, recall, F1 of accept flags g against truth y, optionally weighted."""
    y, g = np.asarray(y, bool), np.asarray(g, bool)
    w = np.ones(len(y)) if w is None else np.asarray(w, float)
    tp, fp, fn = w[g & y].sum(), w[g & ~y].sum(), w[~g & y].sum()
    return (tp / (tp + fp) if tp + fp else np.nan, tp / (tp + fn) if tp + fn else np.nan,
            2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else np.nan)


def boot(d, fn, rng, n=NB):
    """95% interval of fn(d) from resampling children (rows of a child stay together)."""
    parts = [g for _, g in d.groupby("child_id")]
    out = [fn(pd.concat([parts[i] for i in rng.integers(0, len(parts), len(parts))])) for _ in range(n)]
    return np.nanpercentile(np.array(out, float), [2.5, 97.5], axis=0)


def pct(x):
    return "n/a" if x != x else f"{100 * x:.0f}%"


def ci(b):
    return f"[{pct(b[0])}, {pct(b[1])}]"


def what(d):
    return np.where(d.y, "target-child word", np.where(d.tc, "target child, not that word", d.grp))


def judge_block(d, g, rng, J, name):
    """Print P/R/F1 (unweighted with child-resampled interval, and weighted) for accept column g."""
    out = {}
    for lab, z in [("all 18+", d)] + [(b, d[d.band == b]) for b in BANDS] + [("22+", d[d.band != "18-22"])]:
        if len(z) == 0:
            continue
        p, r, f = wprf(z.y, z[g])
        bs = boot(z, lambda q: wprf(q.y, q[g]), rng)
        pw, rw, fw = wprf(z.y, z[g], z.w)
        bw = boot(z, lambda q: wprf(q.y, q[g], q.w), rng)
        fa, faw = wprf(z.y, np.ones(len(z), bool))[2], wprf(z.y, np.ones(len(z), bool), z.w)[2]
        dlt = boot(z, lambda q: wprf(q.y, q[g])[2] - wprf(q.y, np.ones(len(q), bool))[2], rng)
        print(f"  {lab:8s} n {len(z):3d} | P {pct(p)} {ci(bs[:, 0])} R {pct(r)} {ci(bs[:, 1])} F1 {pct(f)} {ci(bs[:, 2])} | accept-all F1 {pct(fa)}, "
              f"gain {100 * (f - fa):+.0f} [{100 * dlt[0]:+.0f}, {100 * dlt[1]:+.0f}] | keeps {pct(z[g].mean())} | weighted: P {pct(pw)} {ci(bw[:, 0])} R {pct(rw)} {ci(bw[:, 1])} "
              f"F1 {pct(fw)} {ci(bw[:, 2])}, accept-all F1 {pct(faw)}, keeps {pct(np.average(z[g], weights=z.w))}")
        out[lab] = dict(n=len(z), P=p, R=r, F1=f, P_ci=bs[:, 0].tolist(), R_ci=bs[:, 1].tolist(), F1_ci=bs[:, 2].tolist(), F1_all=fa, keep=float(z[g].mean()),
                        Pw=pw, Rw=rw, F1w=fw, Pw_ci=bw[:, 0].tolist(), Rw_ci=bw[:, 1].tolist(), F1w_ci=bw[:, 2].tolist(), F1w_all=faw)
    J[name] = out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    W, L = a.work, a.work / "listening"
    rd = lambda f: pd.read_csv(f, keep_default_na=False, dtype=str)
    rng = np.random.default_rng(1)
    J = {}
    assert np.allclose(wprf([1, 1, 0, 0], [1, 0, 1, 0]), (0.5, 0.5, 0.5)) and np.allclose(wprf([1, 0], [1, 1], [3, 1]), (0.75, 1.0, 6 / 7))

    k = pd.read_csv(L / "batch4" / "key.csv")
    em = code(rd(L / "coded_batch4_EM.csv"))
    odd = {c: sorted(set(em[c].str.strip()) - ok) for c, ok in [("speaker", set(sc.GROUP)), ("speech_type", {"WORD", "BABBLE", "VOCAL", "UNCLEAR", ""}),
                                                                 ("word_match", {"MATCH", "PARTIAL", "NO_MATCH", "UNCLEAR", ""})]}
    print("codes outside the code list (counted as unclear):", {c: {v: int((em[c].str.strip() == v).sum()) for v in vs} for c, vs in odd.items() if vs})
    b = em.merge(k, on="clip_id", validate="one_to_one")
    assert len(b) == len(k) == 377 and (b.speaker.str.strip() != "").all()
    lay = pd.read_parquet(LAYER, columns=["video_id", "token_id", "target_child_said", "accept", "speaker", "said"],
                          filters=[("video_id", "in", sorted(set(k.video_id)))]).rename(columns={"speaker": "lay_speaker", "said": "lay_said"})
    b = b.merge(lay, on=["video_id", "token_id"], how="left", validate="one_to_one")
    b["in_layer"] = b.accept.notna()
    b["g_draw"] = b.conf >= 50
    b["g_layer"] = b.accept.fillna(False).astype(bool)
    b["w"] = (b.child_n / b.child_drawn).fillna(1.0)
    b["what"] = what(b)
    b["oc"] = b.other_child_in_clip.str.strip().replace("", "NO")
    print(f"coded {len(b)} clips, {b.child_id.nunique()} children; still labelled as the child after the label fix (in the released layer): {int(b.in_layer.sum())}")

    print("\n== 0. Two coders on batch 4 (the 75 double-coded clips) ==")
    d = em.merge(code(rd(L / "coded_batch4_AE.csv")), on="clip_id", suffixes=("_1", "_2")).merge(k[["clip_id", "stratum"]], on="clip_id")
    J["coders"] = {}
    for name, g in [("all 75", d), ("18+ months", d[d.stratum != "under18_accepted"]), ("12-18 months, accepted", d[d.stratum == "under18_accepted"])]:
        po, kp = kappa(g.y_1, g.y_2)
        lo, hi = kci(g.y_1, g.y_2, rng)
        ps, ks = kappa(g.tc_1, g.tc_2)
        r1 = lambda s: s.replace("child, unsure which", "other child")
        pg, kg = kappa(r1(g.grp_1), r1(g.grp_2))
        print(f"{name}: n {len(g)} | target-child word: coder 1 yes {pct(g.y_1.mean())}, coder 2 yes {pct(g.y_2.mean())}; agree {pct(po)}, kappa {kp:.2f} [{lo:.2f}, {hi:.2f}] | "
              f"target child speaking: agree {pct(ps)}, kappa {ks:.2f} | who is speaking (4 groups): agree {pct(pg)}, kappa {kg:.2f}")
        J["coders"][name] = dict(n=len(g), agree=po, kappa=kp, kappa_ci=[lo, hi], yes1=float(g.y_1.mean()), yes2=float(g.y_2.mean()))
    print("target-child word, coder 1 (rows) by coder 2 (columns):")
    print(pd.crosstab(d.y_1, d.y_2).to_string())
    dis = d[d.y_1 != d.y_2]
    why = np.where(dis.tc_1 != dis.tc_2, "who is speaking", np.where(dis.speech_type_1.str.strip() != dis.speech_type_2.str.strip(), "word vs babble/vocal", "whether the word matches"))
    print("why they disagree:", pd.Series(why).value_counts().to_dict(), "| direction:", {"coder 1 yes, coder 2 no": int((dis.y_1 & ~dis.y_2).sum()), "coder 1 no, coder 2 yes": int((~dis.y_1 & dis.y_2).sum())})
    print("who is speaking, coder 1 (rows) by coder 2 (columns):")
    print(pd.crosstab(d.grp_1, d.grp_2).to_string())
    print("coder 2 scored against coder 1 as a system: P %s R %s F1 %s" % tuple(pct(x) for x in wprf(d.y_1, d.y_2)))
    o1, o2 = d.other_child_in_clip_1.str.strip().replace("", "NO") != "NO", d.other_child_in_clip_2.str.strip().replace("", "NO") != "NO"
    print(f"'another child in the clip' (yes or unsure): coder 1 {pct(o1.mean())}, coder 2 {pct(o2.mean())}, agree {pct(kappa(o1, o2)[0])}, kappa {kappa(o1, o2)[1]:.2f}")

    print("\n== A. 18 months and over: 240 random child-labelled words ==")
    m = b[b.stratum != "under18_accepted"].copy()
    print(f"n {len(m)}, children {m.child_id.nunique()}; sum of weights by band (words in the frame): {m.groupby('band').w.sum().round(0).astype(int).to_dict()}")
    sh = pd.DataFrame({"unweighted": m.what.value_counts(normalize=True), "weighted to all words": m.groupby("what").w.sum() / m.w.sum()}).sort_values("unweighted", ascending=False)
    print("what the clip is:")
    print((100 * sh).round(0).to_string())
    J["A_what"] = {i: dict(unweighted=float(r.unweighted), weighted=float(r["weighted to all words"])) for i, r in sh.iterrows()}
    J["A_true"] = {}
    for lab, z in [("all 18+", m)] + [(x, m[m.band == x]) for x in BANDS] + [("22+", m[m.band != "18-22"])]:
        bu, bw = boot(z, lambda q: q.y.mean(), rng), boot(z, lambda q: np.average(q.y, weights=q.w), rng)
        print(f"  {lab:8s} n {len(z):3d}, children {z.child_id.nunique():2d} | target-child word {pct(z.y.mean())} {ci(bu)} (lenient {pct(z.ylen.mean())}); weighted {pct(np.average(z.y, weights=z.w))} {ci(bw)} | "
              f"target child speaking {pct(z.tc.mean())} | draw-time judge accepts {pct(z.g_draw.mean())}, layer accepts {pct(z.g_layer[z.in_layer].mean())} of {int(z.in_layer.sum())}")
        J["A_true"][lab] = dict(n=len(z), children=int(z.child_id.nunique()), true=float(z.y.mean()), true_ci=bu.tolist(), true_w=float(np.average(z.y, weights=z.w)), true_w_ci=bw.tolist(),
                                lenient=float(z.ylen.mean()), tc=float(z.tc.mean()))
    per = m.groupby("child_id").agg(n=("y", "size"), real=("y", "mean"))
    print(f"  per child with 8+ clips ({(per.n >= 8).sum()} children): target-child word min/quartiles/max {(100 * per.real[per.n >= 8].quantile([0, .25, .5, .75, 1])).round(0).tolist()}")

    print("\nJudge as run when the batch was drawn (1 word per call; check 1 as stated), all 240:")
    judge_block(m, "g_draw", rng, J, "A_draw")
    ml = m[m.in_layer].copy()
    print(f"\nReleased layer (8 words per call), the {len(ml)} clips still labelled as the child:")
    judge_block(ml, "g_layer", rng, J, "A_layer")
    print("\nLabel fix + layer, all 240 (a clip that lost the child label counts as rejected):")
    judge_block(m, "g_layer", rng, J, "A_pipeline")
    print("\nLabel fix alone (keep a word if it is still labelled as the child), all 240:")
    judge_block(m, "in_layer", rng, J, "A_fix_only")
    print(f"  clips that lost the child label: n {int((~m.in_layer).sum())}, of which target-child word {pct(m.y[~m.in_layer].mean())}; kept: {pct(m.y[m.in_layer].mean())}")
    print(f"\nAUC for target-child word: draw-time score {auc(m.y, m.conf):.2f} (all 240); layer score {auc(ml.y, ml.target_child_said):.2f} ({len(ml)} clips); "
          f"ASR word score {auc(m.y, m.score.fillna(m.score.median())):.2f}")
    print(f"draw-time vs layer decision on the same {len(ml)} clips: agree {pct(kappa(ml.g_draw, ml.g_layer)[0])}, kappa {kappa(ml.g_draw, ml.g_layer)[1]:.2f}; "
          f"judge vs coder kappa: draw {kappa(m.g_draw, m.y)[1]:.2f}, layer {kappa(ml.g_layer, ml.y)[1]:.2f}")
    for lenient, nm in [(False, "strict"), (True, "lenient (child-unsure counts as the target child)")]:
        y = ml.ylen if lenient else ml.y
        print(f"  layer, truth {nm}: P %s R %s F1 %s" % tuple(pct(x) for x in wprf(y, ml.g_layer)))
    dd = ml.merge(d[["clip_id", "y_2", "ylen_2"]], on="clip_id")
    print(f"  layer on the {len(dd)} double-coded 18+ clips: vs coder 1 F1 {pct(wprf(dd.y, dd.g_layer)[2])}, vs coder 2 F1 {pct(wprf(dd.y_2, dd.g_layer)[2])}, "
          f"vs both-say-yes F1 {pct(wprf(dd.y & dd.y_2, dd.g_layer)[2])}, vs either F1 {pct(wprf(dd.y | dd.y_2, dd.g_layer)[2])}")

    print("\nCheck 2 (22+ months): share of words kept and share of kept words that are right, by cut-off")
    J["A_cuts"] = {}
    for nm, z, s in [("draw-time score, all clips at 22+", m[m.band != "18-22"], "conf"), ("layer score, clips still labelled as the child at 22+", ml[ml.band != "18-22"], "target_child_said")]:
        rows = {}
        for c in (30, 50, 70, 80, 90, 95, 100):
            g = (z[s] >= c).to_numpy()
            p, r, f = wprf(z.y, g)
            pw, rw, _ = wprf(z.y, g, z.w)
            rows[c] = f"keeps {pct(g.mean())} (weighted {pct(np.average(g, weights=z.w))}), right {pct(p)} (weighted {pct(pw)}), keeps {pct(r)} of real words (weighted {pct(rw)}), n kept {int(g.sum())}"
            J["A_cuts"].setdefault(nm, {})[c] = dict(keep=float(g.mean()), P=p, R=r, keep_w=float(np.average(g, weights=z.w)), Pw=pw, Rw=rw)
        print(f"  {nm} (n {len(z)}, real {pct(z.y.mean())}):")
        for c, t in rows.items():
            print(f"    >= {c}: {t}")

    fp, fn = ml[ml.g_layer & ~ml.y], ml[~ml.g_layer & ml.y]
    print(f"\nlayer false accepts (n {len(fp)} of {int(ml.g_layer.sum())} accepted):", fp.what.value_counts().to_dict())
    print(f"layer false rejects: {len(fn)} of {int(ml.y.sum())} real words; their layer score quartiles {fn.target_child_said.quantile([.25, .5, .75]).round(0).tolist() if len(fn) else []}; "
          f"layer speaker label on them {fn.lay_speaker.value_counts().to_dict()}, said {fn.lay_said.value_counts().to_dict()}")
    print("layer's own speaker label (rows) by coder's speaker group (columns):")
    print(pd.crosstab(ml.lay_speaker.fillna("(none)"), ml.grp).to_string())
    print("by home:", {h: f"n {len(g)}, real {pct(g.y.mean())}, other child speaking {pct((g.grp == 'other child').mean())}, child unsure {pct((g.grp == 'child, unsure which').mean())}, "
                          f"layer P {pct(wprf(g.y[g.in_layer], g.g_layer[g.in_layer])[0])} R {pct(wprf(g.y[g.in_layer], g.g_layer[g.in_layer])[1])}" for h, g in m.groupby("home")})
    print("coder hears another child in the clip:", {o: f"n {len(g)}, real {pct(g.y.mean())}, layer accepts {pct(g.g_layer[g.in_layer].mean())}, of accepted real {pct(g.y[g.g_layer].mean())}" for o, g in m.groupby("oc")})

    print("\n== B. 12-18 months: words the draw-time judge accepted ==")
    u = b[b.stratum == "under18_accepted"].copy()
    bu = boot(u, lambda q: q.y.mean(), rng)
    print(f"n {len(u)}, children {u.child_id.nunique()} | target-child word {pct(u.y.mean())} {ci(bu)} (lenient {pct(u.ylen.mean())}); target child speaking {pct(u.tc.mean())}")
    print("  what the clip is:", (100 * u.what.value_counts(normalize=True)).round(0).to_dict())
    pc = u.groupby("child_id").agg(real=("y", "sum"), n=("y", "size"), home=("home", "first"))
    print("  per child (real of coded), sorted:", sorted([f"{int(s)}/{int(n)}" for s, n in zip(pc.real, pc.n)], key=lambda t: (-int(t.split('/')[1]), -int(t.split('/')[0]))))
    full = pc[pc.n == 7]
    print(f"  check 4 (usable = at least 3 of 7 real): {len(full)} children have 7 clips: usable {(full.real >= 3).sum()}, not usable {(full.real < 3).sum()}; "
          f"{(pc.n < 7).sum()} children have fewer than 7 (of these {(pc.real[pc.n < 7] >= 3).sum()} already have 3+ real)")
    print(f"  mean over children of the child's real share: {pct((pc.real / pc.n).mean())}; children with none real: {(pc.real == 0).sum()}; all real: {(pc.real == pc.n).sum()}")
    it = pd.read_csv(L / "batch4" / "items.csv", keep_default_na=False)
    ar = pd.read_csv(L / "batch4" / "argon.csv", keep_default_na=False)
    ar = ar[ar.error == ""][["item", "conf"]].rename(columns={"conf": "c"})
    pool = it[it.pool == "under"].merge(ar, on="item", how="left")
    pool["acc"] = pd.to_numeric(pool.c, errors="coerce") >= 50
    pa = pool.groupby("child_id").agg(pool_n=("acc", "size"), acc=("acc", "mean"), child_n=("child_n", "first"))
    pc = pc.join(pa)
    pc["est_acc"] = pc.child_n * pc.acc
    pc["est_real"] = pc.est_acc * pc.real / pc.n
    print(f"  weighted by each child's estimated number of accepted words: target-child word {pct((pc.est_real.sum()) / pc.est_acc.sum())}")
    print(f"  per child, estimated real accepted words per 100 child-labelled words (accept rate x real share): quartiles {(100 * pc.acc * pc.real / pc.n).quantile([0, .25, .5, .75, 1]).round(1).tolist()}")
    print(f"  per child, estimated real accepted words at 12-18 months in all: quartiles {pc.est_real.quantile([0, .25, .5, .75, 1]).round(0).tolist()}; total {pc.est_real.sum():.0f} of {pc.child_n.sum():.0f} child-labelled words "
          f"({pct(pc.est_real.sum() / pc.child_n.sum())}); the top 3 children hold {pct(pc.est_real.nlargest(3).sum() / pc.est_real.sum())}")
    ul = u[u.in_layer]
    print(f"  released layer on these clips: {len(ul)} still labelled as the child; layer accepts {int(ul.g_layer.sum())}; of those real {pct(ul.y[ul.g_layer].mean())}; of the {int((~ul.g_layer).sum())} it now rejects, real {pct(ul.y[~ul.g_layer].mean())}; "
          f"lost the label: {int((~u.in_layer).sum())}, real {pct(u.y[~u.in_layer].mean())}")
    print(f"  judge score within Part B: AUC draw {auc(u.y, u.conf):.2f}, layer {auc(ul.y, ul.target_child_said):.2f}; real at draw score 90+ {pct(u.y[u.conf >= 90].mean())} (n {(u.conf >= 90).sum()}), below {pct(u.y[u.conf < 90].mean())} (n {(u.conf < 90).sum()})")
    print("  by home:", {h: f"n {len(g)}, children {g.child_id.nunique()}, real {pct(g.y.mean())}, other child {pct((g.grp == 'other child').mean())}, unsure which child {pct((g.grp == 'child, unsure which').mean())}" for h, g in u.groupby("home")})
    print("  coder hears another child:", {o: f"n {len(g)}, real {pct(g.y.mean())}" for o, g in u.groupby("oc")})
    J["B"] = dict(n=len(u), children=int(u.child_id.nunique()), true=float(u.y.mean()), true_ci=bu.tolist(), lenient=float(u.ylen.mean()), usable=int((full.real >= 3).sum()), not_usable=int((full.real < 3).sum()),
                  fewer_than_7=int((pc.n < 7).sum()), layer_accepts=int(ul.g_layer.sum()), layer_true=float(ul.y[ul.g_layer].mean()))

    print("\n== C. Windows: how many of the child's words does the transcript have? ==")
    wk = pd.read_csv(L / "batch4" / "windows_key.csv")
    ws = rd(L / "batch4" / "windows_sheet.csv")[["clip_id", "asr_words"]]
    we = rd(L / "coded_batch4_windows_EM.csv")
    vids = set(wk.video_id)
    tok = pd.read_csv(REL1, usecols=["video_id", "token_id", "token", "token_start_time", "token_end_time", "spacy_is_alpha", "speaker"], dtype={"video_id": str, "token": str}, low_memory=False)
    tok = tok[tok.video_id.isin(vids)].drop_duplicates(["video_id", "token_id"])
    for c in ["token_start_time", "token_end_time"]:
        tok[c] = pd.to_numeric(tok[c], errors="coerce")
    tok = tok.dropna(subset=["token_start_time"])
    tok = tok[tok.spacy_is_alpha.astype(str).str.lower() == "true"]
    fx = pd.read_csv(FIX1, usecols=["video_id", "token_id", "speaker"], dtype={"video_id": str}, low_memory=False)
    fx = fx[fx.video_id.isin(vids)].drop_duplicates(["video_id", "token_id"]).rename(columns={"speaker": "sp_fix"})
    wl = pd.read_parquet(LAYER, columns=["video_id", "token_id", "accept"], filters=[("video_id", "in", sorted(vids))])
    rows, same = [], 0
    for r in wk.merge(ws, on="clip_id").merge(we, on="clip_id").itertuples():
        t = tok[tok.video_id == r.video_id]
        mid = (t.token_start_time + t.token_end_time) / 2
        t = t[(mid >= r.st) & (mid < r.st + 10)].sort_values("token_start_time")
        same += " ".join(f"{i}:{x}" for i, x in enumerate(t.token.str.lower().str.strip(" .,!?\"'"), 1)) == r.asr_words
        chi = {int(x) for x in r.chi_words.replace(";", ",").split(",") if x.strip()}
        t = t.assign(clip_id=r.clip_id, idx=range(1, len(t) + 1))
        t["chi"] = t.idx.isin(chi)
        t["bad_idx"] = len([x for x in chi if x > len(t)])
        rows.append(t[["clip_id", "video_id", "token_id", "idx", "speaker", "chi", "bad_idx"]])
    T = pd.concat(rows).merge(fx, on=["video_id", "token_id"], how="left").merge(wl, on=["video_id", "token_id"], how="left")
    T["k1"], T["kf"] = T.speaker == "KCHI", T.sp_fix == "KCHI"
    T["acc"] = T.kf & T.accept.fillna(False).astype(bool)
    print(f"word lists rebuilt identically for {same} of {len(wk)} windows; listed words {len(T)}; numbers beyond the list: {int(T.drop_duplicates('clip_id').bad_idx.sum())}; "
          f"child-labelled words missing from the layer: {int((T.kf & T.accept.isna()).sum())}")
    agg = T.groupby("clip_id").agg(listed=("idx", "size"), said=("chi", "sum"), said_k1=("chi", lambda s: (s & T.loc[s.index, "k1"]).sum()), said_kf=("chi", lambda s: (s & T.loc[s.index, "kf"]).sum()),
                                   said_acc=("chi", lambda s: (s & T.loc[s.index, "acc"]).sum()), k1=("k1", "sum"), kf=("kf", "sum"), acc=("acc", "sum"))
    w = wk.merge(we, on="clip_id").merge(agg, on="clip_id", how="left").fillna({c: 0 for c in agg.columns})
    w["missing"] = pd.to_numeric(w.chi_missing, errors="coerce").fillna(0)
    w["heard"] = w.said + w.missing
    w["w"] = w.frame_n / w.groupby(["band", "kind"]).clip_id.transform("size")
    print(f"windows {len(w)} ({w.kind.value_counts().to_dict()}), children {w.child_id.nunique()}; windows where the coder heard target-child words: {int((w.heard > 0).sum())} "
          f"(by kind {w[w.heard > 0].kind.value_counts().to_dict()}); another child audible (yes or unsure): {int((w.other_child_in_clip.str.strip() != 'NO').sum())}")
    print(f"target-child words heard {int(w.heard.sum())}: in the transcript {int(w.said.sum())}, not in the transcript {int(w.missing.sum())}")
    print("label the transcript gives the child's transcribed words: released 2026.1", T[T.chi].speaker.value_counts().to_dict(), "| after the fix", T[T.chi].sp_fix.value_counts().to_dict())

    def rec(q, wt):
        x = q.w if wt else 1.0
        h = (q.heard * x).sum()
        return [(q[c] * x).sum() / h if h else np.nan for c in ("said", "said_k1", "said_kf", "said_acc")] + \
               [(q["said_" + c] * x).sum() / (q[c] * x).sum() if (q[c] * x).sum() else np.nan for c in ("k1", "kf", "acc")]

    names = ["recall: transcribed at all", "recall: transcribed and labelled as the child (2026.1 labels)", "recall: same, fixed labels", "recall: same and accepted by the layer",
             "precision in windows: child-labelled words (2026.1 labels) the child said", "precision: fixed labels", "precision: accepted by the layer"]
    J["C"] = dict(heard=int(w.heard.sum()), transcribed=int(w.said.sum()), windows_with_child_words=int((w.heard > 0).sum()))
    for wt in (False, True):
        est, bs = rec(w, wt), boot(w, lambda q: rec(q, wt), rng)
        print("weighted to all 10 s windows at 18+ months:" if wt else "unweighted:")
        for nm, e, lo, hi in zip(names, est, bs[0], bs[1]):
            print(f"  {nm}: {pct(e)} [{pct(lo)}, {pct(hi)}]")
        J["C"]["weighted" if wt else "unweighted"] = {nm: dict(est=e, ci=[lo, hi]) for nm, e, lo, hi in zip(names, est, bs[0], bs[1])}
    print(f"counts behind the precision lines: child-labelled listed words 2026.1 {int(w.k1.sum())}, fixed {int(w.kf.sum())}, accepted {int(w.acc.sum())}")
    print("by band (heard, in transcript, labelled child after fix, accepted):", {bd: [int(g.heard.sum()), int(g.said.sum()), int(g.said_kf.sum()), int(g.said_acc.sum())] for bd, g in w.groupby("band")})
    print(f"share of heard words that sit in the 3 windows with most: {pct(w.heard.nlargest(3).sum() / w.heard.sum())}")
    w2 = rd(L / "coded_batch4_windows_AE.csv")
    t2 = T.merge(w2[["clip_id", "chi_words"]], on="clip_id")
    t2["chi2"] = [i in {int(x) for x in s.replace(";", ",").split(",") if x.strip()} for i, s in zip(t2.idx, t2.chi_words)]
    m2 = w.merge(w2[["clip_id", "chi_missing"]], on="clip_id", suffixes=("", "_2"))
    print(f"two coders on the 8 double-coded windows: {len(t2)} listed words, 'the target child said it' coder 1 {int(t2.chi.sum())}, coder 2 {int(t2.chi2.sum())}, agree {pct(kappa(t2.chi, t2.chi2)[0])}, "
          f"kappa {kappa(t2.chi, t2.chi2)[1]:.2f}; missing words coder 1 {int(m2.missing.sum())}, coder 2 {int(pd.to_numeric(m2.chi_missing_2, errors='coerce').fillna(0).sum())}")

    (L / "batch4_score.json").write_text(json.dumps(J, indent=1, default=float))
    print("\nwrote", L / "batch4_score.json")


if __name__ == "__main__":
    main()
