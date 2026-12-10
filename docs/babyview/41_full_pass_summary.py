"""Full judge pass over 2026.2: checks, aggregate summary, and private hand-off tables.

Runs on ccn2. Prints aggregates only (no ids, no words). Writes, all private:
  judge/full_2026_2/summary.json                       the numbers printed here
  judge/full_2026_2/handoff_vocab/tokens_2026.2_judged.csv   every transcript token + judge columns
  judge/full_2026_2/handoff_vocab/kchi_by_child_month.csv    counts by child and month of age
"""
import json
import os

import numpy as np
import pandas as pd

T = "/data2/mcfrank/tp_babyview/judge"
W = f"{T}/full_2026_2"
INDEX = "/ccn2b/dataset/babyview/2026.2/outputs/release_index.tsv"
TABLES = {
    "2026.1": "/data2/tanawm/bv2026.1/relabel/fixed/merged_transcripts_parsed_2026.1.csv",
    "new": "/data2/tanawm/bv2026.2/transcription/fixed/merged_transcripts_parsed.csv",
}
SPEAKERS = ["TARGET_CHILD", "OTHER_CHILD", "ADULT_F", "ADULT_M", "MEDIA", "NONE", "UNCLEAR"]
BANDS = [(-1, 12, "<12"), (12, 18, "12-18"), (18, 22, "18-22"), (22, 26, "22-26"), (26, 30, "26-30"), (30, 999, "30+")]
KEY = ["video_id", "token_id"]
out = {}


def band(age):
    for lo, hi, name in BANDS:
        if lo <= age < hi:
            return name
    return "no age"


def pct(x):
    return round(100 * float(x), 1)


# ---- load and check -------------------------------------------------------------------
parts = []
for part in TABLES:
    d = pd.read_parquet(f"{W}/argon_k8_{part}.parquet")
    f = pd.read_csv(f"{W}/frame_{part}.csv.gz", usecols=KEY)
    assert len(d) == len(f) and not d.duplicated(KEY).any()
    assert len(d.merge(f, on=KEY)) == len(d), "parquet and frame hold different words"
    d["part"] = part
    parts.append(d)
j = pd.concat(parts, ignore_index=True)
assert not j.duplicated(KEY).any()
j["judged"] = j.target_child_said.notna()
s = j.target_child_said[j.judged]
assert s.between(0, 100).all()
j["acc"] = j.target_child_said >= 50
assert (j.accept[j.judged].astype(bool) == j.acc[j.judged]).all()
assert set(j.speaker.dropna()) <= set(SPEAKERS) and set(j.said.dropna()) <= {"YES", "NO", "UNCLEAR"}

ages = pd.read_csv(f"{T}/frame_2026_2.csv.gz", usecols=["video_id", "age"]).drop_duplicates("video_id")
subj = pd.read_csv(INDEX, sep="\t", dtype=str)[["video_id", "subject_id"]]
j = j.merge(ages, on="video_id", how="left").merge(subj, on="video_id", how="left")
assert j.subject_id.notna().all()
j["band"] = j.age.fillna(-99).map(lambda a: band(a) if a > -99 else "no age")

usage = {p: json.load(open(f"{W}/usage_argon_k8_{p}.json")) for p in TABLES}
out["checks"] = {
    "words_in_frame": len(j), "words_judged": int(j.judged.sum()), "words_unjudged": int((~j.judged).sum()),
    "recordings": int(j.video_id.nunique()), "children": int(j.subject_id.nunique()),
    "words_without_age": int(j.age.isna().sum()),
    "calls": sum(u["calls"] for u in usage.values()), "failed_calls": sum(u["failed_calls"] for u in usage.values()),
    "usd": round(sum(u["usd"] for u in usage.values()), 2),
    "usd_by_part": {p: u["usd"] for p, u in usage.items()},
}
print("CHECKS", json.dumps(out["checks"]))

J = j[j.judged].copy()

# ---- headline: accepted share ---------------------------------------------------------
def row(d):
    sc = d.target_child_said
    return {"n": len(d), "accepted_pct": pct(d.acc.mean()), "score_le20_pct": pct((sc <= 20).mean()),
            "score_21_79_pct": pct(sc.between(21, 79).mean()), "score_ge80_pct": pct((sc >= 80).mean()),
            "children": int(d.subject_id.nunique())}


