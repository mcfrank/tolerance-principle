"""Batch 5: listening clips for a hand-check of rarely accepted words (vocab-correct request).

Run on ccn2. Prints aggregates only; the sheet and key hold words and ids and stay private.

The vocab-correct project sampled, for six children in single-child homes, lemmas with one or
two judge-accepted tokens between 12 months and the child's last CDI (handcheck_sample.csv:
child_id, score_group, lemma_group, lemma, export_lemma, age_month, n_accepted, lemma_tokens,
last_cdi_month). This finds those tokens and cuts one clip per token.

  1. Recover recording and token ids for the vocab-correct token table (v4/tokens.csv), which
     dropped them: rebuild its row filter on the hand-off table it was made from and check that
     the two tables agree row by row.
  2. Re-run the vocab-correct export rule (v6: lexicon lemma, multi-word joins, month =
     int(age_days / 30.44), accepted = score 50 or more on every piece) keeping the ids, and
     check each sampled child x month x lemma has exactly n_accepted tokens.
  3. Times from the released child_speech layer; clip = the token with --ctx seconds each side.
  4. Write clips (WAV, plus FLAC in zips for Drive), a coding sheet in random order with no
     group columns, and a private key.

Usage: python 50_handcheck_batch.py --work /data2/mcfrank/tp_babyview --sample <csv>
"""

import argparse
import collections
import os
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

LAYER = "/ccn2b/dataset/babyview/2026.2/outputs/annotations/child_speech/child_speech_2026.2.parquet"
SAME = ["child_id", "age_days", "speaker"]
BANDS = (20.0, 50.0, 80.0)
ZIP_MAX = 4.0e6


def locate(rows, want, E, lexicon, forms, joins):
    """Accepted target-child tokens for the wanted (child, month, lemma) keys, by the export's own rule."""
    found = collections.defaultdict(list)
    for pieces, joined_lemma, _ in E.joined(rows, joins, "spacy_token_text", SAME):
        r = pieces[0]
        if r["speaker"] != "KCHI":
            continue
        form = (r["spacy_token_text"] or "").lower().strip()
        lem = joined_lemma or E.resolve((r["spacy_token_lemma"] or "").lower().strip(), form, lexicon, forms)
        if lem is None:
            continue
        key = (r["child_id"], int(float(r["age_days"]) / 30.44), lem)
        if key in want and min(E.band_of(x["kchi_score"], BANDS) for x in pieces) >= 3:
            found[key].append(pieces)
    return found


def pack(files, dest, stem, limit=ZIP_MAX):
    """Zip files (stored, under their folder name) into parts of at most `limit` bytes; returns the zip paths."""
    parts, cur, size = [], [], 0
    for f in files:
        s = f.stat().st_size
        if cur and size + s > limit:
            parts.append(cur)
            cur, size = [], 0
        cur.append(f)
        size += s
    parts.append(cur)
    out = []
    for i, p in enumerate(parts, 1):
        z = dest / f"{stem}_part{i:02d}of{len(parts):02d}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:
            for f in p:
                zf.write(f, f"{f.parent.name}/{f.name}")
        out.append(z)
    return out


