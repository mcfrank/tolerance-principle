"""Batch 5 scored: did the target child say the rarely accepted words? (vocab-correct request)

Run on ccn2. Prints aggregates only. Reads the categorical columns of the two coded sheets
(listening/coded_batch5_main.csv: all 661 clips; coded_batch5_second.csv: the 100 double-coded
clips) and the private key (listening/batch5/key.csv), and writes one private file,
listening/batch5/verdicts.csv, with a verdict per clip beside its sample row.

Verdict for a clip (one judge-accepted word):
  a  the target child said the word: speaker is the target child (alone or overlapping), speech
     type WORD, word match MATCH or PARTIAL (PARTIAL = the same word in a child's pronunciation)
  b  the target child, but a different word, or not a word (babble, vocalisation)
  c  another speaker: an adult or another child
  d  unclear: media, no speech, a child the coder cannot place, an unclear code or a blank

The verdict used everywhere is the main sheet's. The second sheet is used only for agreement.

Usage: python 52_handcheck_score.py --work /data2/mcfrank/tp_babyview
       python 52_handcheck_score.py --selftest
"""

import argparse
import importlib
import os
from pathlib import Path

import numpy as np
import pandas as pd

S = importlib.import_module("37_second_coder")

ADULT = ["ADULT_F", "ADULT_M", "MALE_F"]  # MALE_F is one typo in the sheet; either reading is an adult
BANDS = [(12, 18, "12-17"), (18, 24, "18-23"), (24, 30, "24-29"), (30, 999, "30+")]
CELL = ["score_group", "lemma_group", "lemma_tokens"]


def verdict(speaker, speech_type, word_match):
    """(verdict, detail) for one coded clip; see the module docstring."""
    sp, ty, wm = (str(x).strip().upper() for x in (speaker, speech_type, word_match))
    if sp in S.TARGET:
        if ty == "WORD":
            if wm in ("MATCH", "PARTIAL"):
                return "a", "child, word, " + wm.lower()
            if wm in ("NO_MATCH", "NO"):
                return "b", "child, another word"
            return "d", "child, word, match unclear or blank"
        if ty in ("BABBLE", "VOCAL"):
            return "b", "child, not a word"
        return "d", "child, speech type unclear or blank"
    if sp in ADULT:
        return "c", "adult"
    if sp == "OTHER_CHILD":
        return "c", "other child"
    return "d", {"MEDIA": "media", "CHILD_UNSURE": "child, unsure which"}.get(sp, "none, unclear or blank")


def band(month):
    return next(name for lo, hi, name in BANDS if lo <= month < hi)


def add_verdicts(d, sfx=""):
    v = [verdict(a, b, c) for a, b, c in zip(d.speaker, d.speech_type, d.word_match)]
    d["verdict" + sfx], d["detail" + sfx] = [x[0] for x in v], [x[1] for x in v]
    return d


def table(d, by):
    """Verdict counts by the given columns, with the share of a."""
    t = d.groupby(by).verdict.value_counts().unstack(fill_value=0).reindex(columns=list("abcd"), fill_value=0)
    t["n"] = t.sum(axis=1)
    t["a %"] = (100 * t.a / t.n).round(0).astype(int)
    return t


def selftest():
    assert verdict("CHI", "WORD", "MATCH")[0] == "a" and verdict("CHI ", "WORD", "PARTIAL")[0] == "a"
    assert verdict("OVERLAP_CHI_ADULT", "WORD", "MATCH")[0] == "a"
    assert verdict("CHI", "WORD", "NO_MATCH")[0] == "b" and verdict("CHI", "WORD", "NO")[0] == "b"
    assert verdict("CHI", "BABBLE", "MATCH")[0] == "b" and verdict("CHI", "VOCAL", "")[0] == "b"
    assert verdict("CHI", "WORD", "UNCLEAR")[0] == "d" and verdict("CHI", "WORD", "")[0] == "d" and verdict("CHI", "", "MATCH")[0] == "d"
    assert verdict("ADULT_F", "WORD", "MATCH")[0] == "c" and verdict("MALE_F", "", "")[0] == "c" and verdict("OTHER_CHILD", "", "MATCH")[0] == "c"
    assert verdict("MEDIA", "", "MATCH")[0] == "d" and verdict("CHILD_UNSURE", "WORD", "MATCH")[0] == "d" and verdict("", "", "")[0] == "d"
    assert [band(m) for m in (12, 17, 18, 23, 24, 29, 30, 40)] == ["12-17"] * 2 + ["18-23"] * 2 + ["24-29"] * 2 + ["30+"] * 2
    d = add_verdicts(pd.DataFrame({"speaker": ["CHI", "CHI", "ADULT_F"], "speech_type": ["WORD", "BABBLE", ""], "word_match": ["MATCH", "", "MATCH"], "g": ["x", "x", "y"]}))
    t = table(d, "g")
    assert t.loc["x", ["a", "b", "c", "d", "n", "a %"]].tolist() == [1, 1, 0, 0, 2, 50] and t.loc["y", "c"] == 1
    print("selftest ok")


