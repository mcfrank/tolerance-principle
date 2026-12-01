"""Shared code for the BabyView paper's hand annotations: read the sheets, find the same snippets
in 2026.1, and class ASR words against the coders' text. Used by 27 to 30."""

import re
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter

import numpy as np
import pandas as pd

OUT = "/ccn2b/dataset/babyview/2026.1/outputs/"
AD = {"FEM", "MAL"}

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def _col(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path):
    """Return {sheet name: DataFrame of strings}, first row as header."""
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    out = {}
    for s in wb.find("m:sheets", NS):
        target = rels[s.get("{%s}id" % NS["r"])].lstrip("/")
        target = target if target.startswith("xl/") else "xl/" + target
        rows = []
        for row in ET.fromstring(z.read(target)).iter("{%s}row" % NS["m"]):
            vals = {}
            for c in row.findall("m:c", NS):
                v, t = c.find("m:v", NS), c.get("t")
                if t == "s" and v is not None:
                    x = shared[int(v.text)]
                elif t == "inlineStr":
                    x = "".join(e.text or "" for e in c.iter("{%s}t" % NS["m"]))
                else:
                    x = v.text if v is not None else ""
                vals[_col(c.get("r"))] = x
            rows.append(vals)
        if not rows:
            continue
        width = max(max(r) for r in rows if r) + 1
        grid = [[r.get(i, "") for i in range(width)] for r in rows]
        head = [h if h else f"col{i}" for i, h in enumerate(grid[0])]
        out[s.get("name")] = pd.DataFrame(grid[1:], columns=head)
    return out


def words(s):
    """Lowercase word list of a transcript cell; bracketed codes and punctuation dropped."""
    s = re.sub(r"\[.*?\]|\(.*?\)|<.*?>", " ", str(s).lower())
    return re.findall(r"[a-z]+(?:'[a-z]+)?", s)


def norm(s):
    return s.astype(str).str.replace(r"\.(MP4|mp4|csv)$", "", regex=True).str.strip()


def who(h):
    return {"KCHI": "key", "CHI": "other child", "FEM": "adult", "MAL": "adult"}.get(h, "no speaker")


def rows_of(x):
    return [dict(on=r.start_time, off=r.end_time, human=r.human, cnt=Counter(r.hum), n=len(r.hum)) for r in x.itertuples()]


def classify(hyp, rows, tol):
    """hyp: list of (word, lo, hi, label), times in s (lo == hi for a word with one time).
    rows: from rows_of. Returns one class per hyp word, and counts of key-child reference
    words by the label of the hyp word that matched them. Classes are in 27_gold_content.py."""
    out, hit = [], Counter()
    for i in np.argsort([(h[1] + h[2]) / 2 for h in hyp], kind="stable"):
        wd, lo, hi, lab = hyp[i]
        best, bd = None, None
        for r in rows:
            if r["cnt"][wd] > 0:
                d = 0.0 if (lo < r["off"] and hi >= r["on"]) else max(r["on"] - hi, lo - r["off"])
                if d <= tol and (bd is None or d < bd):
                    best, bd = r, d
        if best is not None:
            best["cnt"][wd] -= 1
            w_ = who(best["human"])
            if w_ == "key":
                hit[lab] += 1
            out.append((i, "correct" if w_ == "key" else w_ if w_ == "no speaker" else w_ + " said it"))
            continue
        inside = [r for r in rows if lo < r["off"] and hi >= r["on"]]
        hs = {who(r["human"]) for r in inside}
        if "key" in hs:
            out.append((i, "wrong word" if any(r["n"] > 0 for r in inside if r["human"] == "KCHI") else "babble"))
        elif "other child" in hs:
            out.append((i, "in other child speech"))
        elif "adult" in hs:
            out.append((i, "in adult speech"))
        elif inside:
            out.append((i, "no speaker"))
        else:
            out.append((i, "outside"))
    return [c for _, c in sorted(out)], hit


