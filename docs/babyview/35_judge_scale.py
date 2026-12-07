"""Pass 1 at scale: a Gemini model judges child-labelled words, many calls in parallel.

Run on ccn2 with the condaenv python. Sends about 6 s of audio per word, and the ASR word, to
Vertex AI (inputs are not used for training; do NOT use the AI Studio endpoint). Audio is cut
in memory, so nothing is written but the answers. Settings follow AUDIT.md: 3 s either side,
informed prompt, a 0-100 confidence that the target child said the word.

  --build-frame   write <work>/judge/frame.csv.gz: every word 2026.1 labels as the key child,
                  for all children (item, video_id, token_id, on, off, word), in a fixed
                  shuffled order
  otherwise       judge --limit words of --items starting at --offset, with --workers calls in
                  flight and --per-call words in each call. Resumable: items already answered
                  in the output are skipped.

Output (private): <out>/<tag>.jsonl, one row per word (item, conf, speaker, said, error; plus
`other` with --ask-other), and
<out>/<tag>.stats.json (calls, tokens, time, errors by kind). Prints counts only.

Usage:
  source ~/.secrets/vlm-headcam.env
  python 35_judge_scale.py --work . --items judge/frame.csv.gz --out judge/run --limit 600 --workers 48
"""

import argparse
import importlib
import json
import os
import random
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
BV = "/ccn2b/dataset/babyview/2026.1"
QVK = (
    "You will hear {n} separate clips, each introduced by its number. In each clip an automatic transcript "
    "placed one word at the time shown (seconds from the start of that clip). It may be wrong about the word, "
    "and it does not say who spoke. Judge each clip on its own. For each clip give:\n"
    "- n: the number of the clip.\n"
    "- speaker: who is speaking at that time. {speakers}.\n"
    "- said: YES if that word, or a recognisable child form of it, was said at about that time by anyone; NO "
    "if not; UNCLEAR.\n"
    "- target_child_said: a whole number from 0 to 100, your probability that the TARGET CHILD said this word "
    "at about this time."
)
QO = (  # optional extra question (--ask-other), piloted 2026-12-07
    "\n- other_child: a whole number from 0 to 100, your probability that a child OTHER than the target child "
    "can be heard anywhere in this clip (a sibling or another child speaking, babbling, crying or laughing), "
    "whether or not they said the word."
)


