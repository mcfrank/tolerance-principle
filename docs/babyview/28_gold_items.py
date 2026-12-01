"""Audio and item lists for testing Gemini on the paper's hand-coded snippets (29, 30).

Run on ccn2 after 27_gold_content.py. For every hand-coded snippet that is in 2026.1, writes
to <work>/gold (private: audio, transcript words and recording ids):
  audio/g###.wav        the 30 s snippet, 16 kHz mono
  audio/v#####.wav      3 s either side of each verifier item
  argon_snippets.csv    snip, file, video_id, w0, w1, child, age, grp
  argon_items.csv       item, snip, word, t0, t1 (s within the snippet), c0, c1 (s within the
                        short clip), label (2026.1 speaker), cls (class against the coders'
                        text, as in 27 with a 1.5 s tolerance), kind
Verifier items are every 2026.1 word labelled as the key child in the snippet window
(kind "key"), plus --controls adult-labelled words drawn at random (kind "adult").
Prints counts only.

Usage: python 28_gold_items.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gold_io import AD, classify, load_gold, rows_of, video_words, words  # noqa: E402

BV = "/ccn2b/dataset/babyview/2026.1"


def cut(job):
    mp3, t0, t1, wav = job
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", mp3,
                    "-ac", "1", "-ar", "16000", str(wav)], check=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--tol", type=float, default=1.5)
    ap.add_argument("--pad", type=float, default=3.0)
    ap.add_argument("--controls", type=int, default=300)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    G = a.work / "gold"
    (G / "audio").mkdir(exist_ok=True)
    d, _, _ = load_gold(G)
    vid, tv = video_words(d)
    snips, items, jobs = [], [], []
    for f, x in d[d.file.isin(vid)].groupby("file"):
        v = vid[f]
        mp3 = f"{BV}/mp3/{v.split('_')[0]}/{v}.mp3"
        if not os.path.exists(mp3):
            continue
        w0, w1 = float(x.w0.iloc[0]), float(x.w1.iloc[0])
        sid = f"g{len(snips) + 1:03d}"
        snips.append(dict(snip=sid, file=f, video_id=v, w0=w0, w1=w1, child=x.child.iloc[0], age=x.age.iloc[0], grp=x.grp.iloc[0]))
        jobs.append((mp3, w0, w1, G / "audio" / f"{sid}.wav"))
        tt = tv[v]
        tt = tt[(tt.mid >= w0) & (tt.mid < w1)]
        tt = tt[[len(words(t)) > 0 for t in tt.token]]
        hyp = [(words(r.token)[0], r.mid, r.mid, r.lab) for r in tt.itertuples()]
        cls, _ = classify(hyp, rows_of(x), a.tol)
        for r, h, c in zip(tt.itertuples(), hyp, cls):
            items.append(dict(snip=sid, word=h[0], t0=r.token_start_time - w0, t1=r.token_end_time - w0, label=r.lab, cls=c,
                              mp3=mp3, a0=r.token_start_time, a1=r.token_end_time))
    it = pd.DataFrame(items)
    key = it[it.label == "KCHI"].assign(kind="key")
    pool = it[it.label.isin(AD)]
    ctl = pool.sample(min(a.controls, len(pool)), random_state=a.seed).assign(kind="adult")
    it = pd.concat([key, ctl]).sort_values(["snip", "t0"]).reset_index(drop=True)
    it.insert(0, "item", [f"v{i + 1:05d}" for i in range(len(it))])
    it["c0"] = it.a0 - (it.a0 - a.pad).clip(lower=0)
    it["c1"] = it.c0 + (it.a1 - it.a0)
    jobs += [(r.mp3, max(r.a0 - a.pad, 0), r.a1 + a.pad, G / "audio" / f"{r.item}.wav") for r in it.itertuples()]
    with ThreadPoolExecutor(16) as ex:
        list(ex.map(cut, jobs))
    made = sum((G / "audio" / f"{n}.wav").exists() for n in list(it.item) + [s["snip"] for s in snips])
    pd.DataFrame(snips).to_csv(G / "argon_snippets.csv", index=False)
    it.drop(columns=["mp3", "a0", "a1"]).to_csv(G / "argon_items.csv", index=False)
    S = pd.DataFrame(snips)
    print(f"snippets with audio {len(S)} ({S.child.nunique()} children; {S.grp.value_counts().to_dict()})")
    print(f"verifier items {len(it)}: key-child-labelled {len(key)}, adult controls {len(ctl)}; audio files written {made} of {len(jobs)}")
    print("key-child items by class:", key.cls.value_counts().to_dict())
    print("adult controls by class:", ctl.cls.value_counts().to_dict())
    print("items per snippet: median", it.groupby("snip").size().median(), "max", it.groupby("snip").size().max())


if __name__ == "__main__":
    main()
