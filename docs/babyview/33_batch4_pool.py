"""Batch 4, step 1: draw the 18+ clips and an under-18-month pool, and have Argon judge both.

Run on ccn2 with the condaenv python (google-genai). Sends ~6 s audio clips and the ASR word to
Vertex AI (Mike approved Vertex for further annotation, 2026-12-01; inputs are not used for
training). Settings are fixed in advance: 3 s context, informed prompt, accept at 50.

Frame: words the transcript labels as the key child (audit_frame.csv.gz from 25), at most 3 s
long, not in batches 1 or 2.
  main   60 words per age band (18-22, 22-26, 26-30, 30+ months), any word type, spread evenly
         over children (round robin over a shuffled list)
  under  100 random words per child at 12-18 months. Clips are later drawn from those Argon
         accepts (34), so this pool is never coded as a whole.

Private outputs in <work>/listening/batch4: main.csv, under.csv, argon.csv (one row per word:
conf, speaker, said), usage.json (token counts). Prints aggregates only.

Usage: python 33_batch4_pool.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import importlib
import json
import os
import random
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from google import genai
from google.genai import types

sys.path.insert(0, str(Path(__file__).resolve().parent))
G29 = importlib.import_module("29_gold_argon")
OUT = "/ccn2b/dataset/babyview/2026.1/outputs/"
BANDS = [(18, 22), (22, 26), (26, 30), (30, 99)]


def round_robin(df, n, seed):
    """n rows, spread over children: first every child's first shuffled row, then second, ..."""
    df = df.sample(frac=1, random_state=seed)
    df = df.assign(rank=df.groupby("child_id").cumcount()).sort_values("rank", kind="stable")
    return df.head(n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--pool", type=int, default=100)
    ap.add_argument("--pad", type=float, default=3.0)
    ap.add_argument("--seed", type=int, default=41)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--model", default="gemini-4-argon")
    a = ap.parse_args()
    W, P2 = a.work, a.work / "p2"
    B = W / "listening" / "batch4"
    (B / "pool_audio").mkdir(parents=True, exist_ok=True)
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    mp3 = dict(zip(lst.video_id, lst.mp3))

    f = pd.read_csv(P2 / "audit_frame.csv.gz")
    f = f[f.speaker == "KCHI"].copy()
    f["dur"] = f.off - f.on
    f = f[(f.dur > 0) & (f.dur <= 3)]
    seen = set()
    for old in [W / "listening" / "key.csv", W / "listening" / "batch2" / "key.csv"]:
        o = pd.read_csv(old, usecols=["video_id", "token_start_time"])
        seen |= set(zip(o.video_id, o.token_start_time.round(2)))
    f = f[[(v, round(s, 2)) not in seen for v, s in zip(f.video_id, f.on)]]
    main_, und = [], []
    print("frame after filters")
    for i, (lo, hi) in enumerate(BANDS):
        b = f[(f.age >= lo) & (f.age < hi)]
        m = round_robin(b, a.n, a.seed + i).assign(band=f"{lo}-{hi}")
        nc = b.groupby("child_id").size()
        m["child_n"] = m.child_id.map(nc)
        m["child_drawn"] = m.groupby("child_id").child_id.transform("size")
        main_.append(m)
        print(f"  {lo}-{hi} mo: {len(b)} words, {b.child_id.nunique()} children; drawn {len(m)} from {m.child_id.nunique()} children, "
              f"max per child {m.child_drawn.max()}")
    u = f[(f.age >= 12) & (f.age < 18)]
    u = u.assign(r=np.random.default_rng(a.seed).random(len(u))).sort_values("r")
    und = u.groupby("child_id").head(a.pool).copy()
    und["child_n"] = und.child_id.map(u.groupby("child_id").size())
    print(f"  12-18 mo pool: {len(u)} words, {u.child_id.nunique()} children; pool {len(und)} words ({und.child_id.nunique()} children, "
          f"min per child {und.groupby('child_id').size().min()})")
    ms, us = pd.concat(main_), und
    ms["pool"], us["pool"] = "main", "under"
    al = pd.concat([ms, us], ignore_index=True)

    t = pd.read_csv(OUT + "merged_transcripts_parsed.csv", usecols=["video_id", "token_id", "token"],
                    dtype={"video_id": str, "token": str}, low_memory=False)
    t = t[t.video_id.isin(set(al.video_id))].drop_duplicates(["video_id", "token_id"])
    al["token_id"] = al.token_id.astype(str)
    t["token_id"] = t.token_id.astype(str)
    al = al.merge(t, on=["video_id", "token_id"], how="left")
    print("words with no token text:", int(al.token.isna().sum()))
    al = al[al.token.notna()].reset_index(drop=True)
    al["word"] = al.token.str.lower().str.strip(" .,!?\"'")
    al["item"] = [f"p{i + 1:05d}" for i in range(len(al))]
    al["a0"] = (al.on - a.pad).clip(lower=0)
    al["c0"] = al.on - al.a0
    al["c1"] = al.c0 + al.dur
    al.drop(columns=["r"], errors="ignore").to_csv(B / "items.csv", index=False)

    def cut(r):
        w = B / "pool_audio" / f"{r.item}.wav"
        if not w.exists():
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{r.a0:.3f}", "-to", f"{r.off + a.pad:.3f}",
                            "-i", mp3[r.video_id], "-ac", "1", "-ar", "16000", str(w)], check=False)
    with ThreadPoolExecutor(16) as ex:
        list(ex.map(cut, al.itertuples()))
    print("audio files:", sum((B / "pool_audio" / f"{i}.wav").exists() for i in al.item), "of", len(al), flush=True)

    client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location="global",
                          http_options=types.HttpOptions(timeout=180_000))
    use = {"in": 0, "out": 0}

    def one(r):
        out = dict(item=r.item, error="", conf=np.nan, speaker="", said="")
        try:
            cfg = types.GenerateContentConfig(system_instruction=G29.INFORMED, response_mime_type="application/json",
                                              response_schema=G29.Answers, temperature=0.0, max_output_tokens=8000)
            prompt = G29.QV + f'1. "{r.word}" at {r.c0:.1f} to {r.c1:.1f} s'
            parts = [types.Part.from_bytes(data=(B / "pool_audio" / f"{r.item}.wav").read_bytes(), mime_type="audio/wav"), prompt]
            for k in range(6):
                try:
                    g = client.models.generate_content(model=a.model, contents=parts, config=cfg)
                    break
                except Exception as e:
                    if k == 5 or not any(c in str(e) for c in ("429", "503", "500", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE")):
                        raise
                    time.sleep(min(60, 2 ** k) + random.random())
            um = g.usage_metadata
            use["in"] += um.prompt_token_count or 0
            use["out"] += (um.candidates_token_count or 0) + (getattr(um, "thoughts_token_count", 0) or 0)
            x = (g.parsed or G29.Answers(**json.loads(g.text))).answers[0]
            out.update(conf=x.target_child_said, speaker=x.speaker, said=x.said)
        except Exception as e:
            out["error"] = type(e).__name__ + ": " + str(e)[:100].replace("\n", " ")
        return out

    dest = B / "argon.csv"
    for attempt in range(2):
        done = pd.read_csv(dest, keep_default_na=False) if dest.exists() else pd.DataFrame(columns=["item", "error"])
        done = done[done.error == ""]
        todo = al[~al.item.isin(done.item)]
        res = []
        with ThreadPoolExecutor(a.workers) as ex:
            for i, r in enumerate(ex.map(one, todo.itertuples()), 1):
                res.append(r)
                if i % 100 == 0 or i == len(todo):
                    pd.concat([done, pd.DataFrame(res)], ignore_index=True).to_csv(dest, index=False)
                    print(f"{i}/{len(todo)}", flush=True)
        if not len(todo):
            break
    json.dump(use, open(B / "usage.json", "w"))
    ar = pd.read_csv(dest, keep_default_na=False)
    bad = ar[ar.error != ""]
    print(f"answers {len(ar) - len(bad)}, errors {len(bad)}; tokens in {use['in']}, out {use['out']} (this run)")
    x = al.merge(ar[ar.error == ""][["item", "conf"]], on="item")
    x["conf"] = pd.to_numeric(x.conf)
    x["acc"] = x.conf >= 50
    print("share Argon accepts, by age band (18+, main):", x[x.pool == "main"].groupby("band").acc.mean().round(2).to_dict())
    z = x[x.pool == "under"].groupby("child_id").acc.agg(["mean", "sum", "size"])
    print(f"under-18 pool: share accepted {x[x.pool == 'under'].acc.mean():.3f}; per child quartiles of the share "
          f"{z['mean'].quantile([0, .25, .5, .75, 1]).round(3).tolist()}; children with 0 accepted {(z['sum'] == 0).sum()}, with 7+ accepted {(z['sum'] >= 7).sum()} of {len(z)}")


if __name__ == "__main__":
    main()
