"""Facts for the verb analysis: how many accepted verb tokens are there, and do judge errors
depend on how often a child uses the word?

Run on ccn2. Aggregates only: no words, lemmas or ids are printed.
  A. Accepted verb tokens of the children with CDIs at 18+ months, and how many CDI Words &
     Sentences administrations have 500 / 1,000 / 2,000 of them within two months.
  B. How many child-by-lemma verb types rest on one accepted token or one recording.
  C. Coded clips (batch 4 at 18+, and batch 2's CDI verbs at 22+; first coder): the layer's
     precision and recall by how many accepted tokens of that lemma the child has within three
     months either side, and for verbs against other words.
A verb is a token the tagger calls VERB or AUX whose lower-cased spaCy lemma is in
verb_lexicon.csv (no mapping of overregularised forms, unlike babyview_export.py).

Usage: python 46_verb_counts_check.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import importlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sc = importlib.import_module("37_second_coder")
wprf = importlib.import_module("44_batch4_score").wprf

FIX1 = "/data2/tanawm/bv2026.1/relabel/fixed/merged_transcripts_parsed_2026.1.csv"
NEW = "/data2/tanawm/bv2026.2/transcription/fixed/merged_transcripts_parsed.csv"
LAYER = "/ccn2b/dataset/babyview/2026.2/outputs/annotations/child_speech/child_speech_2026.2.parquet"
pct = lambda x: "n/a" if x != x else f"{100 * x:.0f}%"
q5 = lambda s: s.quantile([0, .25, .5, .75, 1]).round(0).astype(int).tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    W, L = a.work, a.work / "listening"
    lex = set(pd.read_csv(W / "verb_lexicon.csv").lemma.astype(str).str.lower())
    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))
    age = pd.read_csv(W / "judge" / "frame_2026_2.csv.gz", usecols=["video_id", "age"]).drop_duplicates("video_id")
    cols = ["video_id", "token_id", "speaker", "spacy_token_lemma", "spacy_pos", "token_start_time"]
    t = pd.concat([pd.read_csv(f, usecols=cols, dtype={"video_id": str, "spacy_token_lemma": str}, low_memory=False).query("speaker == 'KCHI'") for f in (FIX1, NEW)])
    lay = pd.read_parquet(LAYER, columns=["video_id", "token_id", "part", "target_child_said"])
    t = lay.merge(t.drop_duplicates(["video_id", "token_id"]), on=["video_id", "token_id"], how="left", validate="one_to_one").merge(age, on="video_id", how="left")
    t["child_id"] = t.video_id.str.split("_").str[0].map(cid)
    t["lemma"] = t.spacy_token_lemma.str.lower()
    t["verb"] = t.spacy_pos.isin(["VERB", "AUX"]) & t.lemma.isin(lex)
    t["a50"], t["a90"] = t.target_child_said >= 50, t.target_child_said >= 90
    t["am"] = np.floor(t.age)
    t["va50"] = t.a50 & t.verb
    print(f"judged words {len(t)}; with a transcript row {int(t.spacy_pos.notna().sum())}; children with CDIs in the key {len(key)}, with words here {t.child_id.nunique()}")

    print("\n== A. Accepted verb tokens, children with CDIs ==")
    c = t[t.child_id.notna() & (t.age >= 18)]
    v = c[c.verb]
    print(f"18+ months: child-labelled words {len(c)}, accepted {int(c.a50.sum())}; tagged VERB or AUX {int(c.spacy_pos.isin(['VERB', 'AUX']).sum())}; "
          f"whitelisted verb tokens {len(v)}, accepted at 50 {int(v.a50.sum())} ({pct(v.a50.mean())}), at 90 {int(v.a90.sum())}; children {v.child_id.nunique()}")
    print(f"  by part: {v.groupby('part').a50.sum().astype(int).to_dict()}; accepted share of verb tokens against all words: {pct(v.a50.mean())} vs {pct(c.a50.mean())}")
    pc = v[v.a50].groupby("child_id").size().reindex(sorted(set(cid.values())), fill_value=0)
    print(f"  accepted verb tokens per child (min, quartiles, max): {q5(pc)}; children with 1,000+ {int((pc >= 1000).sum())}, with fewer than 200 {int((pc < 200).sum())}")
    ad = pd.read_csv(W / "cdi_admins_raw.csv")
    ad = ad[ad.subject_num.isin(key.subject_num)].assign(child_id=lambda d: d.subject_num.map(dict(zip(key.subject_num, key.child_id))))
    ws = ad[ad.form == "WS"].copy()
    cm = t[t.child_id.notna()].groupby(["child_id", "am"]).agg(acc=("a50", "sum"), vacc=("va50", "sum")).reset_index()
    for k in (1, 2):
        j = ws.merge(cm, on="child_id")
        j = j[(j.am - j.age_month).abs() <= k].groupby(["child_id", "age_month"])[["acc", "vacc"]].sum()
        j = ws.set_index(["child_id", "age_month"]).join(j).fillna(0)
        print(f"  Words & Sentences administrations {len(j)} ({j.index.get_level_values(0).nunique()} children; {int((j.index.get_level_values(1) >= 18).sum())} at 18+ months). "
              f"Accepted verb tokens within {k} month(s) either side: 500+ {int((j.vacc >= 500).sum())}, 1,000+ {int((j.vacc >= 1000).sum())}, 2,000+ {int((j.vacc >= 2000).sum())}, none {int((j.vacc == 0).sum())}; "
              f"quartiles {q5(j.vacc)}; children with a 1,000+ administration {j[j.vacc >= 1000].index.get_level_values(0).nunique()}. Accepted words of any kind 1,000+: {int((j.acc >= 1000).sum())}")

    print("\n== B. Verb types (child by lemma, 18+ months, children with CDIs) ==")
    for cut in ("a50", "a90"):
        ty = v[v[cut]].groupby(["child_id", "lemma"]).agg(n=("verb", "size"), rec=("video_id", "nunique"))
        print(f"  cut {cut[1:]}: types {len(ty)}; one token {pct((ty.n == 1).mean())}, 2-4 {pct(ty.n.between(2, 4).mean())}, 5+ {pct((ty.n >= 5).mean())}; one recording {pct((ty.rec == 1).mean())}; "
              f"types per child {q5(ty.groupby('child_id').size())}; share of accepted verb tokens in one-token types {pct((ty.n == 1).sum() / ty.n.sum())}")
    lab = v.groupby(["child_id", "lemma"]).size()
    acc = v[v.a50].groupby(["child_id", "lemma"]).size()
    print(f"  types among all child-labelled verb tokens {len(lab)}; kept by the judge {len(acc)} ({pct(len(acc) / len(lab))}); of labelled types with one token, kept {pct(acc.reindex(lab[lab == 1].index).notna().mean())}")

    print("\n== C. Coded clips: does the layer's accuracy depend on the word? ==")
    k4 = pd.read_csv(L / "batch4" / "key.csv")
    b4 = sc.code(pd.read_csv(L / "coded_batch4_EM.csv", keep_default_na=False, dtype=str)).merge(k4[k4.stratum != "under18_accepted"][["clip_id", "video_id", "token_id"]], on="clip_id")
    b4 = b4.merge(t, on=["video_id", "token_id"]).assign(src="batch 4")
    k2 = pd.read_csv(L / "batch2" / "key.csv", usecols=["clip_id", "video_id", "token_start_time", "lemma", "ticked"])
    e2 = sc.code(pd.read_csv(L / "coded_batch2_EM.csv", usecols=["clip_id", "speaker", "speech_type", "word_match"], keep_default_na=False, dtype=str))
    t2 = t[t.video_id.isin(set(k2.video_id))].assign(st=lambda d: pd.to_numeric(d.token_start_time, errors="coerce").round(2))
    b2 = e2.merge(k2.assign(st=k2.token_start_time.round(2)).drop(columns=["lemma", "token_start_time"]), on="clip_id").merge(t2, on=["video_id", "st"]).drop_duplicates("clip_id").assign(src="batch 2")
    print(f"batch 4 clips at 18+ found in the layer {len(b4)}; batch 2 clips found in the layer {len(b2)} of {len(e2)}")
    d = pd.concat([b4, b2], ignore_index=True)
    n, ta = [], t[t.child_id.notna() & t.a50]
    for r in d.itertuples():
        m = (ta.child_id.to_numpy() == r.child_id) & (ta.lemma.to_numpy() == r.lemma) & (np.abs(ta.age.to_numpy() - r.age) <= 3)
        n.append(int(m.sum()))
    d["n_use"] = n
    d["use"] = pd.cut(d.n_use, [-1, 1, 4, 19, 1e9], labels=["0-1", "2-4", "5-19", "20+"])
    freq = t[t.child_id.notna() & (t.age >= 18)].lemma.value_counts()
    d["freq"] = pd.qcut(d.lemma.map(freq).fillna(0).rank(method="first"), 3, labels=["rarer third", "middle third", "commoner third"])

    def line(g):
        p, r, f = wprf(g.y, g.a50)
        return f"n {len(g)}, true {pct(g.y.mean())}, accepted {int(g.a50.sum())}, of accepted true {pct(p)}, of true accepted {pct(r)}"

    for src, g in d.groupby("src"):
        print(f"\n{src}: {line(g)}")
        if src == "batch 4":
            for nm, z in [("verbs (whitelist)", g[g.verb]), ("tagged VERB or AUX", g[g.spacy_pos.isin(["VERB", "AUX"])]), ("other words", g[~g.spacy_pos.isin(["VERB", "AUX"])])]:
                print(f"  {nm}: {line(z)}")
            for nm, z in g.groupby("freq", observed=True):
                print(f"  word frequency in child-labelled speech, {nm}: {line(z)}")
        for nm, z in g.groupby("use", observed=True):
            print(f"  child's accepted tokens of the lemma within 3 months, {nm}: {line(z)}")
    b2c = d[d.src == "batch 2"]
    for tk, z in b2c.groupby("ticked"):
        print(f"  batch 2, parent ticked the verb = {tk}: {line(z)}")
    acc_ = d[d.a50]
    print(f"\nboth batches, accepted clips only (n {len(acc_)}): true by child's use of the lemma:",
          {str(nm): f"{int(z.y.sum())}/{len(z)}" for nm, z in acc_.groupby("use", observed=True)})
    print("accepted verb clips only:", {str(nm): f"{int(z.y.sum())}/{len(z)}" for nm, z in acc_[acc_.spacy_pos.isin(['VERB', 'AUX'])].groupby("use", observed=True)})


if __name__ == "__main__":
    main()