out["overall"] = row(J)
out["by_part"] = {p: row(d) for p, d in J.groupby("part")}
out["by_band"] = {b: row(J[J.band == b]) for *_, b in BANDS}
out["by_band_part"] = {f"{b} | {p}": row(d) for (b, p), d in J.groupby(["band", "part"]) if b != "no age"}
out["age12plus"] = row(J[J.age >= 12])
out["age18plus"] = row(J[J.age >= 18])
print("\nACCEPTED SHARE")
for k in ["overall", "age12plus", "age18plus"]:
    print(f"  {k:10s}", out[k])
for k in ["by_part", "by_band", "by_band_part"]:
    for kk, v in out[k].items():
        print(f"  {kk:16s}", v)

# ---- what the judge heard: the three problems -----------------------------------------
def problem(d):
    """One class per word. Accepted words are 'ok'; a rejected word is classed by the heard speaker."""
    sp = d.speaker.fillna("UNCLEAR")
    c = pd.Series("unclear who spoke", index=d.index)
    c[sp.isin(["ADULT_F", "ADULT_M"])] = "1 adult"
    c[sp == "MEDIA"] = "1 media"
    c[sp == "OTHER_CHILD"] = "2 other child"
    c[sp == "NONE"] = "3 no speech"
    c[sp == "TARGET_CHILD"] = "3 target child, other word"
    c[d.acc] = "ok"
    return c


J["problem"] = problem(J)
order = ["ok", "1 adult", "1 media", "2 other child", "3 no speech", "3 target child, other word", "unclear who spoke"]
tab = pd.crosstab(J.band, J.problem, normalize="index").reindex(index=[b for *_, b in BANDS], columns=order).fillna(0)
tab.loc["all"] = J.problem.value_counts(normalize=True).reindex(order).fillna(0)
out["problem_pct_by_band"] = {b: {c: pct(v) for c, v in r.items()} for b, r in tab.iterrows()}
print("\nPROBLEM CLASS, % of judged words (rows: age band)")
print((100 * tab).round(1).to_string())
sx = pd.crosstab(J.speaker.fillna("missing"), [J.acc.map({True: "accepted", False: "rejected"}), J.said.fillna("missing")])
out["speaker_by_accept_said"] = {f"{a}|{b}": {k: int(v) for k, v in col.items()} for (a, b), col in sx.items()}
print("\nHEARD SPEAKER x (decision, word said), counts")
print(sx.to_string())

# ---- by child -------------------------------------------------------------------------
def child_spread(d, min_n):
    g = d.groupby("subject_id").acc.agg(["mean", "size"])
    g = g[g["size"] >= min_n]
    q = (100 * g["mean"]).quantile([0, .25, .5, .75, 1]).round(1).tolist()
    return {"children": len(g), "min_words": min_n, "accepted_pct_min_q1_med_q3_max": q}


out["by_child"] = {"all ages": child_spread(J, 1000), "18+": child_spread(J[J.age >= 18], 1000),
                   **{b: child_spread(J[J.band == b], 500) for *_, b in BANDS}}
print("\nACCEPTED SHARE ACROSS CHILDREN (min, q1, median, q3, max)")
for k, v in out["by_child"].items():
    print(f"  {k:9s}", v)

# child-level bootstrap interval for the pooled accepted share
rng = np.random.default_rng(7)


def boot(d, reps=2000):
    g = d.groupby("subject_id").acc.agg(["sum", "size"]).to_numpy()
    idx = rng.integers(0, len(g), (reps, len(g)))
    v = g[idx, 0].sum(1) / g[idx, 1].sum(1)
    return [pct(np.quantile(v, .025)), pct(np.quantile(v, .975))]


out["boot95_children"] = {"overall": boot(J), "18+": boot(J[J.age >= 18]),
                          **{b: boot(J[J.band == b]) for *_, b in BANDS}}
print("\n95% INTERVAL, RESAMPLING CHILDREN", out["boot95_children"])

# ---- repeats: words judged before in other call groupings ------------------------------
def earlier(items_csv, jsonl_paths):
    it = pd.read_csv(items_csv, usecols=["item"] + KEY, dtype={"item": str})
    r = pd.concat([pd.read_json(p, lines=True, dtype={"item": str}) for p in jsonl_paths])
    r = r[r.conf.notna()].drop_duplicates("item", keep="last")
    return it.merge(r[["item", "conf"]], on="item")


