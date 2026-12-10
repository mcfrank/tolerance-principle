"""Second verb export: verb counts from the judged child-speech layer (docs/HANDOFF_verbs_v2.md).

Run on ccn2. Writes aggregate counts only, of verbs on the public whitelist
(verb_lexicon.csv), per pseudonymous child and month of age. No utterance, no free text, no
recording id and no word outside the whitelist or the list of irregular and overregularised
forms leaves. Verb identification is the part-of-speech path of docs/babyview_export.py.

Sources: the two 2026.2 transcript tables with corrected speaker labels, and the released
layer annotations/child_speech (one score per child-labelled word, joined on video_id and
token_id). A child-labelled word the judge never saw (not alphabetic, no times, or over 3 s)
counts in n_labelled but not in n_judged or n_acc*.

Children: those in the private key (id_key.csv; same pseudonyms as the first export).
Age: recording date (from the recording's name) minus rounded date of birth, months = days /
30.44, as in the first export; date of birth from demogs.csv, or from the registry snapshot for
children missing there.

Outputs in <work>/export_v2 (see the hand-off note for columns): child_verb_counts.csv,
child_verb_forms.csv, child_totals.csv, rejected_verb_counts.csv, input_verb_counts.csv,
manifest.json.

Usage: python 47_verb_export_v2.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from babyview_export import BLOCK, VERB_POS, overreg_candidates  # noqa: E402

FIX1 = "/data2/tanawm/bv2026.1/relabel/fixed/merged_transcripts_parsed_2026.1.csv"
NEW = "/data2/tanawm/bv2026.2/transcription/fixed/merged_transcripts_parsed.csv"
LAYER = "/ccn2b/dataset/babyview/2026.2/outputs/annotations/child_speech/child_speech_2026.2.parquet"
INDEX = "/ccn2b/dataset/babyview/2026.2/outputs/release_index.tsv"
DEMOGS = "/ccn2a/dataset/babyview/demogs.csv"
COLS = ["video_id", "token_id", "speaker", "spacy_token_text", "spacy_token_lemma", "spacy_pos", "spacy_is_punct", "token_end_time"]
HEARD = {"ADULT_F": "adult", "ADULT_M": "adult", "OTHER_CHILD": "other_child", "TARGET_CHILD": "target_child", "MEDIA": "media",
         "NONE": "none_or_unclear", "UNCLEAR": "none_or_unclear"}
KEY = ["child_id", "age_month"]


def month(age_days):
    """Month of age as in the first export: floor(days / 30.44)."""
    return (np.asarray(age_days, float) / 30.44).astype(int)


def verb_tables(ref):
    """Whitelist, irregular lemmas, legitimate forms and the overregularised-form map (as babyview_export.py)."""
    lex = pd.read_csv(os.path.join(ref, "verb_lexicon.csv"))
    fmap = pd.read_csv(os.path.join(ref, "verb_form_lemma.csv")).sort_values("n", ascending=False).drop_duplicates("form").set_index("form").lemma
    over = pd.read_csv(os.path.join(ref, "overreg_forms.csv")).sort_values("n_childes", ascending=False).drop_duplicates("form").set_index("form").lemma.to_dict()
    irregular = set(lex.lemma[lex.irregular == 1])
    real = (set(fmap.index) - set(over)) | BLOCK
    over = {**{f: l for f, l in overreg_candidates(irregular).items() if f not in real}, **over}
    return set(lex.lemma), irregular, set(fmap.index) - set(over), over


def tag_verbs(t, whitelist, over):
    """Add form, lemma, is_verb and ok (whitelisted verb) to a token table with spaCy columns."""
    t["form"] = t.spacy_token_text.astype(str).str.lower().str.strip()
    t["is_verb"] = t.spacy_pos.isin(VERB_POS)
    t["lemma"] = t.spacy_token_lemma.astype(str).str.lower()
    err = t.form.isin(over)
    t.loc[err, "lemma"] = t.loc[err, "form"].map(over)
    t.loc[err, "is_verb"] = True
    t["ok"] = t.is_verb & t.lemma.isin(whitelist)
    return t


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    W, out = a.work, a.work / "export_v2"
    out.mkdir(exist_ok=True)
    ref = str(W) if (W / "verb_lexicon.csv").exists() else str(Path(__file__).resolve().parent.parent)
    whitelist, irregular, legit, over = verb_tables(ref)
    x = tag_verbs(pd.DataFrame({"spacy_token_text": ["Goed", "went", "bed"], "spacy_token_lemma": ["goed", "go", "bed"], "spacy_pos": ["NOUN", "VERB", "NOUN"]}), whitelist, over)
    assert x.ok.tolist() == [True, True, False] and x.lemma.tolist()[:2] == ["go", "go"] and month([0, 30.43, 30.45, 365]).tolist() == [0, 0, 1, 11]

    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))
    parts = []
    for p, part in ((FIX1, "2026.1"), (NEW, "new")):
        t = pd.read_csv(p, usecols=COLS, dtype=str)
        assert not t.duplicated(["video_id", "token_id"]).any()
        t["subject_id"] = t.video_id.str.split("_").str[0]
        t = t[t.subject_id.isin(cid) & (t.spacy_is_punct.str.lower() != "true")].copy()
        parts.append(t.assign(part=part))
    t = pd.concat(parts, ignore_index=True)
    del parts
    t["token_id"] = pd.to_numeric(t.token_id).astype("int64")
    t["child_id"] = t.subject_id.map(cid)

    # age: recording date minus rounded date of birth
    d = pd.read_csv(DEMOGS, encoding="utf-8-sig")
    dob = dict(zip(d.subject_id, pd.to_datetime(d.date_birth_rounded, errors="coerce")))
    reg = pd.read_csv(W / "judge/r2026_2/videos_airtable_2026-12-07.csv", dtype=str, low_memory=False)
    ri = pd.read_csv(INDEX, sep="\t", dtype=str)
    rg = ri.merge(reg[["unique_video_id", "date_birth_rounded"]], left_on="rec_id", right_on="unique_video_id")
    rdob = pd.to_datetime(rg.date_birth_rounded, errors="coerce").groupby(rg.subject_id).agg(lambda s: s.dropna().mode().iloc[0] if s.notna().any() else pd.NaT)
    subs = sorted(cid)
    both = [s for s in subs if pd.notna(dob.get(s)) and pd.notna(rdob.get(s))]
    use = {s: dob[s] if pd.notna(dob.get(s)) else rdob.get(s) for s in subs}
    print(f"children in the key {len(subs)}; date of birth in demogs {sum(pd.notna(dob.get(s)) for s in subs)}, from the registry instead {sum(pd.isna(dob.get(s)) and pd.notna(rdob.get(s)) for s in subs)}, "
          f"missing {sum(pd.isna(use[s]) for s in subs)}; the two sources agree for {sum(dob[s] == rdob[s] for s in both)} of {len(both)}")
    v = t[["video_id", "subject_id"]].drop_duplicates()
    v["age_days"] = (pd.to_datetime(v.video_id.str.split("_").str[1], errors="coerce") - v.subject_id.map(use)).dt.days
    print(f"recordings {len(v)}; without an age {int(v.age_days.isna().sum())}; with a negative age {int((v.age_days < 0).sum())}")
    t = t.merge(v[["video_id", "age_days"]], on="video_id")
    n0 = len(t)
    t = t[t.age_days.notna() & (t.age_days >= 0) & t.spacy_token_text.notna()].copy()
    print(f"tokens of key children {n0}; dropped for no age or no text {n0 - len(t)}")
    t["age_month"] = month(t.age_days)
    t = tag_verbs(t, whitelist, over)
    t["is_child"] = t.speaker == "KCHI"

    lay = pd.read_parquet(LAYER, columns=["video_id", "token_id", "target_child_said", "speaker"]).rename(columns={"speaker": "heard"})
    lay = lay[lay.target_child_said.notna()]
    ch = t[t.is_child].merge(lay, on=["video_id", "token_id"], how="left", validate="one_to_one")
    ch["judged"] = ch.target_child_said.notna()
    ch["acc50"], ch["acc90"] = ch.target_child_said >= 50, ch.target_child_said >= 90
    print(f"child-labelled tokens {len(ch)}, judged {int(ch.judged.sum())} ({ch.judged.mean():.1%}), accepted at 50 {int(ch.acc50.sum())}, at 90 {int(ch.acc90.sum())}; children {ch.child_id.nunique()}")

    cv = ch[ch.ok]
    g = cv.groupby(KEY + ["lemma"])
    counts = g.agg(n_labelled=("ok", "size"), n_judged=("judged", "sum"), n_acc50=("acc50", "sum"), n_acc90=("acc90", "sum")).reset_index()
    rec = cv[cv.acc50].groupby(KEY + ["lemma"]).video_id.nunique().rename("n_rec_acc50").reset_index()
    counts = counts.merge(rec, on=KEY + ["lemma"], how="left").fillna({"n_rec_acc50": 0}).astype({"n_judged": int, "n_acc50": int, "n_acc90": int, "n_rec_acc50": int})
    forms = cv[cv.lemma.isin(irregular) & (cv.form.isin(legit) | cv.form.isin(over))].groupby(KEY + ["form", "lemma"]).agg(n_labelled=("ok", "size"), n_acc50=("acc50", "sum")).reset_index()
    rej = cv[cv.judged & ~cv.acc50].assign(heard=lambda d: d.heard.map(HEARD).fillna("none_or_unclear")).groupby(KEY + ["lemma", "heard"]).size().rename("n").reset_index()
    inp = t[~t.is_child & t.ok].groupby(["child_id", "lemma"]).size().rename("n").reset_index()

    hrs = (t.assign(end=pd.to_numeric(t.token_end_time, errors="coerce")).groupby(KEY + ["video_id"]).end.max().groupby(KEY).sum() / 3600).rename("hours_lb")
    tot = pd.DataFrame({"n_recordings": t.groupby(KEY).video_id.nunique(), "hours_lb": hrs.round(3)})
    c = ch.groupby(KEY).agg(n_tokens_labelled=("ok", "size"), n_tokens_judged=("judged", "sum"), n_tokens_acc50=("acc50", "sum"), n_verb_labelled=("ok", "sum"))
    c["n_verb_acc50"] = cv[cv.acc50].groupby(KEY).size()
    c["n_verb_acc90"] = cv[cv.acc90].groupby(KEY).size()
    c["n_recordings_child"] = ch.groupby(KEY).video_id.nunique()
    tot = tot.join(c).fillna(0).reset_index()
    for col in tot.columns.difference(KEY + ["hours_lb"]):
        tot[col] = tot[col].astype(int)
    home = pd.read_csv(W / "listening/batch4/key.csv", usecols=["child_id", "home"]).drop_duplicates("child_id").set_index("child_id").home
    tot["multi_child_home"] = tot.child_id.map((home == "multi").astype("Int64"))
    tot = tot[KEY + ["n_tokens_labelled", "n_tokens_judged", "n_tokens_acc50", "n_verb_labelled", "n_verb_acc50", "n_verb_acc90", "n_recordings", "n_recordings_child", "hours_lb", "multi_child_home"]]

    # disclosure checks: only whitelisted lemmas and known verb forms, only pseudonyms
    for f in (counts, forms, rej, inp):
        assert set(f.lemma) <= whitelist and set(f.child_id) <= set(cid.values())
    assert set(forms.form) <= legit | set(over)
    files = {"child_verb_counts.csv": counts, "child_verb_forms.csv": forms, "child_totals.csv": tot, "rejected_verb_counts.csv": rej, "input_verb_counts.csv": inp}
    for name, f in files.items():
        f.to_csv(out / name, index=False)

    # the two numbers the hand-off asks for
    young = tot[tot.age_month <= 12].groupby("child_id")[["n_verb_labelled", "n_verb_acc50", "hours_lb"]].sum()
    young = young[young.hours_lb >= 1]
    q = lambda s: [round(float(z), 2) for z in s.quantile([0, .25, .5, .75, 1])]
    leak = dict(children_with_an_hour_or_more=int(len(young)), hours=round(float(young.hours_lb.sum()), 1),
                accepted_verb_tokens_per_hour_pooled=round(float(young.n_verb_acc50.sum() / young.hours_lb.sum()), 2),
                labelled_verb_tokens_per_hour_pooled=round(float(young.n_verb_labelled.sum() / young.hours_lb.sum()), 2),
                accepted_per_hour_by_child_min_quartiles_max=q(young.n_verb_acc50 / young.hours_lb), labelled_per_hour_by_child_min_quartiles_max=q(young.n_verb_labelled / young.hours_lb))
    ad = pd.read_csv(W / "cdi_admins_raw.csv")
    ws = ad[ad.subject_num.isin(key.subject_num) & (ad.form == "WS")].assign(child_id=lambda z: z.subject_num.map(dict(zip(key.subject_num, key.child_id))))[["child_id", "age_month"]].drop_duplicates()
    j = ws.merge(tot[KEY + ["n_verb_acc50"]].rename(columns={"age_month": "m"}), on="child_id")
    j = j[(j.m - j.age_month).abs() <= 2].groupby(KEY).n_verb_acc50.sum()
    j = ws.set_index(KEY).join(j).fillna(0).n_verb_acc50
    paired = dict(ws_administrations=int(len(j)), children=int(ws.child_id.nunique()), window="months of age within 2 of the administration's",
                  with_500_or_more=int((j >= 500).sum()), with_1000_or_more=int((j >= 1000).sum()), with_2000_or_more=int((j >= 2000).sum()),
                  children_with_a_1000_administration=int(j[j >= 1000].index.get_level_values(0).nunique()))
    old = ch[(ch.part == "2026.1") & (ch.child_id != "bv13")]
    manifest = dict(
        made=datetime.date.today().isoformat(), release="BabyView 2026.2 (2026.1 recordings with corrected speaker labels, plus new recordings)",
        script="docs/babyview/47_verb_export_v2.py", judge="annotations/child_speech (gemini-4-argon, one pass)", cutoffs=[50, 90],
        sources={os.path.basename(p): md5(p) for p in (FIX1, NEW, LAYER)},
        n_children=int(ch.child_id.nunique()), n_child_months=int(len(tot)), n_recordings=int(t.video_id.nunique()), hours_lb=round(float(tot.hours_lb.sum()), 1),
        n_child_tokens_labelled=int(len(ch)), n_child_tokens_judged=int(ch.judged.sum()), n_child_tokens_acc50=int(ch.acc50.sum()),
        n_child_verb_tokens_whitelist_labelled=int(cv.shape[0]), n_child_verb_tokens_whitelist_acc50=int(cv.acc50.sum()), n_child_verb_tokens_whitelist_acc90=int(cv.acc90.sum()),
        by_part={p: dict(labelled=int(len(z)), verb_labelled=int(z.ok.sum()), verb_acc50=int((z.ok & z.acc50).sum())) for p, z in ch.groupby("part")},
        comparison_with_first_export=dict(first_export=dict(n_child_tokens=902201, n_child_verb_tokens_whitelist=168273),
                                          here_2026_1_recordings_same_23_children=dict(n_child_tokens=int(len(old)), n_child_verb_tokens_whitelist=int(old.ok.sum()))),
        rows={k: int(len(f)) for k, f in files.items()},
        leak_floor_12_months_and_under=leak, paired_administrations=paired,
        part_of_speech_used=True,
        notes=["n_labelled = tokens labelled as the key child (corrected labels); n_judged = of those, tokens the judge scored; n_acc50 / n_acc90 = scored at least 50 / 90",
               "n_rec_acc50 = distinct recordings with at least one token scored 50 or more",
               "rejected_verb_counts.heard = who the judge heard for tokens scored under 50",
               "hours_lb = sum over recordings of the last word's end time (a lower bound), all speakers; n_recordings counts recordings with any word, n_recordings_child those with a child-labelled word",
               "multi_child_home = 1 if a tenth or more of child speech in the pilot 2 voice-type rerun is another child (2026.1 recordings); blank if the child was not in that pilot",
               "bv13 is in the key but was not in the first export (no date of birth in demogs.csv); its age here uses the registry's rounded date of birth",
               "human validation of the judge covers 18 months and over, 2026.1 recordings only"])
    json.dump(manifest, open(out / "manifest.json", "w"), indent=2)
    print(json.dumps({k: manifest[k] for k in manifest if k not in ("notes", "sources")}, indent=1))


if __name__ == "__main__":
    main()
