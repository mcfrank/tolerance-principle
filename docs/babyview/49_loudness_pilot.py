"""Pilot: is the camera wearer's speech louder than a sibling's, and does that flag wrong words?

Run on ccn2. Audio is decoded and measured locally; only aggregates are printed.

The wearer's mouth is centimetres from the microphone and another child's is not, so a word
from the wearer should be loud relative to the rest of the recording. For every human-coded
word clip (batches 1, 2 and 4, first coder) this measures the word's level in the source
recording and expresses it against that recording's own speech: its noise floor, its adult
words, its child-labelled words. Truth is who the coder heard.

Level features (dB; "peak" = loudest 60 ms within 0.1 s of the word, robust to timing error):
  lev        mean level over the word's interval
  snr        peak above the recording's noise floor (10th percentile of 20 ms frames)
  rel_adult  peak minus the median peak of the recording's adult-labelled words
  rel_kchi   peak minus the median peak of its key-child-labelled words
  pct_all    share of the recording's words that are quieter (by peak)
  pct_child  share of its child-voiced words that are quieter

Usage: python 49_loudness_pilot.py --work /data2/mcfrank/tp_babyview [--jobs 16]
"""

import argparse
import importlib
import os
import subprocess
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

S = importlib.import_module("37_second_coder")

ALL = "/ccn2b/dataset/babyview/2026.2/outputs/merged_transcripts_parsed.csv"
INDEX = "/ccn2b/dataset/babyview/2026.2/outputs/release_index.tsv"
LAYER = "/ccn2b/dataset/babyview/2026.2/outputs/annotations/child_speech/child_speech_2026.2.parquet"
SR, FRAME = 16000, 320
FR = FRAME / SR
FEATS = ["lev", "snr", "rel_adult", "rel_kchi", "pct_all", "pct_child"]


def decode(path):
    p = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    return np.frombuffer(p.stdout, dtype=np.float32)


def energy(x):
    m = len(x) // FRAME
    return (x[:m * FRAME].astype(np.float64).reshape(m, FRAME) ** 2).mean(axis=1)


def db(e):
    return 10 * np.log10(np.maximum(e, 1e-10))


def levels(e, s, t, pad=0.1):
    """Mean level over each interval s..t (seconds) and the loudest 60 ms within pad of it, in dB."""
    n, s, t = len(e), np.asarray(s, float), np.asarray(t, float)
    c = np.concatenate([[0.0], np.cumsum(e)])
    sm = np.convolve(e, np.ones(3) / 3, mode="same")
    i = np.clip(np.floor(s / FR + 1e-6).astype(int), 0, n - 1)
    j = np.clip(np.ceil(t / FR - 1e-6).astype(int), i + 1, n)
    i2 = np.clip(np.floor((s - pad) / FR + 1e-6).astype(int), 0, n - 1)
    j2 = np.clip(np.ceil((t + pad) / FR - 1e-6).astype(int), i2 + 1, n)
    return db((c[j] - c[i]) / (j - i)), db(np.array([sm[a:b].max() for a, b in zip(i2, j2)]))


def measure(e, ws, wt, spk, clips):
    """Level features for each clip (key, t0, t1) against the recording's own words."""
    floor = np.percentile(db(e), 10)
    wp = levels(e, ws, wt)[1]
    adult, kchi, och = np.isin(spk, ["FEM", "MAL"]), spk == "KCHI", spk == "OCH"
    med = lambda m: np.median(wp[m]) if m.sum() >= 5 else np.nan
    child = wp[kchi | och]
    out = []
    for key, t0, t1 in clips:
        m, p = (v[0] for v in levels(e, [t0], [t1]))
        out.append(dict(key=key, lev=m, snr=p - floor, rel_adult=p - med(adult), rel_kchi=p - med(kchi), pct_all=np.mean(wp < p),
                        pct_child=np.mean(child < p) if len(child) >= 5 else np.nan, kchi_minus_och=med(kchi) - med(och), kchi_minus_adult=med(kchi) - med(adult)))
    return out


def work(job):
    path, ws, wt, spk, clips = job
    x = decode(path) if os.path.exists(path) else np.zeros(0, np.float32)
    if len(x) < SR:
        return [dict(key=k) for k, _, _ in clips]
    return measure(energy(x), ws, wt, spk, clips)


def auc(y, x):
    y, x = np.asarray(y, bool), np.asarray(x, float)
    ok = ~np.isnan(x)
    return S.auc(y[ok], x[ok])


def auc_ci(y, x, rng, n=1000):
    y, x = np.asarray(y, bool), np.asarray(x, float)
    b = [auc(y[i], x[i]) for i in (rng.integers(0, len(y), len(y)) for _ in range(n))]
    return np.nanpercentile(b, [2.5, 97.5])


