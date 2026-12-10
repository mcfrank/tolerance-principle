"""Land the child_speech judge layer in the 2026.2 release tree. Runs on ccn2; prints aggregates only.

  stage   build the layer in scratch (judge/full_2026_2/land/child_speech/) from the pass outputs
  land    copy the staged layer (plus README.md placed there by hand) into
          <release>/outputs/annotations/child_speech/, verify md5s, and add MANIFEST.tsv rows

Never writes through a symlink: the target folder must be new and every path component real.
"""
import datetime
import glob
import hashlib
import json
import os
import shutil
import sys

import pandas as pd

W = "/data2/mcfrank/tp_babyview/judge/full_2026_2"
STAGE = f"{W}/land/child_speech"
RELEASE = "/ccn2b/dataset/babyview/2026.2"
LAYER = "outputs/annotations/child_speech"
PARTS = {
    "2026.1": "/data2/tanawm/bv2026.1/relabel/fixed/merged_transcripts_parsed_2026.1.csv",
    "new": "/data2/tanawm/bv2026.2/transcription/fixed/merged_transcripts_parsed.csv",
}
KEY = ["video_id", "token_id"]


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def stage():
    os.makedirs(f"{STAGE}/raw", exist_ok=True)
    d = []
    for part in PARTS:
        x = pd.read_parquet(f"{W}/argon_k8_{part}.parquet")
        x.insert(2, "part", part)
        d.append(x)
    d = pd.concat(d, ignore_index=True)
    assert not d.duplicated(KEY).any()
    d["accept"] = d.accept.astype("boolean")
    d["target_child_said"] = d.target_child_said.astype("Int16")
    d = d.sort_values(KEY).reset_index(drop=True)
    d.to_parquet(f"{STAGE}/child_speech_2026.2.parquet", index=False)
    back = pd.read_parquet(f"{STAGE}/child_speech_2026.2.parquet")
    assert len(back) == len(d) and back.target_child_said.notna().sum() == d.target_child_said.notna().sum()

    usage = {p: json.load(open(f"{W}/usage_argon_k8_{p}.json")) for p in PARTS}
    tot = {k: sum(u[k] for u in usage.values())
           for k in ["words_in_frame", "words_judged", "calls", "failed_calls", "tokens_in", "tokens_out"]}
    tot["usd"] = round(sum(u["usd"] for u in usage.values()), 2)
    tot.update(model=usage["new"]["model"], price_per_million_in_out=usage["new"]["price_per_million_in_out"],
               parts=usage)
    json.dump(tot, open(f"{STAGE}/usage_child_speech_2026.2.json", "w"), indent=1)

    for part in PARTS:
        files = sorted(glob.glob(f"{W}/argon_k8_{part}.*of*.jsonl")) + [
            f"{W}/frame_{part}.csv.gz", f"{W}/frame_{part}.counts.json", f"{W}/usage_argon_k8_{part}.json"]
        for f in files:
            shutil.copy2(f, f"{STAGE}/raw/{os.path.basename(f)}")
    src = {p: {"path": f, "bytes": os.path.getsize(f), "md5": md5(f),
               "mtime": datetime.date.fromtimestamp(os.path.getmtime(f)).isoformat()} for p, f in PARTS.items()}
    json.dump(src, open(f"{STAGE}/raw/source_transcripts.json", "w"), indent=1)
    print("STAGED rows", len(d), "judged", int(d.target_child_said.notna().sum()),
          "accepted", int(d.accept.fillna(False).sum()), "recordings", d.video_id.nunique())
    print("columns", {c: str(t) for c, t in d.dtypes.items()})
    print("by part", d.groupby("part").size().to_dict())
    print("sources", json.dumps(src))
    print("usage", json.dumps({k: v for k, v in tot.items() if k != "parts"}))
    for f in sorted(glob.glob(f"{STAGE}/**", recursive=True)):
        if os.path.isfile(f):
            print(f"  {os.path.relpath(f, STAGE):45s} {os.path.getsize(f):>12,d}")


def land():
    dest = f"{RELEASE}/{LAYER}"
    assert os.path.realpath(RELEASE) == RELEASE, "release root is reached through a link"
    assert os.path.realpath(f"{RELEASE}/outputs") == f"{RELEASE}/outputs", "outputs is a link"
    assert os.path.exists(f"{STAGE}/README.md"), "put the layer README in the staging folder first"
    assert not os.path.lexists(dest), "layer folder already exists; not overwriting"
    ann = os.path.dirname(dest)
    assert not os.path.islink(ann)
    old = os.umask(0o002)
    os.makedirs(f"{dest}/raw")
    rows = []
    today = datetime.date.today().isoformat()
    for f in sorted(glob.glob(f"{STAGE}/**", recursive=True)):
        if not os.path.isfile(f):
            continue
        rel = os.path.relpath(f, STAGE)
        out = f"{dest}/{rel}"
        shutil.copyfile(f, out)
        os.chmod(out, 0o664)
        a, b = md5(f), md5(out)
        assert a == b and os.path.getsize(out) == os.path.getsize(f), rel
        rows.append((f"{LAYER}/{rel}", os.path.getsize(out), b, today))
    for dd in [ann, dest, f"{dest}/raw"]:
        os.chmod(dd, 0o2775)
    os.umask(old)
    man = f"{RELEASE}/outputs/MANIFEST.tsv"
    have = {l.split("\t")[0] for l in open(man).read().splitlines()}
    assert not have & {r[0] for r in rows}
    text = open(man).read()
    with open(man, "a") as fh:
        if not text.endswith("\n"):
            fh.write("\n")
        for r in rows:
            fh.write("\t".join(map(str, r)) + "\n")
    print("LANDED", len(rows), "files,", sum(r[1] for r in rows), "bytes; manifest rows added:", len(rows))
    for r in rows:
        print(f"  {r[0]:75s} {r[1]:>12,d}")


if __name__ == "__main__":
    {"stage": stage, "land": land}[sys.argv[1]]()