rep = {}
for name, e in {
    "relabel check (2026.1, 18+)": earlier(f"{T}/relabel_items.csv", [f"{T}/relabel/base_k8.jsonl"]),
    "smoke test (new recordings)": earlier(f"{T}/smoke/items_new.csv",
                                           [f"{T}/smoke/new_k8.0of2.jsonl", f"{T}/smoke/new_k8.1of2.jsonl"]),
}.items():
    m = e.merge(J[KEY + ["target_child_said"]], on=KEY)
    a, b = m.conf >= 50, m.target_child_said >= 50
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    rep[name] = {"n": len(m), "same_decision_pct": pct(po), "kappa": round(float((po - pe) / (1 - pe)), 3),
                 "identical_score_pct": pct((m.conf == m.target_child_said).mean()),
                 "accepted_pct_earlier": pct(a.mean()), "accepted_pct_full": pct(b.mean()),
                 "abs_diff_gt30_pct": pct(((m.conf - m.target_child_said).abs() > 30).mean())}
out["repeats"] = rep
print("\nREPEATS (same word, judged twice in different groups of 8)")
for k, v in rep.items():
    print(" ", k, v)

json.dump(out, open(f"{W}/summary.json", "w"), indent=1)

# ---- private hand-off for the vocabulary estimator -------------------------------------
H = f"{W}/handoff_vocab"
os.makedirs(H, mode=0o700, exist_ok=True)
cols = KEY + ["speaker", "spacy_token_text", "spacy_token_lemma", "spacy_is_punct"]
jj = j[KEY + ["target_child_said", "speaker", "said"]].rename(
    columns={"target_child_said": "kchi_score", "speaker": "kchi_heard", "said": "kchi_said"})
released = set(subj.video_id)
tok = []
info = {}
for part, p in TABLES.items():
    t = pd.read_csv(p, usecols=cols, dtype={"video_id": str})
    assert not t.duplicated(KEY).any()
    n_all = len(t)
    t = t[t.video_id.isin(released)]
    t["part"] = part
    info[part] = {"rows_in_table": n_all, "rows_in_release": len(t), "speaker_values": t.speaker.value_counts(dropna=False).to_dict()}
    tok.append(t)
tok = pd.concat(tok, ignore_index=True)
assert not tok.duplicated(KEY).any()
tok = tok.merge(jj, on=KEY, how="left", validate="one_to_one")
assert tok.kchi_score.notna().sum() == j.judged.sum()
assert (tok.speaker[tok.kchi_score.notna()] == "KCHI").all()
tok["kchi_score"] = tok.kchi_score.astype("Int64")
path = f"{H}/tokens_2026.2_judged.csv"
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as fh:
    tok.to_csv(fh, index=False)
info["rows"] = len(tok)
info["judged"] = int(tok.kchi_score.notna().sum())
info["kchi_rows"] = int((tok.speaker == "KCHI").sum())
info["kchi_unjudged"] = int(((tok.speaker == "KCHI") & tok.kchi_score.isna()).sum())
info["columns"] = list(tok.columns)
print("\nHANDOFF", json.dumps(info))

a = j.assign(age_month=np.floor(j.age).astype("Int64"), rejected=j.judged & ~j.acc)
g = a.groupby(["subject_id", "age_month"], dropna=False)
A = g.agg(in_frame=("judged", "size"), judged=("judged", "sum"), accepted=("acc", "sum")).reset_index()
rej = pd.crosstab([a.subject_id[a.rejected], a.age_month[a.rejected].astype("float")],
                  a.speaker[a.rejected].fillna("UNCLEAR")).add_prefix("rejected_heard_").reset_index()
rej["age_month"] = rej.age_month.astype("Int64")
A = A.merge(rej, on=["subject_id", "age_month"], how="left")
rc = [c for c in A.columns if c.startswith("rejected_heard_")]
A[rc] = A[rc].fillna(0).astype(int)
fd = os.open(f"{H}/kchi_by_child_month.csv", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as fh:
    A.to_csv(fh, index=False)
print("TABLE_A rows", len(A), "columns", list(A.columns), "accepted total", int(A.accepted.sum()))
json.dump({"handoff": info, "table_a_rows": len(A)}, open(f"{H}/manifest.json", "w"), indent=1)
print("SUMMARY_DONE")
