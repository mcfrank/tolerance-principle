"""Per-recording word counts by speaker label, BabyView 2026.2, for the input paper.

Drafted with Claude Fable 5.2; not yet reviewed by a human.

One row per recording of the children who have a CDI (the vocab-correct v4 set, same
pseudonyms), whether or not the recording has a transcript.

Run on ccn2. Reads the release transcript table, the judged hand-off table (judge score and
heard speaker for child-labelled words), the release index, the registry snapshot shipped
with the release, and vocab-correct's pseudonym key. Writes recordings.csv to --out, a
private folder. The file has no recording ids, dates, start times, file names or subject
numbers; recordings are numbered in random order within child.

Counting rule (every count column): spaCy is_alpha and ASR score >= --min-score.
  n_fem, n_mal, n_och, n_unknown, n_kchi   words by voice-type label
  n_kchi_accepted   child-labelled, judge score >= 50
  n_kchi_adult      child-labelled, judge score < 50, judge heard a woman or a man
  n_kchi_unjudged   child-labelled, no judge score
Age is registry recording date minus registry birth date (rounded to the 1st or 15th), in
months of 30.4375 days. Neither date is written.

--adult-check prints what the 40 coded ten-second windows of batch 4 say about
adult-labelled words that were really the target child's (aggregates only).

Usage
  python 51_recording_export.py --out /data2/mcfrank/tp_babyview/rec_export [--adult-check]
"""

import argparse
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

REL = Path("/ccn2b/dataset/babyview/2026.2/outputs")
WORK = Path("/data2/mcfrank/tp_babyview")
HANDOFF = WORK / "judge/full_2026_2/handoff_vocab/tokens_2026.2_judged.csv"
VC = Path("/data2/mcfrank/vocab_correct/v4")
DAYS_PER_MONTH = 30.4375
LABELS = {"FEM": "n_fem", "MAL": "n_mal", "OCH": "n_och", "unknown": "n_unknown", "KCHI": "n_kchi"}
COUNTS = list(LABELS.values()) + ["n_kchi_accepted", "n_kchi_adult", "n_kchi_unjudged"]
BANDS = ["18-22", "22-26", "26-30", "30-99"]


def count_words(t, min_score=0.3, accept=50):
    """Counts per recording. t: video_id, speaker, alpha (bool), score, kchi_score, kchi_heard.

    A word counts if it is alphabetic and its ASR score is at least min_score. A missing
    speaker label counts as "unknown"; a missing judge score means unjudged.
    """
    t = t[t.alpha & (t.score >= min_score)]
    sp = t.speaker.fillna("unknown")
    k = sp == "KCHI"
    cols = {v: sp == lab for lab, v in LABELS.items()}
    cols["n_kchi_accepted"] = k & (t.kchi_score >= accept)
    cols["n_kchi_adult"] = k & (t.kchi_score < accept) & t.kchi_heard.isin(["ADULT_F", "ADULT_M"])
    cols["n_kchi_unjudged"] = k & t.kchi_score.isna()
    return pd.DataFrame(cols)[COUNTS].groupby(t.video_id).sum().astype(int)


def age_months(rec_day, birth_day):
    """Age in months (30.4375 days), one decimal."""
    return ((rec_day - birth_day).dt.days / DAYS_PER_MONTH).round(1)


def running_numbers(child, rng):
    """1..n within each child, in random order."""
    r = pd.Series(rng.random(len(child)), index=child.index)
    return r.groupby(child).rank(method="first").astype(int)


def day(s):
    return pd.to_datetime(s, errors="coerce", utc=True).dt.tz_localize(None).dt.normalize()