def auc_line(d, y, label, rng, feats=FEATS):
    lo, hi = auc_ci(y, d[feats[1]], rng)
    print(f"  {label}: n {len(d)} ({int(np.sum(y))} vs {int(np.sum(~np.asarray(y, bool)))}) | " + "; ".join(f"{f} {auc(y, d[f]):.2f}" for f in feats) + f" | {feats[1]} 95% interval [{lo:.2f}, {hi:.2f}]")


def thirds(d, f):
    q = pd.qcut(d[f].fillna(d[f].median()).rank(method="first"), 3, labels=["quiet", "mid", "loud"])
    return {str(k): f"{int(g.y.sum())}/{len(g)} ({g.y.mean():.0%})" for k, g in d.groupby(q, observed=True)}


def selftest():
    e = np.full(500, 1e-4)
    e[100:110] = 1e-2
    m, p = levels(e, [2.0, 5.0, 1.9], [2.2, 5.2, 1.98])
    assert np.allclose(m[:2], [-20, -40]) and np.allclose(p[:2], [-20, -40]) and np.isclose(m[2], -40) and np.isclose(p[2], -20)
    assert np.allclose(energy(np.full(FRAME * 2 + 5, 0.1, np.float32)), [0.01, 0.01])
    ws, wt = np.arange(0, 9.0, 0.5), np.arange(0, 9.0, 0.5) + 0.2
    spk = np.array(["FEM"] * 9 + ["KCHI"] * 9)
    r = measure(e, ws, wt, spk, [("a", 2.0, 2.2), ("b", 7.0, 7.2)])
    assert np.isclose(r[0]["snr"], 20) and np.isclose(r[1]["snr"], 0) and np.isclose(r[0]["rel_adult"], 20) and r[0]["pct_all"] == 17 / 18 and np.isnan(r[0]["kchi_minus_och"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=16)
    a = ap.parse_args()
    W, L = a.work, a.work / "listening"
    selftest()
    rng = np.random.default_rng(1)
    rd = lambda f: pd.read_csv(f, keep_default_na=False, dtype=str)

    k4 = pd.read_csv(L / "batch4" / "key.csv").rename(columns={"on": "t0", "off": "t1"})
    k1 = pd.read_csv(L / "key.csv").rename(columns={"token_start_time": "t0", "token_end_time": "t1"})
    k2 = pd.read_csv(L / "batch2" / "key.csv").rename(columns={"token_start_time": "t0", "token_end_time": "t1"})
    parts = [S.code(rd(L / f"coded_batch{n}_EM.csv")).merge(k.assign(clip_id=k.clip_id.astype(str))[["clip_id", "video_id", "t0", "t1", "stratum"] + (["token_id"] if n == 4 else [])], on="clip_id", validate="one_to_one").assign(batch=n)
             for n, k in [(1, k1), (2, k2), (4, k4)]]
    b = pd.concat(parts, ignore_index=True)
    b["key"] = b.batch.astype(str) + ":" + b.clip_id.astype(str)
    lst = pd.read_csv(W / "p2" / "list.tsv", sep="\t")
    b = b.merge(lst, on="video_id", how="left")
    idx = pd.read_csv(INDEX, sep="\t", dtype=str)[["video_id", "subject_id"]]
    b = b.merge(idx, on="video_id", how="left")
    home = k4.merge(idx, on="video_id").groupby("subject_id").home.agg(lambda s: s.mode().iloc[0])
    b["home"] = b.subject_id.map(home).fillna("unknown")
    b["young"] = b.age_month < 18
    print(f"coded clips {len(b)} (by batch {b.batch.value_counts().sort_index().to_dict()}), recordings {b.video_id.nunique()}, children {b.subject_id.nunique()}; audio listed for {int(b.mp3.notna().sum())}; home {b.home.value_counts().to_dict()}")

    vids = set(b.video_id)
    t = pd.concat(c[c.video_id.isin(vids)] for c in pd.read_csv(ALL, usecols=["video_id", "token_id", "token_start_time", "token_end_time", "speaker", "spacy_is_alpha"],
                                                               dtype={"video_id": str}, chunksize=2_000_000, low_memory=False))
    t = t[(t.spacy_is_alpha.astype(str).str.lower() == "true") & t.token_start_time.notna() & t.token_end_time.notna()]
    tv = {v: g for v, g in t.groupby("video_id")}
    jobs = [(g.mp3.iloc[0], tv[v].token_start_time.to_numpy(), tv[v].token_end_time.to_numpy(), tv[v].speaker.fillna("unknown").to_numpy(), list(zip(g.key, g.t0, g.t1)))
            for v, g in b[b.mp3.notna()].groupby("video_id") if v in tv]
    with Pool(a.jobs) as pool:
        f = pd.DataFrame([r for rs in pool.imap_unordered(work, jobs, chunksize=4) for r in rs])
    b = b.merge(f, on="key", how="left")
    out = L / "loudness_clips.csv"
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    b[["key", "batch", "stratum", "home", "young", "grp", "y"] + FEATS + ["kchi_minus_och", "kchi_minus_adult"]].to_csv(os.fdopen(fd, "w"), index=False)
    print(f"measured {int(b.snr.notna().sum())} of {len(b)} clips ({b[b.snr.notna()].video_id.nunique()} recordings)")
    b = b[b.snr.notna()].copy()

    print("\n== 1. Without any human code: are key-child-labelled words louder than other-child-labelled and adult words? (dB, per recording) ==")
    r = b.drop_duplicates("video_id")
    q = lambda s: np.round(np.nanpercentile(s, [25, 50, 75]), 1).tolist()
    for h, g in r.groupby("home"):
        print(f"  {h}: recordings {len(g)}; key child minus adult (25/50/75th) {q(g.kchi_minus_adult)}; key child minus other child {q(g.kchi_minus_och)} (n {int(g.kchi_minus_och.notna().sum())})")

    print("\n== 2. Level by who the coder heard (medians) ==")
    print(b.groupby("grp")[FEATS].median().round(2).assign(n=b.groupby("grp").size()).to_string())
    print("  target child, by speech type:", {k: f"n {len(g)}, snr {g.snr.median():.1f}, rel_adult {g.rel_adult.median():.1f}" for k, g in b[b.tc].groupby(b.speech_type.str.strip())})

    print("\n== 3. Does level tell the target child from another child? (AUC; 1 = target always louder) ==")
    ch = b[b.grp.isin(["target child", "other child"])]
    cu = b[b.grp.isin(["target child", "other child", "child, unsure which"])]
    for name, d in [("target vs other child, all", ch), ("multi-child homes", ch[ch.home == "multi"]), ("under 18 months", ch[ch.young]), ("18 months and over", ch[~ch.young]),
                    ("batch 1", ch[ch.batch == 1]), ("batch 4", ch[ch.batch == 4]), ("target vs other or unplaced child, all", cu), ("same, under 18 months", cu[cu.young])]:
        auc_line(d, d.tc, name, rng)
    ad = b[b.grp.isin(["target child", "adult"])]
    auc_line(ad, ad.tc, "target child vs adult, all", rng)
    oc = ch[ch.home == "multi"].subject_id
    print("  other-child clips per child (sorted):", sorted(ch[~ch.tc].groupby("subject_id").size().tolist(), reverse=True), "| children in multi-child homes with child clips:", oc.nunique())
    per = [(auc(g.tc, g.snr), len(g), int((~g.tc).sum())) for _, g in ch.groupby("subject_id") if (~g.tc).sum() >= 3 and g.tc.sum() >= 3]
    print("  within child (3+ clips of each): snr AUC, clips, other-child clips:", [(round(x, 2), n, m) for x, n, m in per])

    print("\n== 4. Batch 4, words the judge accepts ==")
    lay = pd.read_parquet(LAYER, columns=["video_id", "token_id", "accept"], filters=[("video_id", "in", sorted(set(k4.video_id)))])
    b4 = b[b.batch == 4].merge(lay, on=["video_id", "token_id"], how="left")
    b4 = b4[b4.accept.fillna(False).astype(bool)]
    b4["u18"] = b4.stratum == "under18_accepted"
    oc_share = t.assign(o=t.speaker.eq("OCH"), c=t.speaker.isin(["KCHI", "OCH"])).groupby("video_id")[["o", "c"]].sum()
    b4["och_share"] = b4.video_id.map(oc_share.o / oc_share.c.where(oc_share.c > 0))
    b4["quiet_and_sibling"] = (b4.och_share.rank(pct=True) + (-b4.snr).rank(pct=True)) / 2
    for name, d in [("12-18 months, all homes", b4[b4.u18]), ("12-18 months, multi-child homes", b4[b4.u18 & (b4.home == "multi")]), ("12-18 months, single-child homes", b4[b4.u18 & (b4.home == "single")]),
                    ("18+ months, all homes", b4[~b4.u18]), ("18+ months, multi-child homes", b4[~b4.u18 & (b4.home == "multi")])]:
        print(f"  {name}: accepted {len(d)}, true {d.y.mean():.0%}; the wrong ones: {d[~d.y].grp.value_counts().to_dict()}")
        print("     AUC for 'wrong', quieter = more suspect: " + "; ".join(f"{f} {auc(~d.y, -d[f]):.2f}" for f in FEATS) + f"; recording other-child share {auc(~d.y, d.och_share):.2f}; both {auc(~d.y, d.quiet_and_sibling):.2f}")
        sp = d[d.grp.isin(["target child", "other child", "child, unsure which"])]
        if (~sp.tc).sum() >= 3:
            print("     AUC for 'not the target child' among child clips: " + "; ".join(f"{f} {auc(~sp.tc, -sp[f]):.2f}" for f in FEATS) + f" (n {len(sp)}, {int((~sp.tc).sum())} not target)")
        print(f"     true by third of snr: {thirds(d, 'snr')}; by third of rel_adult: {thirds(d, 'rel_adult')}")


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    main()