def rate(k, n):
    lo, hi = S.wilson(k, n)
    return f"{k} of {n} ({k / n:.0%}; 95% interval {lo:.0%} to {hi:.0%})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    os.umask(0o077)
    pd.set_option("display.width", 200)
    L = a.work / "listening"
    key = pd.read_csv(L / "batch5" / "key.csv")
    m = add_verdicts(pd.read_csv(L / "coded_batch5_main.csv", dtype=str, keep_default_na=False))
    s = add_verdicts(pd.read_csv(L / "coded_batch5_second.csv", dtype=str, keep_default_na=False), "_2")
    assert len(m) == len(key) == m.clip_id.nunique() and set(m.clip_id) == set(key.clip_id)
    assert set(s.clip_id) == set(key.clip_id[key.double_code]) and s.clip_id.is_unique
    d = key.merge(m[["clip_id", "speaker", "speech_type", "word_match", "repeats_adult", "coder", "verdict", "detail"]], on="clip_id")
    d = d.merge(s[["clip_id", "verdict_2", "detail_2", "coder"]].rename(columns={"coder": "coder_2"}), on="clip_id", how="left")
    d["band"] = d.age_month.map(band)
    d["a"] = d.verdict == "a"

    print("== 1. What was coded ==")
    print("clips:", len(d), "| main sheet by coder:", d.coder.value_counts().to_dict(), "| second sheet by coder:", s.coder.value_counts().to_dict())
    print("double-coded clips, main-sheet coder:", d[d.double_code].coder.value_counts().to_dict(), "| same coder twice on a clip:", int((d.coder == d.coder_2).sum()))
    odd = ~m.speaker.str.strip().isin(S.GROUP) | ~m.speech_type.str.strip().isin(["WORD", "BABBLE", "VOCAL", "UNCLEAR", ""]) | ~m.word_match.str.strip().isin(["MATCH", "PARTIAL", "NO_MATCH", "UNCLEAR", ""])
    print("main-sheet cells outside the allowed codes (rows):", int(odd.sum()), "| target child with word match blank:", int((m.speaker.str.strip().isin(S.TARGET) & (m.word_match.str.strip() == "")).sum()))
    print("target child, speech type x word match (main sheet):")
    tc = m[m.speaker.str.strip().isin(S.TARGET)]
    wm = tc.word_match.str.strip().replace("", "(blank)")
    print(pd.crosstab(tc.speech_type.str.strip().replace("", "(blank)"), wm.where(wm.isin(["MATCH", "PARTIAL", "NO_MATCH", "UNCLEAR", "(blank)"]), "(other)")).to_string())

    print("\n== 2. Verdicts, all clips ==")
    print(d.verdict.value_counts().reindex(list("abcd")).to_dict())
    print(d.detail.value_counts().to_dict())
    print("target child said the word (a):", rate(int(d.a.sum()), len(d)))
    k = int(d.speaker.str.strip().isin(S.TARGET).sum())
    print("target child is the speaker:", rate(k, len(d)))
    w = d[d.detail.isin(["child, word, match", "child, word, partial", "child, another word"])]
    print("target child said a word; it is the transcript's word:", rate(int(w.a.sum()), len(w)))
    pc = d.groupby("child_id").a.agg(["mean", "size"])
    print("by child (six, no ids): a share", sorted(pc["mean"].round(2).tolist()), "clips", sorted(pc["size"].tolist()))
    print("by child within score group: a share", {g: sorted(x.groupby("child_id").a.mean().round(2).tolist()) for g, x in d.groupby("score_group")})

    print("\n== 3. Verdicts by score group x word group x one or two tokens ==")
    print(table(d, CELL).to_string())
    print("\nby word group:\n" + table(d, "lemma_group").to_string())
    print("\nby score group:\n" + table(d, "score_group").to_string())
    print("\nby one or two tokens:\n" + table(d, "lemma_tokens").to_string())

    print("\n== 4. Child x lemma units with at least one confirmed token ==")
    u = d.groupby(["child_id", "lemma"]).agg(score_group=("score_group", "first"), lemma_group=("lemma_group", "first"), lemma_tokens=("lemma_tokens", "first"),
                                              clips=("a", "size"), n_a=("a", "sum"))
    print("units:", len(u), "| units whose clip count equals lemma_tokens:", int((u.clips == u.lemma_tokens).sum()))
    u["any"], u["all"] = u.n_a >= 1, u.n_a == u.clips
    t = u.groupby(CELL).agg(units=("any", "size"), any_a=("any", "sum"), all_a=("all", "sum"))
    t["any %"] = (100 * t.any_a / t.units).round(0).astype(int)
    print(t.to_string())
    t = u.groupby("lemma_group").agg(units=("any", "size"), any_a=("any", "sum"))
    print("\nby word group:", {g: rate(int(r.any_a), int(r.units)) for g, r in t.iterrows()})
    print("all units:", rate(int(u["any"].sum()), len(u)))

    print("\n== 5. By age band ==")
    print(table(d, "band").to_string())
    print("\nage band x word group:\n" + table(d, ["band", "lemma_group"]).to_string())
    print("\nage band x score group:\n" + table(d, ["band", "score_group"]).to_string())

    print("\n== 6. Other cuts ==")
    d["score_band"] = pd.cut(d.score, [0, 80, 90, 101], right=False, labels=["50-79", "80-89", "90+"])
    print("by judge score:\n" + table(d, "score_band").to_string())
    print("\nby release part:\n" + table(d, "part").to_string())
    print("\nby main-sheet coder:\n" + table(d, "coder").to_string())
    ra = d[d.a].assign(r=lambda x: x.repeats_adult.str.strip().replace("", "(blank)"))
    print("\namong a, does the child repeat an adult? all:", ra.r.value_counts().to_dict())
    print(pd.crosstab(ra.lemma_group, ra.r).to_string())
    print(pd.crosstab(ra.band, ra.r).to_string())
    print(pd.crosstab(ra.coder, ra.r).to_string())

    print("\n== 7. Two coders, 100 double-coded clips ==")
    rng = np.random.default_rng(20261217)
    tc1, tc2 = d.detail.str.startswith("child, ") & (d.detail != "child, unsure which"), d.detail_2.str.startswith("child, ") & (d.detail_2 != "child, unsure which")
    same = d.double_code & (d.coder == d.coder_2)
    for title, g in [("different coders", d[d.double_code & ~same]), ("the same coder twice", d[same])]:
        print(f"-- {title}: n {len(g)}")
        for name, x, y in [("verdict (a, b, c, d)", g.verdict, g.verdict_2), ("a or not", g.verdict == "a", g.verdict_2 == "a"), ("target child speaking", tc1[g.index], tc2[g.index])]:
            po, kp = S.kappa(x, y)
            lo, hi = S.kci(x, y, rng)
            print(f"{name}: agree {po:.0%}, kappa {kp:.2f} [{lo:.2f}, {hi:.2f}]")
        print("a: main sheet", int((g.verdict == "a").sum()), "| second sheet", int((g.verdict_2 == "a").sum()), "| both", int(((g.verdict == "a") & (g.verdict_2 == "a")).sum()),
              "| either", int(((g.verdict == "a") | (g.verdict_2 == "a")).sum()))
        print("main sheet (rows) x second sheet (columns):")
        print(pd.crosstab(g.verdict, g.verdict_2).to_string())
    g = d[d.double_code & ~same]
    for col in ("lemma_group", "band", "score_group"):
        print({grp: f"n {len(x)}, a-or-not agree {((x.verdict == 'a') == (x.verdict_2 == 'a')).mean():.0%}" for grp, x in g.groupby(col)})
    w = g[g.detail.isin(["child, word, match", "child, word, partial"]) & g.detail_2.isin(["child, word, match", "child, word, partial"])]
    print("both a: MATCH or PARTIAL, main (rows) x second (columns):")
    print(pd.crosstab(w.detail, w.detail_2).to_string())

    out = L / "batch5" / "verdicts.csv"
    d[["clip_id", "child_id", "score_group", "lemma_group", "lemma", "export_lemma", "age_month", "band", "lemma_tokens", "score", "part", "double_code",
       "verdict", "detail", "repeats_adult", "coder", "verdict_2", "detail_2", "coder_2"]].to_csv(out, index=False)
    print("\nwrote", out.name, len(d), "rows (private)")


if __name__ == "__main__":
    main()