def selftest(tmp):
    class E:
        joined = staticmethod(lambda rows, joins, word, same: (([r], None, 1) for r in rows))
        resolve = staticmethod(lambda lem, form, lexicon, forms: lem if lem in lexicon else None)
        band_of = staticmethod(lambda s, b: 0 if s == "" else 1 + sum(float(s) >= x for x in b))
    row = lambda sp, lem, sc, i: dict(child_id="c", age_days="400", speaker=sp, spacy_token_text=lem, spacy_token_lemma=lem, kchi_score=sc, token_id=i)
    rows = [row("KCHI", "dog", "90", 1), row("KCHI", "dog", "40", 2), row("FEM", "dog", "", 3), row("KCHI", "cat", "50", 4), row("KCHI", "zzz", "99", 5)]
    f = locate(iter(rows), {("c", 13, "dog"), ("c", 13, "cat"), ("c", 13, None)}, E, {"dog", "cat"}, {}, {})
    assert [p[0]["token_id"] for p in f[("c", 13, "dog")]] == [1] and len(f[("c", 13, "cat")]) == 1 and len(f) == 2
    fs = []
    for i in range(5):
        p = tmp / "clips" / f"t{i}.bin"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 100)
        fs.append(p)
    zs = pack(fs, tmp, "t", limit=250)
    assert [len(zipfile.ZipFile(z).namelist()) for z in zs] == [2, 2, 1] and zipfile.ZipFile(zs[0]).namelist()[0] == "clips/t0.bin"
    for p in fs + zs:
        p.unlink()
    (tmp / "clips").rmdir()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--sample", type=Path, required=True)
    ap.add_argument("--vc", type=Path, default=Path("/data2/mcfrank/vocab_correct"))
    ap.add_argument("--ctx", type=float, default=5.0)
    ap.add_argument("--double", type=int, default=100)
    ap.add_argument("--seed", type=int, default=20261211)
    a = ap.parse_args()
    os.umask(0o077)
    B = a.work / "listening" / "batch5"
    for d in ["clips", "flac/clips", "zips", "selftest"]:
        (B / d).mkdir(parents=True, exist_ok=True)
    selftest(B / "selftest")
    (B / "selftest").rmdir()
    rng = np.random.default_rng(a.seed)

    print("== 1. Ids for the vocab-correct token table ==")
    T = a.work / "judge" / "full_2026_2" / "handoff_vocab" / "tokens_2026.2_judged.csv"
    cols = ["speaker", "spacy_token_text", "spacy_token_lemma", "kchi_score"]
    t = pd.read_csv(T, usecols=["video_id", "token_id", "spacy_is_punct"] + cols, dtype=str)
    t = t[t.spacy_is_punct.str.lower() != "true"]
    parts = t.video_id.str.split("_", n=2, expand=True)
    key = pd.read_csv(a.vc / "v4" / "id_key.csv")
    t = t[parts[0].str.lstrip("S").astype(int).isin(set(key.subject_num.astype(int))) & pd.to_datetime(parts[1], errors="coerce").notna()]
    tok = pd.read_csv(a.vc / "v4" / "tokens.csv", dtype=str, keep_default_na=False, na_filter=False)
    same_rows = len(t) == len(tok)
    agree = {c: bool((t[c].fillna("").to_numpy() == tok[c].to_numpy()).all()) for c in cols} if same_rows else {}
    print(f"hand-off rows after the build's filter {len(t):,}; token table rows {len(tok):,}; columns equal row by row: {agree}")
    assert same_rows and all(agree.values()), "the token table could not be lined up with the hand-off table"
    tok["video_id"], tok["token_id"] = t.video_id.to_numpy(), t.token_id.to_numpy()
    del t

    print("\n== 2. The sampled tokens ==")
    s = pd.read_csv(a.sample, dtype=str, keep_default_na=False)
    s["age_month"], s["n_accepted"] = s.age_month.astype(float).astype(int), s.n_accepted.astype(int)
    want = set(zip(s.child_id, s.age_month, s.export_lemma))
    assert len(want) == len(s)
    sys.path.insert(0, str(a.vc / "v6"))
    import export_babyview_counts as E
    lexicon, forms = E.load_lexicon(a.vc / "v4" / "lexicon.csv"), E.load_forms(a.vc / "v4" / "childes_form_stem.csv")
    joins = E.load_joins(a.vc / "v6" / "token_joins.csv", lexicon)
    use = ["child_id", "age_days", "video_id", "token_id"] + cols
    rows = (dict(zip(use, v)) for v in zip(*[tok[c].to_numpy() for c in use]))
    found = locate(rows, want, E, lexicon, forms, joins)
    s["n_found"] = [len(found[k]) for k in zip(s.child_id, s.age_month, s.export_lemma)]
    print(f"sample rows {len(s)}, tokens asked for {s.n_accepted.sum()}; rows where the tokens found equal n_accepted: {(s.n_found == s.n_accepted).sum()}; tokens found {s.n_found.sum()}")
    assert (s.n_found == s.n_accepted).all(), "sampled tokens not all found"
    out = []
    for r in s.itertuples():
        for pieces in found[(r.child_id, r.age_month, r.export_lemma)]:
            out.append(dict(child_id=r.child_id, score_group=r.score_group, lemma_group=r.lemma_group, lemma=r.lemma, export_lemma=r.export_lemma, age_month=r.age_month,
                            lemma_tokens=r.lemma_tokens, video_id=pieces[0]["video_id"], token_ids="+".join(x["token_id"] for x in pieces), n_pieces=len(pieces),
                            word=" ".join((x["spacy_token_text"] or "").strip() for x in pieces), score=min(float(x["kchi_score"]) for x in pieces)))
    p = pd.DataFrame(out)
    assert p.groupby("video_id").ngroups and (p.token_ids.str.split("+").str.len() == p.n_pieces).all()

    lay = pd.read_parquet(LAYER, columns=["video_id", "token_id", "token_start_time", "token_end_time", "part"], filters=[("video_id", "in", sorted(set(p.video_id)))])
    tm = {(v, str(i)): (x, y, q) for v, i, x, y, q in zip(lay.video_id, lay.token_id, lay.token_start_time, lay.token_end_time, lay.part)}
    tt = [[tm[(r.video_id, i)] for i in r.token_ids.split("+")] for r in p.itertuples()]
    p["on"], p["off"], p["part"] = [min(x[0] for x in g) for g in tt], [max(x[1] for x in g) for g in tt], [g[0][2] for g in tt]
    roots = [a.work / "mp3_2026_2", Path("/ccn2b/dataset/babyview/2026.1/mp3"), Path("/ccn2b/dataset/babyview/2026.2/mp3")]
    src = lambda v: next((str(f) for f in (r / v.split("_")[0] / f"{v}.mp3" for r in roots) if f.exists()), None)
    p["mp3"] = p.video_id.map(src)
    print(f"clips {len(p)}: recordings {p.video_id.nunique()}, children {p.child_id.nunique()}; multi-word tokens {(p.n_pieces > 1).sum()}; by release part {p.part.value_counts().to_dict()}; audio found for {int(p.mp3.notna().sum())}")
    print("by group (tokens):", p.groupby(["score_group", "lemma_group", "lemma_tokens"]).size().to_dict())
    print(f"age in months (min/25/50/75/max): {np.percentile(p.age_month, [0, 25, 50, 75, 100]).tolist()}; under 18 months: {(p.age_month < 18).sum()}; judge score 90 or more: {(p.score >= 90).mean():.0%}; "
          f"word length in seconds (25/50/75th): {np.round(np.percentile(p.off - p.on, [25, 50, 75]), 2).tolist()}")
    assert p.mp3.notna().all()

    print("\n== 3. Clips, sheet and key ==")
    p = p.sample(frac=1, random_state=a.seed).reset_index(drop=True)
    p["clip_id"] = [f"h{i:03d}" for i in range(1, len(p) + 1)]
    p["clip_start"], p["clip_end"] = (p.on - a.ctx).clip(lower=0), p.off + a.ctx

    def cut(r):
        wav, flac = B / "clips" / f"{r.clip_id}.wav", B / "flac" / "clips" / f"{r.clip_id}.flac"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{r.clip_start:.3f}", "-to", f"{r.clip_end:.3f}", "-i", r.mp3, "-ac", "1", "-ar", "16000", str(wav)], check=True)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(wav), str(flac)], check=True)

    with ThreadPoolExecutor(12) as ex:
        list(ex.map(cut, p.itertuples()))
    dbl = np.zeros(len(p), bool)
    dbl[rng.choice(len(p), a.double, replace=False)] = True
    pd.DataFrame({"clip_id": p.clip_id, "file": "clips/" + p.clip_id + ".flac", "target_start_s": (p.on - p.clip_start).round(2), "target_end_s": (p.off - p.clip_start).round(2),
                  "double_code": dbl, "speaker": "", "speech_type": "", "asr_word": p.word, "word_match": "", "repeats_adult": "", "coder": "", "notes": ""}).to_csv(B / "sheet.csv", index=False)
    p.assign(double_code=dbl)[["clip_id", "child_id", "score_group", "lemma_group", "lemma", "export_lemma", "age_month", "lemma_tokens", "video_id", "token_ids", "n_pieces", "word",
                               "score", "part", "on", "off", "double_code"]].to_csv(B / "key.csv", index=False)
    for z in (B / "zips").glob("*.zip"):
        z.unlink()
    zs = pack(sorted((B / "flac" / "clips").glob("h*.flac")), B / "zips", "batch5_clips")
    sz = lambda fs: sum(f.stat().st_size for f in fs) / 1e6
    secs = float((p.clip_end - p.clip_start).sum())
    print(f"clips {len(p)}, double-coded {int(dbl.sum())}; audio {secs / 60:.0f} minutes; WAV {sz((B / 'clips').glob('h*.wav')):.0f} MB, FLAC {sz((B / 'flac' / 'clips').glob('h*.flac')):.0f} MB "
          f"in {len(zs)} zips (largest {max(z.stat().st_size for z in zs) / 1e6:.1f} MB)")
    print("double-coded by group:", p[dbl].groupby(["score_group", "lemma_group"]).size().to_dict())


if __name__ == "__main__":
    main()