def selftest():
    t = pd.DataFrame(dict(
        video_id=["a"] * 9 + ["b"],
        speaker=["FEM", "FEM", "MAL", "KCHI", "KCHI", "KCHI", "KCHI", "OCH", None, "KCHI"],
        alpha=[True, False, True, True, True, True, True, True, True, True],
        score=[0.3, 0.9, 0.29, 0.5, 0.5, 0.5, 0.5, 1.0, 0.4, 0.1],
        kchi_score=[np.nan, np.nan, np.nan, 50, 49, 10, np.nan, np.nan, np.nan, 99],
        kchi_heard=[None, None, None, "TARGET_CHILD", "ADULT_F", "OTHER_CHILD", None, None, None, "TARGET_CHILD"]))
    c = count_words(t)
    assert list(c.index) == ["a"], "a recording whose words all fail the filter has no row"
    assert c.loc["a"].to_dict() == dict(n_fem=1, n_mal=0, n_och=1, n_unknown=1, n_kchi=4,
                                        n_kchi_accepted=1, n_kchi_adult=1, n_kchi_unjudged=1)
    assert count_words(t, min_score=0).loc["b", "n_kchi_accepted"] == 1
    a = age_months(pd.Series(pd.to_datetime(["2020-03-01", "2021-01-01"])), pd.Series(pd.to_datetime(["2020-01-01", "2020-01-01"])))
    assert a.tolist() == [2.0, 12.0]
    n = running_numbers(pd.Series(["x", "y", "x", "x"]), np.random.default_rng(1))
    assert sorted(n[[0, 2, 3]]) == [1, 2, 3] and n[1] == 1
    assert day(pd.Series(["2024-05-06T00:00:00.000Z", "2024-05-06"])).nunique() == 1
    print("selftest ok")


