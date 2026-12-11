"""First look: can pooled transcript signals tell when a second child is in a recording?

Run on ccn2. Aggregates only; no ids, words or audio are printed.

Token-level flags for a sibling were weak (README: the voice-type label at the word, and the
judge's own "another child" question). This asks whether the same weak signals work when pooled
over a whole recording, over the minute around a word, or over a diarization speaker cluster.

Signals, all from tables already on disk:
  voice type  - share of child-voiced words labelled other-child (OCH) rather than key child
  clusters    - diarization speaker ids: how child-voiced words split across clusters
  judge       - the released layer's heard-speaker field and accept rate, pooled
  long turns  - share of key-child-labelled words in utterances of 4+ words
Truth: the first coder's batch 4 codes (377 word clips, 40 windows): "another child in the
clip" and "target-child word".

Usage: python 48_second_child_signal.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import importlib
from pathlib import Path

import numpy as np
import pandas as pd

S = importlib.import_module("37_second_coder")

ALL = "/ccn2b/dataset/babyview/2026.2/outputs/merged_transcripts_parsed.csv"
LAYER = "/ccn2b/dataset/babyview/2026.2/outputs/annotations/child_speech/child_speech_2026.2.parquet"
REC = ["och_share", "second_cl_share", "n_child_cl", "heard_other_share", "rej_rate", "long_share"]
LOC = ["och_share_60", "heard_other_60", "rej_rate_60"]
CLU = ["cl_och_share", "cl_heard_other", "cl_rej_rate", "cl_long_share"]
COMPOSITE = ["och_share", "second_cl_share", "heard_other_share", "och_share_60", "cl_och_share"]


def shape(s):
    """Letter/digit pattern of each value, so the format can be shown without the values."""
    return s.fillna("<missing>").astype(str).str.replace(r"[0-9]", "9", regex=True).str.replace(r"[A-Za-z]", "a", regex=True)


def ratio(a, b):
    return a / b.where(b > 0)


def rec_features(a):
    """Per-recording signals from a word table with k, o, lk, judged, acc, ho flags."""
    r = a.groupby("video_id").agg(n_words=("k", "size"), n_kchi=("k", "sum"), n_och=("o", "sum"), n_long=("lk", "sum"),
                                  n_judged=("judged", "sum"), n_acc=("acc", "sum"), n_ho=("ho", "sum"))
    c = a.assign(c=a.k | a.o).groupby(["video_id", "speaker_id"]).agg(n=("k", "size"), child=("c", "sum"))
    g = c[(c.n >= 5) & (c.child > c.n / 2)].groupby("video_id").child
    r["n_child_cl"] = g.size().reindex(r.index).fillna(0)
    r["second_cl_share"] = (1 - g.max() / g.sum()).reindex(r.index).fillna(0)
    r["och_share"] = ratio(r.n_och, r.n_kchi + r.n_och)
    r["heard_other_share"] = ratio(r.n_ho, r.n_judged)
    r["rej_rate"] = 1 - ratio(r.n_acc, r.n_judged)
    r["long_share"] = ratio(r.n_long, r.n_kchi)
    return r


def pooled(o, pre, sfx):
    k, och, j = o.k.sum(), o.o.sum(), o.judged.sum()
    nz = lambda a, b: a / b if b > 0 else np.nan
    return {f"{pre}och_share{sfx}": nz(och, k + och), f"{pre}heard_other{sfx}": nz(o.ho.sum(), j), f"{pre}rej_rate{sfx}": 1 - nz(o.acc.sum(), j) if j > 0 else np.nan}


def clip_features(tv, tid, t0, t1, pad=60):
    """Signals near one clip, leaving out the clip's own word: the minute each side, and the word's speaker cluster."""
    o = tv[tv.token_id != tid] if tid is not None else tv
    d = pooled(o[(o.token_end_time >= t0 - pad) & (o.token_start_time <= t1 + pad)], "", "_60")
    me = tv[tv.token_id == tid] if tid is not None else tv.iloc[:0]
    if len(me):
        c = o[o.speaker_id == me.speaker_id.iloc[0]]
        d.update(pooled(c, "cl_", ""), cl_n=len(c), cl_long_share=c.lk.sum() / c.k.sum() if c.k.sum() else np.nan)
    return d


def auc(y, x):
    y, x = np.asarray(y, bool), np.asarray(x, float)
    ok = ~np.isnan(x)
    return S.auc(y[ok], x[ok]), int(ok.sum())


def auc_table(d, y, feats, label):
    print(f"{label}: n {len(d)}, positives {int(np.sum(y))}")
    print("   " + "; ".join(f"{f} {auc(y, d[f])[0]:.2f}" for f in feats))


def thirds(d, f, y="y"):
    q = pd.qcut(d[f].fillna(d[f].median()).rank(method="first"), 3, labels=["low", "mid", "high"])
    return {str(k): f"{int(g[y].sum())}/{len(g)} ({g[y].mean():.0%})" for k, g in d.groupby(q, observed=True)}


def selftest():
    a = pd.DataFrame(dict(video_id=["v"] * 12, speaker_id=["A"] * 6 + ["B"] * 6, k=[True] * 6 + [False] * 6, o=[False] * 6 + [True] * 6, lk=[True] * 3 + [False] * 9,
                          judged=[True] * 6 + [False] * 6, acc=[True] * 3 + [False] * 9, ho=[False] * 5 + [True] + [False] * 6,
                          token_id=range(12), token_start_time=np.arange(12.0), token_end_time=np.arange(12.0) + 0.5))
    r = rec_features(a).loc["v"]
    assert (r.och_share, r.n_child_cl, r.second_cl_share, r.rej_rate, r.long_share) == (0.5, 2, 0.5, 0.5, 0.5) and np.isclose(r.heard_other_share, 1 / 6)
    c = clip_features(a, 0, 0.0, 0.5, pad=3)
    assert c["cl_n"] == 5 and c["cl_och_share"] == 0 and np.isclose(c["cl_rej_rate"], 0.6) and c["och_share_60"] == 0
    assert np.isclose(clip_features(a, None, 5.0, 6.0, pad=1)["och_share_60"], 0.5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    L = ap.parse_args().work / "listening"
    selftest()
    rd = lambda f: pd.read_csv(f, keep_default_na=False, dtype=str)

    print("== 0. The new transcript table: voice type and diarization speaker id ==")
    t = pd.read_csv(ALL, usecols=["video_id", "token_id", "utterance_id", "token_start_time", "token_end_time", "speaker", "speaker_id", "spacy_is_alpha"],
                    dtype={"video_id": str, "speaker_id": str}, low_memory=False)
    print(f"words {len(t):,}, recordings {t.video_id.nunique():,}")
    print("voice type:", (t.speaker.fillna("<missing>").value_counts(normalize=True).round(3)).to_dict())
    print("speaker id formats (digits as 9, letters as a):", shape(t.speaker_id).value_counts().head(6).to_dict(), "| distinct values overall:", t.speaker_id.nunique())
    t["speaker_id"] = t.speaker_id.fillna("<missing>")
    cl = t.groupby(["video_id", "speaker_id", "speaker"]).size().unstack(fill_value=0)
    maj = cl.idxmax(axis=1)
    q = lambda s: np.round(np.percentile(s, [10, 25, 50, 75, 90]), 2).tolist()
    print(f"speaker clusters {len(cl):,}; per recording (10/25/50/75/90th): {q(cl.groupby('video_id').size())}; words carrying their cluster's majority voice type: {cl.max(axis=1).sum() / cl.values.sum():.1%}")
    for v in ["KCHI", "OCH"]:
        n = (maj == v).groupby("video_id").sum()
        print(f"  clusters that are mostly {v}, per recording: none {np.mean(n == 0):.0%}, one {np.mean(n == 1):.0%}, two or more {np.mean(n >= 2):.0%}")

    lay = pd.read_parquet(LAYER, columns=["video_id", "token_id", "accept", "speaker"]).rename(columns={"speaker": "heard"})
    t = t.merge(lay, on=["video_id", "token_id"], how="left")
    print(f"layer rows {len(lay):,}; found in the new table by recording and token id: {t.accept.notna().sum() / len(lay):.1%}; of those still labelled key child there: {(t[t.accept.notna()].speaker == 'KCHI').mean():.1%}")
    t["judged"], t["acc"], t["ho"] = t.accept.notna(), t.accept.fillna(False).astype(bool), t.heard.eq("OTHER_CHILD")
    a = t[t.spacy_is_alpha.astype(str).str.lower() == "true"].copy()
    a["k"], a["o"] = a.speaker.eq("KCHI"), a.speaker.eq("OCH")
    a["lk"] = a.k & (a.groupby(["video_id", "utterance_id"]).token_id.transform("size") >= 4)
    rec = rec_features(a)
    has = rec[(rec.n_kchi + rec.n_och) >= 20]
    print(f"recordings with 20+ child-voiced words: {len(has):,} of {len(rec):,}; other-child share of child-voiced words (10/25/50/75/90th): {q(has.och_share)}; "
          f"share with two or more child-voiced clusters: {np.mean(has.n_child_cl >= 2):.0%}; judge heard another child, share of judged words: {q(has.heard_other_share.dropna())}")
    print("rank correlations between recording signals (20+ child-voiced words):")
    print(has[REC].corr(method="spearman").round(2).to_string())

    print("\n== 1. Batch 4 clips: signals for each clip's recording, minute and speaker cluster ==")
    k = pd.read_csv(L / "batch4" / "key.csv")
    b = S.code(rd(L / "coded_batch4_EM.csv")).merge(k, on="clip_id", validate="one_to_one")
    b["oc"] = b.other_child_in_clip.str.strip().replace("", "NO")
    av = {v: g for v, g in a[a.video_id.isin(set(k.video_id))].groupby("video_id")}
    empty = a.iloc[:0]
    b = pd.concat([b, pd.DataFrame([clip_features(av.get(r.video_id, empty), r.token_id, r.on, r.off) for r in b.itertuples()], index=b.index)], axis=1)
    b = b.merge(rec[REC + ["n_kchi", "n_och", "n_judged"]], left_on="video_id", right_index=True, how="left")
    b = b.merge(lay, on=["video_id", "token_id"], how="left")
    b["g"] = b.accept.fillna(False).astype(bool)
    b["multi"] = b.home == "multi"
    b["u18"] = b.stratum == "under18_accepted"
    b["composite"] = b[COMPOSITE].rank(pct=True).mean(axis=1)
    FE = REC + LOC + CLU + ["composite"]
    print(f"clips {len(b)}; in the new table {int(b.cl_n.notna().sum())}; recordings {b.video_id.nunique()}; children {b.child_id.nunique()} ({b[b.multi].child_id.nunique()} in multi-child homes)")
    print("coder heard another child in the clip, by home:", pd.crosstab(b.oc, b.home).to_dict())
    print("who the coder heard, by home (share of clips):", pd.crosstab(b.grp, b.home, normalize="columns").round(2).to_dict())

    print("\n== 2. Do the signals find the clips where the coder heard another child? (AUC; 0.5 = chance) ==")
    auc_table(b, b.oc != "NO", FE, "all clips, another child YES or UNSURE")
    auc_table(b, b.oc == "YES", FE, "all clips, another child YES")
    m = b[b.multi]
    auc_table(m, m.oc != "NO", FE, "multi-child homes only, YES or UNSURE")
    auc_table(m, m.grp.isin(["other child", "child, unsure which"]), FE, "multi-child homes only, the word itself is another or unplaced child")
    wk = pd.read_csv(L / "batch4" / "windows_key.csv").merge(rd(L / "coded_batch4_windows_EM.csv"), on="clip_id")
    wv = {v: g for v, g in a[a.video_id.isin(set(wk.video_id))].groupby("video_id")}
    wk = pd.concat([wk, pd.DataFrame([clip_features(wv.get(r.video_id, empty), None, r.st, r.st + 10) for r in wk.itertuples()], index=wk.index)], axis=1)
    wk = wk.merge(rec[REC], left_on="video_id", right_index=True, how="left")
    auc_table(wk, wk.other_child_in_clip.str.strip().replace("", "NO") != "NO", REC + LOC, "40 ten-second windows, YES or UNSURE")

    print("\n== 3. Do they separate right from wrong among the words the judge accepts? (AUC for 'not a target-child word') ==")
    for name, d in [("12-18 months, accepted, all homes", b[b.u18 & b.g]), ("12-18 months, accepted, multi-child homes", b[b.u18 & b.g & b.multi]),
                    ("12-18 months, accepted, single-child homes", b[b.u18 & b.g & ~b.multi]),
                    ("18+ months, accepted, all homes", b[~b.u18 & b.g]), ("18+ months, accepted, multi-child homes", b[~b.u18 & b.g & b.multi])]:
        auc_table(d, ~d.y, FE + ["multi"], f"{name} (true {d.y.mean():.0%}, children {d.child_id.nunique()})")
    print("\ntrue target-child words by third of each signal (low = least sign of a second child):")
    for name, d in [("12-18 accepted, all homes", b[b.u18 & b.g]), ("12-18 accepted, multi-child homes", b[b.u18 & b.g & b.multi]), ("18+ accepted, multi-child homes", b[~b.u18 & b.g & b.multi])]:
        print(f"  {name}:")
        for f in ["och_share", "second_cl_share", "heard_other_share", "och_share_60", "cl_och_share", "composite"]:
            print(f"     {f}: {thirds(d, f)}")
    d = b[b.u18 & b.g]
    for f, cut in [("och_share", 0.05), ("och_share", 0.10), ("och_share_60", 0.0), ("och_share_60", 0.10)]:
        lo = d[d[f].fillna(1) <= cut]
        print(f"  12-18 accepted, keep clips with {f} <= {cut}: keeps {len(lo)}/{len(d)} ({lo.child_id.nunique()} children; {int(lo.multi.sum())} clips from multi-child homes), true {lo.y.mean():.0%}; "
              f"dropped ones true {d.drop(lo.index).y.mean():.0%}")

    print("\n== 4. How much would a recording-level rule keep? (random child-labelled words in the batch 4 pool) ==")
    it = pd.read_csv(L / "batch4" / "items.csv", keep_default_na=False).merge(pd.read_csv(L / "batch4" / "argon.csv", keep_default_na=False)[["item", "conf"]], on="item")
    it = it.merge(rec[REC], left_on="video_id", right_index=True, how="left")
    it["acc"] = pd.to_numeric(it.conf, errors="coerce") >= 50
    print("pool by sample and home (words):", it.groupby(["pool", "home"]).size().to_dict())
    for (p, h), g in it[it.acc].groupby(["pool", "home"]):
        print(f"  {p}, {h}: accepted words {len(g)}, children {g.child_id.nunique()}; recording other-child share (25/50/75th) {np.round(np.nanpercentile(g.och_share, [25, 50, 75]), 2).tolist()}; "
              f"in recordings with share <= 0.05: {np.mean(g.och_share <= 0.05):.0%}, <= 0.10: {np.mean(g.och_share <= 0.10):.0%}, <= 0.20: {np.mean(g.och_share <= 0.20):.0%}")
    r1 = it.drop_duplicates("video_id")
    auc_table(r1, r1.home == "multi", REC, "recordings in the pool: does each signal tell multi-child from single-child homes")


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    main()