def load_gold(G):
    """Both annotation sheets as one table: one row per coded utterance, with word lists (asr, hum),
    speaker labels (old = 2024 classifier, human = coder), age, child and the snippet window."""
    d1 = read_xlsx(G / "r1" / "sampled_transcripts.xlsx")["all_extract"]
    d1 = d1[d1.annotate_speaker.str.strip() != ""].copy()
    d1["file"] = norm(d1.filename).replace("", np.nan).ffill()
    S1 = pd.read_csv(G / "sample_r1.csv", dtype=str)
    S1["file"] = norm(S1.filename)
    d1 = d1.merge(S1[["file", "sub_id", "age_during_video", "start_time", "end_time"]].rename(
        columns={"start_time": "w0", "end_time": "w1"}), on="file", how="left")
    d1["age"], d1["child"], d1["rnd"] = d1.age_during_video.astype(float), d1.sub_id, 1
    d2 = read_xlsx(G / "r2" / "ccn_sampled_transcripts.xlsx")["ccn_sampled_transcripts"]
    d2 = d2[d2.annotate_speaker.str.strip() != ""].copy()
    d2["file"] = norm(d2.file)
    S2 = pd.read_csv(G / "sample_r2.csv", dtype=str)
    S2["file"] = norm(S2.filename)
    d2 = d2.merge(S2[["file", "subject_id", "age_in_days_during_video", "start_time", "end_time"]].rename(
        columns={"start_time": "w0", "end_time": "w1"}).drop_duplicates("file"), on="file", how="left")
    d2["age"], d2["child"], d2["rnd"] = d2.age_in_days_during_video.astype(float) / 30.44, "r2_" + d2.subject_id.astype(str), 2
    cols = ["rnd", "file", "start_time", "end_time", "text", "speaker", "annotate_text", "annotate_speaker", "age", "child", "w0", "w1"]
    d = pd.concat([d1[cols], d2[cols]], ignore_index=True)
    print(f"rows: round 1 {len(d1)} (age found for {d1.age.notna().sum()}), round 2 {len(d2)} (age found for {d2.age.notna().sum()})")
    d = d[d.age.notna()].copy()
    for c in ["start_time", "end_time", "w0", "w1"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d["asr"], d["hum"] = d.text.map(words), d.annotate_text.map(words)
    d["grp"] = np.where(d.age <= 18, "18 months or less", "over 18 months")
    d["human"], d["old"] = d.annotate_speaker.str.strip(), d.speaker.str.strip()
    return d, d1, S1


def video_words(d):
    """Map the old snippet file names to 2026.1 video ids (through the Airtable export) and load
    the 2026.1 tokens of those videos. Returns ({file: video_id}, {video_id: token table})."""
    A = pd.read_csv(OUT + "videos_airtable_2026-07-24.csv", dtype=str, low_memory=False)
    A["sid8"] = A.subject_id.astype(str).str.extract(r"(\d+)")[0].str.zfill(8)
    name2rec = {}
    for c in ["supersed_gcp_name_dec24", "superseded_gcp_name_feb25"]:
        x = A[A[c].notna()].assign(nm=lambda q: norm(q[c])).drop_duplicates("nm", keep=False)
        name2rec.update(dict(zip(x.nm, x.record_id)))
    k2 = A.drop_duplicates(["sid8", "gopro_video_id"], keep=False).set_index(["sid8", "gopro_video_id"]).record_id
    R = pd.read_csv(OUT + "release_index.tsv", sep="\t", dtype=str).drop_duplicates("rec_id", keep=False).set_index("rec_id").video_id
    files = pd.DataFrame({"file": d.file.unique()})
    files["rec"] = files.file.map(name2rec)
    fb = files.rec.isna()
    parts = files.file.str.split("_")
    files.loc[fb, "rec"] = [k2.get((p[0].zfill(8), p[1])) if len(p) > 1 else None for p in parts[fb]]
    files["video_id"] = files.rec.map(R)
    t = pd.read_csv(OUT + "merged_transcripts_parsed.csv",
                    usecols=["video_id", "token_id", "token", "token_start_time", "token_end_time", "speaker"],
                    dtype={"video_id": str, "token": str, "speaker": str}, low_memory=False)
    t = t[t.video_id.isin(set(files.video_id.dropna()))].drop_duplicates(["video_id", "token_id"])
    for c in ["token_start_time", "token_end_time"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    t = t.dropna(subset=["token_start_time", "token_end_time"])
    t["mid"] = (t.token_start_time + t.token_end_time) / 2
    t["lab"] = t.speaker.fillna("NA").replace({"OCH": "CHI", "unknown": "NA"})
    tv = {v: x for v, x in t.groupby("video_id")}
    vid = {f: v for f, v in zip(files.file, files.video_id) if v in tv}
    print(f"snippets {len(files)}: mapped to a 2026.1 video {files.video_id.notna().sum()}, with a 2026.1 transcript {len(vid)}")
    return vid, tv