def build_frame(W):
    t = pd.read_csv(f"{BV}/outputs/merged_transcripts_parsed.csv",
                    usecols=["video_id", "token_id", "token", "token_start_time", "token_end_time", "speaker", "spacy_is_alpha"],
                    dtype={"video_id": str, "token": str, "speaker": str}, low_memory=False)
    t = t[t.speaker == "KCHI"]
    t["alpha"] = t.spacy_is_alpha.astype(str).str.lower() == "true"
    g = t.groupby(["video_id", "token_id"], sort=False)
    w = g.agg(token=("token", "first"), on=("token_start_time", "first"), off=("token_end_time", "first"), alpha=("alpha", "any")).reset_index()
    for c in ["on", "off"]:
        w[c] = pd.to_numeric(w[c], errors="coerce")
    n0 = len(w)
    w = w[w.alpha & w.on.notna() & w.off.notna() & (w.off > w.on)]
    n1 = len(w)
    w = w[w.off - w.on <= 3]
    w["word"] = w.token.str.lower().str.strip(" .,!?\"'")
    w = w[w.word != ""]
    w["subj"] = w.video_id.str.split("_").str[0]
    have = {v: os.path.exists(f"{BV}/mp3/{v.split('_')[0]}/{v}.mp3") for v in w.video_id.unique()}
    w = w[w.video_id.map(have)]
    w["item"] = w.video_id + "|" + w.token_id.astype(str)
    w = w.sample(frac=1, random_state=7)
    (W / "judge").mkdir(exist_ok=True)
    os.chmod(W / "judge", 0o700)
    w[["item", "video_id", "token_id", "on", "off", "word"]].to_csv(W / "judge" / "frame.csv.gz", index=False)
    print(f"key-child-labelled tokens {n0}; alphabetic with times {n1}; 3 s or shorter with audio {len(w)} "
          f"({w.subj.nunique()} children, {w.video_id.nunique()} recordings; recordings without audio {sum(not x for x in have.values())})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--build-frame", action="store_true")
    ap.add_argument("--items", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--tag", default="")
    ap.add_argument("--model", default="gemini-4-argon")
    ap.add_argument("--location", default="global")
    ap.add_argument("--workers", type=int, default=32)
    ap.add_argument("--per-call", type=int, default=1)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pad", type=float, default=3.0)
    ap.add_argument("--ask-other", action="store_true", help="also ask whether another child is audible in the clip")
    a = ap.parse_args()
    if a.build_frame:
        return build_frame(a.work)
    from google import genai
    from google.genai import types
    G = importlib.import_module("29_gold_argon")
    it = pd.read_csv(a.work / a.items, keep_default_na=False, dtype={"item": str, "video_id": str, "word": str})
    it = it.iloc[a.offset:a.offset + a.limit] if a.limit else it.iloc[a.offset:]
    out = a.work / a.out
    out.mkdir(parents=True, exist_ok=True)
    tag = a.tag or f"{a.model}_k{a.per_call}"
    dest = out / f"{tag}.jsonl"
    done = set()
    if dest.exists():
        for line in open(dest):
            r = json.loads(line)
            if not r.get("error"):
                done.add(r["item"])
    it = it[~it.item.isin(done)]
    groups = [it.iloc[i:i + a.per_call] for i in range(0, len(it), a.per_call)]
    client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location=a.location,
                          http_options=types.HttpOptions(timeout=240_000))
    Answers, extra = G.Answers, ""
    if a.ask_other:
        from pydantic import BaseModel

        class AnsO(G.Ans):
            other_child: int

        class Answers(BaseModel):
            answers: list[AnsO]
        extra = QO
    cfg = types.GenerateContentConfig(system_instruction=G.INFORMED, response_mime_type="application/json",
                                      response_schema=Answers, temperature=0.0, max_output_tokens=16000)
    lock = threading.Lock()
    st = dict(calls=0, words=0, prompt=0, cached=0, out=0, thoughts=0, retries=Counter(), errors=Counter(), lat=[], cut=[])
    fh = open(dest, "a")

    def clip(r):
        a0 = max(r.on - a.pad, 0)
        b = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", f"{a0:.3f}", "-to", f"{r.off + a.pad:.3f}", "-i",
                            f"{BV}/mp3/{r.video_id.split('_')[0]}/{r.video_id}.mp3", "-ac", "1", "-ar", "16000", "-f", "wav", "-"],
                           capture_output=True).stdout
        return b, r.on - a0, r.off - a0

    def one(g):
        rows = list(g.itertuples())
        res = {r.item: dict(item=r.item, error="") for r in rows}
        try:
            t0 = time.time()
            cl = [clip(r) for r in rows]
            t1 = time.time()
            if any(len(c[0]) < 2000 for c in cl):
                raise RuntimeError("audio cut failed")
            if len(rows) == 1:
                parts = [types.Part.from_bytes(data=cl[0][0], mime_type="audio/wav"),
                         (G.QV.rstrip("\n") + extra + "\n\n" if extra else G.QV) + f'1. "{rows[0].word}" at {cl[0][1]:.1f} to {cl[0][2]:.1f} s']
            else:
                parts = [QVK.format(n=len(rows), speakers=G.SPEAKERS) + extra]
                for i, (r, c) in enumerate(zip(rows, cl), 1):
                    parts += [f'Clip {i}: "{r.word}" at {c[1]:.1f} to {c[2]:.1f} s', types.Part.from_bytes(data=c[0], mime_type="audio/wav")]
            for k in range(7):
                try:
                    g_ = client.models.generate_content(model=a.model, contents=parts, config=cfg)
                    break
                except Exception as e:
                    m = str(e)
                    kind = next((c for c in ("429", "503", "500", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE") if c in m), None)
                    if k == 6 or kind is None:
                        raise
                    with lock:
                        st["retries"][kind] += 1
                    time.sleep(min(60, 2 ** k) + random.random())
            um = g_.usage_metadata
            ans = (g_.parsed or Answers(**json.loads(g_.text))).answers
            got = {x.n: x for x in ans}
            for i, r in enumerate(rows, 1):
                if i in got:
                    res[r.item].update(conf=got[i].target_child_said, speaker=got[i].speaker, said=got[i].said)
                    if a.ask_other:
                        res[r.item]["other"] = got[i].other_child
                else:
                    res[r.item]["error"] = "no answer for this clip"
            with lock:
                st["calls"] += 1
                st["words"] += len(rows)
                st["prompt"] += um.prompt_token_count or 0
                st["cached"] += getattr(um, "cached_content_token_count", 0) or 0
                st["out"] += um.candidates_token_count or 0
                st["thoughts"] += getattr(um, "thoughts_token_count", 0) or 0
                st["lat"].append(time.time() - t1)
                st["cut"].append(t1 - t0)
        except Exception as e:
            msg = type(e).__name__ + ": " + str(e)[:100].replace("\n", " ")
            for r in rows:
                res[r.item]["error"] = msg
            with lock:
                st["errors"][msg[:60]] += 1
        with lock:
            for v in res.values():
                fh.write(json.dumps(v) + "\n")
            fh.flush()

    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as ex:
        for i, _ in enumerate(ex.map(one, groups), 1):
            if i % 500 == 0:
                print(f"{i}/{len(groups)} calls, {i / (time.time() - t0) * 60:.0f} per minute", flush=True)
    el = time.time() - t0
    fh.close()
    s = dict(model=a.model, per_call=a.per_call, workers=a.workers, calls=st["calls"], words=st["words"], seconds=round(el, 1),
             prompt_tokens=st["prompt"], cached_tokens=st["cached"], output_tokens=st["out"], thought_tokens=st["thoughts"],
             retries=dict(st["retries"]), errors=dict(st["errors"]),
             latency_median=float(np.median(st["lat"])) if st["lat"] else None,
             latency_p90=float(np.percentile(st["lat"], 90)) if st["lat"] else None,
             cut_median=float(np.median(st["cut"])) if st["cut"] else None)
    json.dump(s, open(out / f"{tag}.stats.json", "w"), indent=1)
    n = max(st["words"], 1)
    print(f"{tag}: {st['words']} words in {st['calls']} calls, {el:.0f} s, {st['words'] / max(el, 1) * 60:.0f} words per minute with "
          f"{a.workers} workers | per word: {st['prompt'] / n:.0f} tokens in ({st['cached'] / n:.0f} cached), "
          f"{(st['out'] + st['thoughts']) / n:.0f} out ({st['thoughts'] / n:.0f} of them reasoning) | latency median "
          f"{s['latency_median'] or 0:.1f} s, 90th {s['latency_p90'] or 0:.1f} s | retries {dict(st['retries'])} | failed calls {sum(st['errors'].values())}")
    for k, v in st["errors"].most_common(3):
        print("   error:", v, k)


if __name__ == "__main__":
    main()