def export(a):
    rng = np.random.default_rng(a.seed)
    key = pd.read_csv(VC / "id_key.csv")
    kids = set(pd.read_csv(VC / "export" / "cdi_items.csv", usecols=["child_id"]).child_id)
    key = key[key.child_id.isin(kids)]
    assert len(key) == len(kids) == key.child_id.nunique()
    pseud = dict(zip(key.subject_num.astype(int), key.child_id))

    idx = pd.read_csv(REL / "release_index.tsv", sep="\t", dtype=str)
    idx["subject_num"] = idx.subject_id.str.lstrip("S").astype(int)
    prefix_ok = (idx.video_id.str.split("_", n=1).str[0] == idx.subject_id).mean()
    at = pd.read_csv(REL / "videos_airtable_2026-12-07.csv", dtype=str).drop_duplicates("unique_video_id")
    at = at[at.unique_video_id.isin(idx.rec_id)].copy()
    at["subject_num"] = at.subject_id.str.lstrip("S").astype(int)
    at["birth"] = day(at.date_birth_rounded)
    r = idx[idx.subject_num.isin(pseud)].merge(at, left_on="rec_id", right_on="unique_video_id", how="left", suffixes=("", "_reg"))
    assert r.unique_video_id.notna().all() and not r.video_id.duplicated().any()
    births = r.groupby("subject_num").birth.agg(["nunique", "first"])
    assert (births["nunique"] == 1).all() and len(births) == len(pseud), "one registry birth date per child"
    print(f"== Recordings ==\nchildren {len(pseud)}; recordings in the 2026.2 index {len(r):,}; index subject equals the recording-id prefix for {prefix_ok:.2%} of all recordings; "
          f"registry subject differs from the index subject for {int((r.subject_num != r.subject_num_reg).sum())} of these (their rows carry the index subject's birth date)")

    r["child_id"] = r.subject_num.map(pseud)
    r["age_months"] = age_months(day(r.date), r.subject_num.map(births["first"]))
    r["minutes"] = (pd.to_numeric(r.duration_sec) / 60).round(2)
    r["percent_english"] = (pd.to_numeric(r.percent_english) * 100).round(1)
    r["part"] = np.where(r.release.fillna("").str.contains("2026.1", regex=False), "2026.1", "new")
    r["date_inferred"] = (r.date_is_inferred.astype(str).str.lower() == "true").astype(int)
    vid_day = pd.to_datetime(r.video_id.str.split("_", expand=True)[1], errors="coerce")
    dd = (vid_day - day(r.date)).dt.days
    print(f"registry date vs the date in the recording id: equal {int((dd == 0).sum()):,}, differ {int((dd.abs() > 0).sum())} (by {sorted(dd[dd.abs() > 0].astype(int).tolist())} days), id has no date {int(dd.isna().sum())}")
    assert r.percent_english.notna().all()
    print(f"registry has no date (age left blank) for {int(r.age_months.isna().sum())} recordings and no duration (minutes left blank) for {int(r.minutes.isna().sum())}")

    print("\n== Words ==")
    vids = set(r.video_id)
    t = pd.read_csv(REL / "merged_transcripts_parsed.csv", usecols=["video_id", "token_id", "speaker", "score", "spacy_is_alpha"], dtype=str)
    n_all = len(t)
    t = t[t.video_id.isin(vids)]
    assert set(t.speaker.dropna()) <= set(LABELS), "unexpected speaker label"
    h = pd.read_csv(HANDOFF, usecols=["video_id", "token_id", "speaker", "part", "kchi_score", "kchi_heard"], dtype=str)
    h = h[h.video_id.isin(vids)]
    t = t.merge(h, on=["video_id", "token_id"], how="left", suffixes=("", "_h"), indicator=True)
    both = t._merge == "both"
    assert (t.speaker[both] == t.speaker_h[both]).all(), "hand-off and release labels differ"
    assert both.sum() == len(h), "hand-off rows missing from the release table"
    hp = h.drop_duplicates("video_id").set_index("video_id").part
    assert (r.set_index("video_id").part.reindex(hp.index) == hp).all(), "part from the registry differs from the hand-off table"
    no_h = t[~both]
    print(f"release transcript rows {n_all:,}; for these children {len(t):,} in {t.video_id.nunique():,} recordings; in the hand-off table {int(both.sum()):,}; "
          f"not in it {len(no_h):,} rows in {no_h.video_id.nunique()} recordings ({int(no_h.video_id.isin(set(h.video_id)).sum())} rows in recordings the hand-off does cover)")
    t["alpha"] = t.spacy_is_alpha.astype(str).str.lower() == "true"
    t["score"] = pd.to_numeric(t.score, errors="coerce")
    t["kchi_score"] = pd.to_numeric(t.kchi_score, errors="coerce")
    keep = t.alpha & (t.score >= a.min_score)
    print(f"alphabetic {t.alpha.mean():.1%}; ASR score >= {a.min_score}: {(t.score >= a.min_score).mean():.1%}; counted {keep.mean():.1%}; "
          f"counted, by label: {(t[keep].speaker.value_counts() / t.speaker.value_counts()).round(3).to_dict()}")
    c = count_words(t, a.min_score)
    r["has_transcript"] = r.video_id.isin(set(t.video_id)).astype(int)
    r = r.merge(c, left_on="video_id", right_index=True, how="left")
    r[COUNTS] = r[COUNTS].fillna(0).astype(int)
    assert r[COUNTS].sum().to_dict() == c.sum().to_dict()
    assert (r.n_kchi >= r.n_kchi_accepted + r.n_kchi_adult + r.n_kchi_unjudged).all()

    r["rec"] = running_numbers(r.child_id, rng)
    out = r.sort_values(["child_id", "rec"])[["child_id", "rec", "age_months", "minutes", "percent_english", "part", "date_inferred", "has_transcript"] + COUNTS]
    os.umask(0o077)
    a.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out / "recordings.csv", index=False)

    hrs = out.minutes.sum() / 60
    adult = out.n_fem + out.n_mal
    en = out[out.percent_english >= 80]
    s = dict(
        rows=len(out), children=int(out.child_id.nunique()), hours=round(float(hrs), 1),
        recordings_per_child_quartiles=out.groupby("child_id").size().quantile([0, .25, .5, .75, 1]).astype(int).tolist(),
        part=out.part.value_counts().to_dict(), has_transcript=int(out.has_transcript.sum()),
        date_inferred=int(out.date_inferred.sum()),
        no_adult_words=int((adult == 0).sum()), no_judge_for_any_child_word=int(((out.n_kchi > 0) & (out.n_kchi == out.n_kchi_unjudged)).sum()),
        age_months_quantiles=out.age_months.quantile([0, .25, .5, .75, 1]).round(1).tolist(),
        minutes_quantiles=out.minutes.quantile([0, .25, .5, .75, 1]).round(2).tolist(),
        percent_english_80_plus=dict(children=int(en.child_id.nunique()), recordings=len(en), hours=round(float(en.minutes.sum() / 60), 1)),
        totals={k: int(v) for k, v in out[COUNTS].sum().items()},
        adult_words_per_hour=dict(all=round(float(adult.sum() / hrs)), percent_english_80_plus=round(float((en.n_fem + en.n_mal).sum() / (en.minutes.sum() / 60)))),
        kchi_shares=dict(accepted=round(float(out.n_kchi_accepted.sum() / out.n_kchi.sum()), 3), heard_adult=round(float(out.n_kchi_adult.sum() / out.n_kchi.sum()), 3),
                         unjudged=round(float(out.n_kchi_unjudged.sum() / out.n_kchi.sum()), 3)),
        min_score=a.min_score, seed=a.seed)
    json.dump(s, open(a.out / "summary.json", "w"), indent=1)
    print("\n== Written ==\n" + json.dumps(s, indent=1))
    print("columns", list(out.columns))


