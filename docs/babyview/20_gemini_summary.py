"""Summarise Gemini's codes of the listening clips against the strata. Aggregates only.

"Child word" below means: speaker is the target child (alone or overlapping an adult), the
speech is a recognisable word, and the ASR word matches or partly matches. "Blind" versions
replace the match judgement (made after seeing the ASR word) with whether the coder's own
transcription, written before seeing it, contains the ASR word. Intervals are Wilson 95%. With --human, also compares against a coded human sheet (same columns).

Usage: python 20_gemini_summary.py --listening /data2/mcfrank/tp_babyview/listening \
           --models gemini-2.5-flash [--human1 coded_batch1.csv --human2 coded_batch2.csv]
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)


def wilson(k, n, z=1.96):
    if n == 0:
        return "–"
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return f"{p:.2f} [{max(c - h, 0):.2f}, {min(c + h, 1):.2f}]"


def derive(d):
    d = d.copy()
    d["chi"] = d.speaker.isin(["CHI", "OVERLAP_CHI_ADULT"])
    d["adult"] = d.speaker.isin(["ADULT_F", "ADULT_M"])
    d["och"] = d.speaker.isin(["OTHER_CHILD", "OVERLAP_OTHER_CHILD"])   # the second is a coder's own label
    d["other"] = ~d.chi & ~d.adult
    d["match"] = d.word_match.isin(["MATCH", "PARTIAL"])
    d["child_word"] = d.chi & (d.speech_type == "WORD") & d.match
    said = d.what_said.astype(str).str.lower().str.replace(r"[^a-z' ]", " ", regex=True).str.split()
    d["blind_match"] = [w in s for w, s in zip(d.asr_word.astype(str).str.lower(), said)]
    d["blind_child_word"] = d.chi & (d.speech_type == "WORD") & d.blind_match
    d["chi_nonword"] = d.chi & (d.speech_type != "WORD")
    d["och_word"] = d.och & d.match          # another child said the word (speech_type is blank for non-CHI rows)
    return d


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = sum((a == c).mean() * (b == c).mean() for c in set(a) | set(b))
    return (po - pe) / (1 - pe) if pe < 1 else np.nan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listening", type=Path, required=True)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--human1", type=Path)
    ap.add_argument("--human2", type=Path)
    a = ap.parse_args()
    L = a.listening
    key = pd.concat([pd.read_csv(L / "key.csv", usecols=["clip_id", "stratum"]).assign(batch=1),
                     pd.read_csv(L / "batch2" / "key.csv", usecols=["clip_id", "stratum"]).assign(batch=2)])
    key["stratum"] = key.stratum.str.replace("E_26_irreg_top", "E_26_irreg").str.replace("E_26_irreg_rand", "E_26_irreg")
    words = pd.concat([pd.read_csv(L / "sheet.csv", usecols=["clip_id", "asr_word"], keep_default_na=False).assign(batch=1),
                       pd.read_csv(L / "batch2" / "sheet.csv", usecols=["clip_id", "asr_word"],
                                   keep_default_na=False).assign(batch=2)])
    coded = {}
    for m in a.models:
        d = pd.read_csv(L / f"gemini_{m}.csv", keep_default_na=False)
        coded[m] = derive(d[d.error == ""].merge(words, on=["clip_id", "batch"])).merge(key, on=["clip_id", "batch"])
    for name, p, b in [("human", a.human1, 1), ("human", a.human2, 2)]:
        if p:
            h = pd.read_csv(p, keep_default_na=False).assign(batch=b).drop(columns=["asr_word"], errors="ignore")
            h = derive(h.merge(words, on=["clip_id", "batch"])).merge(key, on=["clip_id", "batch"])
            coded[name] = pd.concat([coded.get(name), h])

    for m, d in coded.items():
        print(f"\n===== {m}: {len(d)} clips coded =====")
        rows = []
        for s, g in d.groupby("stratum"):
            n = len(g)
            rows.append(dict(stratum=s, n=n, child=round(g.chi.mean(), 2), adult=round(g.adult.mean(), 2),
                             other_child=round(g.och.mean(), 2),
                             other_or_unclear=round((g.other & ~g.och).mean(), 2),
                             child_not_a_word=round(g.chi_nonword.mean(), 2),
                             asr_word_matches=round(g.match.mean(), 2),
                             child_word=wilson(int(g.child_word.sum()), n),
                             blind_match=round(g.blind_match.mean(), 2),
                             blind_child_word=wilson(int(g.blind_child_word.sum()), n),
                             other_child_word=round(g.och_word.mean(), 2)))
        t = pd.DataFrame(rows)
        if m == "human":      # what_said is not read from the coded sheet, so the blind columns are empty
            t = t.drop(columns=["blind_match", "blind_child_word"])
        print(t.to_string(index=False))
        e = d[d.stratum.str.startswith("E_")]
        print("   irregular-verb stratum, form heard:", e.irregular_form.value_counts().to_dict())
        print("   all clips, form heard:", d.irregular_form.value_counts().to_dict())
        g, h = d[d.stratum == "G_unticked"], d[d.stratum == "H_ticked"]
        if len(g) and len(h):
            diff = g.child_word.mean() - h.child_word.mean()
            se = np.sqrt(g.child_word.var() / len(g) + h.child_word.var() / len(h))
            print(f"   unticked minus ticked, child-word share: {diff:.2f} [{diff - 1.96 * se:.2f}, {diff + 1.96 * se:.2f}]")

    clips = {}
    for m in a.models:
        f = L / f"gemini_{m}_clip.csv"
        if not f.exists():
            continue
        c = pd.read_csv(f, keep_default_na=False)
        c = c[c.error == ""].merge(key, on=["clip_id", "batch"])
        for col in ["word_in_child", "word_in_adult", "word_anywhere", "child_speaks"]:
            c[col] = c[col].astype(str) == "True"
        print(f"\n===== {m}, whole-clip transcription (ASR word never shown): {len(c)} clips =====")
        rows = []
        for s, g in c.groupby("stratum"):
            n = len(g)
            rows.append(dict(stratum=s, n=n, child_speaks_in_clip=round(g.child_speaks.mean(), 2),
                             word_in_child_utt=wilson(int(g.word_in_child.sum()), n),
                             word_in_adult_only=round((g.word_in_adult & ~g.word_in_child).mean(), 2),
                             word_nowhere=round((~g.word_anywhere).mean(), 2)))
        print(pd.DataFrame(rows).to_string(index=False))
        clips[m] = c
    cn = list(clips)
    for i in range(len(cn)):
        for j in range(i + 1, len(cn)):
            x = clips[cn[i]].merge(clips[cn[j]], on=["clip_id", "batch"], suffixes=("_a", "_b"))
            print(f"\n===== whole-clip agreement: {cn[i]} vs {cn[j]} ({len(x)} clips) =====")
            for col in ["word_in_child", "word_anywhere", "child_speaks"]:
                print(f"   {col}: agree {(x[col + '_a'] == x[col + '_b']).mean():.2f}, "
                      f"kappa {kappa(x[col + '_a'], x[col + '_b']):.2f}")

    names = list(coded)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            x = coded[names[i]].merge(coded[names[j]], on=["clip_id", "batch"], suffixes=("_a", "_b"))
            sp = lambda s: np.select([s.isin(["CHI", "OVERLAP_CHI_ADULT"]), s.isin(["ADULT_F", "ADULT_M"])],
                                     ["child", "adult"], "other")
            print(f"\n===== agreement: {names[i]} vs {names[j]} ({len(x)} clips) =====")
            print(f"   speaker (child / adult / other): agree {np.mean(sp(x.speaker_a) == sp(x.speaker_b)):.2f}, "
                  f"kappa {kappa(sp(x.speaker_a), sp(x.speaker_b)):.2f}")
            print(f"   child word: agree {(x.child_word_a == x.child_word_b).mean():.2f}, "
                  f"kappa {kappa(x.child_word_a, x.child_word_b):.2f}")

    if "human" in coded:
        h = coded["human"][["clip_id", "batch", "child_word", "och_word", "chi", "och", "adult"]]

        def score(label, x, col):
            y, t = x[col].to_numpy(bool), x.child_word.to_numpy(bool)
            tp, fp, fn, tn = (y & t).sum(), (y & ~t).sum(), (~y & t).sum(), (~y & ~t).sum()
            print(f"   {label}: n {len(x)}, sensitivity {wilson(tp, tp + fn)}, specificity {wilson(tn, tn + fp)}, "
                  f"precision {wilson(tp, tp + fp)}, kappa {kappa(y, t):.2f}")
            fa = x[y & ~t]
            if len(fa):
                print(f"      false alarms ({len(fa)}): human heard another child say the word {fa.och_word.mean():.2f}, "
                      f"target child but no word match {(fa.chi & ~fa.och_word).mean():.2f}, adult {fa.adult.mean():.2f}")

        print("\n===== models against the human coder (truth = human 'child word') =====")
        for m in a.models:
            x = coded[m][["clip_id", "batch", "child_word"]].rename(columns={"child_word": "y"}).merge(h, on=["clip_id", "batch"])
            score(f"{m}, coder task", x, "y")
            if m in clips:
                x = clips[m][["clip_id", "batch", "word_in_child"]].merge(h, on=["clip_id", "batch"])
                score(f"{m}, whole clip", x, "word_in_child")
        print("\n===== share called 'child word', by stratum, on clips the human coded =====")
        hk = coded["human"]
        tab = hk.groupby("stratum").agg(n=("child_word", "size"), human=("child_word", "mean"),
                                        human_any_child=("och_word", "mean"))
        tab["human_any_child"] += tab.human
        for m in a.models:
            x = coded[m].merge(hk[["clip_id", "batch"]], on=["clip_id", "batch"])
            tab[f"{m} task"] = x.groupby("stratum").child_word.mean()
            if m in clips:
                x = clips[m].merge(hk[["clip_id", "batch"]], on=["clip_id", "batch"])
                tab[f"{m} clip"] = x.groupby("stratum").word_in_child.mean()
        print(tab.round(2).to_string())


if __name__ == "__main__":
    main()