def adult_check(a):
    """Adult-labelled words in the 40 coded windows of batch 4: how many did the coder tick as the target child's?"""
    L = WORK / "listening"
    wk = pd.read_csv(L / "batch4" / "windows_key.csv")
    rd = lambda p: pd.read_csv(p, dtype=str, keep_default_na=False)
    ws = rd(L / "batch4" / "windows_sheet.csv")[["clip_id", "asr_words"]]
    we = rd(L / "coded_batch4_windows_EM.csv")
    vids = set(wk.video_id)
    tok = pd.read_csv(REL / "merged_transcripts_parsed.csv", usecols=["video_id", "token_id", "token", "token_start_time", "token_end_time", "spacy_is_alpha", "speaker", "score"],
                      dtype={"video_id": str, "token": str}, low_memory=False)
    tok = tok[tok.video_id.isin(vids)].drop_duplicates(["video_id", "token_id"])
    for c in ["token_start_time", "token_end_time", "score"]:
        tok[c] = pd.to_numeric(tok[c], errors="coerce")
    tok = tok.dropna(subset=["token_start_time"])
    tok = tok[tok.spacy_is_alpha.astype(str).str.lower() == "true"]
    rows, same = [], 0
    for r in wk.merge(ws, on="clip_id").merge(we, on="clip_id").itertuples():
        t = tok[tok.video_id == r.video_id]
        mid = (t.token_start_time + t.token_end_time) / 2
        t = t[(mid >= r.st) & (mid < r.st + 10)].sort_values("token_start_time")
        same += " ".join(f"{i}:{x}" for i, x in enumerate(t.token.str.lower().str.strip(" .,!?\"'"), 1)) == r.asr_words
        chi = {int(x) for x in r.chi_words.replace(";", ",").split(",") if x.strip()}
        rows.append(t.assign(clip_id=r.clip_id, chi=np.isin(np.arange(1, len(t) + 1), list(chi)))[["clip_id", "speaker", "score", "chi"]])
    T = pd.concat(rows).merge(wk[["clip_id", "band", "kind", "frame_n", "child_id"]], on="clip_id")
    T["w"] = T.frame_n / T.groupby(["band", "kind"]).clip_id.transform("nunique")
    print(f"\n== Adult-labelled words in the coded windows (18+ months) ==\nword lists rebuilt identically from the 2026.2 table for {same} of {len(wk)} windows; listed words {len(T)}")
    for nm, d in [("all listed words", T), (f"ASR score >= {a.min_score}", T[T.score >= a.min_score])]:
        ad = d[d.speaker.isin(["FEM", "MAL"])]
        print(f"{nm}: adult-labelled {len(ad)} in {ad.clip_id.nunique()} windows, {ad.child_id.nunique()} children; ticked as the target child's {int(ad.chi.sum())} "
              f"({ad.chi.mean():.1%}); weighted to all windows {(ad.chi * ad.w).sum() / ad.w.sum():.1%}; by label {ad.groupby('speaker').chi.agg(['size', 'sum']).to_dict('index')}")
        print("  by age band (adult-labelled, ticked):", {b: [len(g), int(g.chi.sum())] for b, g in ad.groupby("band")},
              "| windows holding the ticked ones:", ad[ad.chi].clip_id.nunique(), "children:", ad[ad.chi].child_id.nunique())
    import importlib.util
    spec = importlib.util.spec_from_file_location("S", WORK / "37_second_coder.py")
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    b1 = S.code(rd(L / "coded_batch1_EM.csv")).merge(pd.read_csv(L / "key.csv", dtype=str)[["clip_id", "stratum"]], on="clip_id")
    f = b1[b1.stratum == "F_fem"]
    print(f"batch 1 adult controls (woman-labelled, support >= 0.9): {len(f)} clips, coded as the target child {int(f.tc.sum())}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--min-score", type=float, default=0.3)
    ap.add_argument("--seed", type=int, default=20261215)
    ap.add_argument("--adult-check", action="store_true")
    a = ap.parse_args()
    selftest()
    export(a)
    if a.adult_check:
        adult_check(a)
