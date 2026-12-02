"""Batch 4, step 2: cut the clips and windows and write the coders' sheets.

Run on ccn2 after 33_batch4_pool.py. Clips (one sheet, shuffled, so age and stratum are hidden):
  main   the 240 drawn words at 18+ months, whatever Argon said
  under  up to --per-child words per child at 12-18 months, drawn from those Argon accepts (50+)
Windows (second sheet): 40 ten-second windows at 18+ months, 10 per age band, 8 with key-child
speech in the VTC rerun and 2 without, at most 2 per child per band.

Outputs in <work>/listening/batch4 (protected; keys never go to coders):
  clips/x###.wav      the word with --ctx s either side
  windows/w###.wav    the window with 3 s either side
  sheet.csv, windows_sheet.csv            for coders
  key.csv, windows_key.csv                hidden information and sampling weights
Prints counts only.

Usage: python 34_batch4_draw.py --work /data2/mcfrank/tp_babyview
"""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

OUT = "/ccn2b/dataset/babyview/2026.1/outputs/"
BANDS = [(18, 22), (22, 26), (26, 30), (30, 99)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--ctx", type=float, default=5.0)
    ap.add_argument("--per-child", type=int, default=7)
    ap.add_argument("--double", type=float, default=0.20)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    W, P2 = a.work, a.work / "p2"
    B = W / "listening" / "batch4"
    rng = np.random.default_rng(a.seed)
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    mp3, age = dict(zip(lst.video_id, lst.mp3)), dict(zip(lst.video_id, lst.age_month))
    it = pd.read_csv(B / "items.csv", keep_default_na=False)
    ar = pd.read_csv(B / "argon.csv", keep_default_na=False)
    ar = ar[ar.error == ""][["item", "conf", "speaker", "said"]].rename(columns={"speaker": "argon_speaker", "said": "argon_said"})
    it = it.merge(ar, on="item", how="left")
    it["conf"] = pd.to_numeric(it.conf, errors="coerce")
    it[["on", "off", "age"]] = it[["on", "off", "age"]].astype(float)
    m = it[it.pool == "main"]
    u = it[(it.pool == "under") & (it.conf >= 50)].sample(frac=1, random_state=a.seed).groupby("child_id").head(a.per_child)
    p = pd.concat([m.assign(stratum="main_" + m.band.astype(str)), u.assign(stratum="under18_accepted", band="12-18")])
    print(f"main clips {len(m)} ({m.child_id.nunique()} children); under-18 accepted clips {len(u)} ({u.child_id.nunique()} of "
          f"{it[it.pool == 'under'].child_id.nunique()} children; per child {sorted(u.child_id.value_counts().tolist(), reverse=True)})")
    p = p.sample(frac=1, random_state=a.seed).reset_index(drop=True)
    p["clip_id"] = [f"x{i:03d}" for i in range(1, len(p) + 1)]
    p["clip_start"] = (p.on - a.ctx).clip(lower=0)
    p["clip_end"] = p.off + a.ctx
    (B / "clips").mkdir(exist_ok=True)
    (B / "windows").mkdir(exist_ok=True)

    def cut(job):
        src, t0, t1, dest = job
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{t0:.3f}", "-to", f"{t1:.3f}", "-i", src,
                        "-ac", "1", "-ar", "16000", str(dest)], check=True)

    # ---- windows
    vids = lst[(lst.age_month >= 18)].video_id
    tok = pd.read_csv(OUT + "merged_transcripts_parsed.csv",
                      usecols=["video_id", "token_id", "token", "token_start_time", "token_end_time", "spacy_is_alpha"],
                      dtype={"video_id": str, "token": str}, low_memory=False)
    tok = tok[tok.video_id.isin(set(vids))].drop_duplicates(["video_id", "token_id"])
    for c in ["token_start_time", "token_end_time"]:
        tok[c] = pd.to_numeric(tok[c], errors="coerce")
    tok = tok.dropna(subset=["token_start_time"])
    tok = tok[tok.spacy_is_alpha.astype(str).str.lower() == "true"]
    last = tok.groupby("video_id").token_end_time.max()
    key = pd.read_csv(W / "id_key.csv")
    cid = dict(zip("S" + key.subject_num.astype(str).str.zfill(8), key.child_id))
    fr = []
    for v in vids:
        f = P2 / "seg" / f"{v}.csv"
        if not f.exists() or v not in last.index:
            continue
        s = pd.read_csv(f, usecols=["label", "onset", "offset"])
        k = s[s.label == "KCHI"]
        n = int(last[v] // 10)
        if n < 1:
            continue
        st = np.arange(n) * 10.0
        sec = (np.minimum(k.offset.to_numpy()[None, :], (st + 10)[:, None]) - np.maximum(k.onset.to_numpy()[None, :], st[:, None])).clip(min=0).sum(1)
        fr.append(pd.DataFrame(dict(video_id=v, st=st, kchi=sec, child_id=cid.get(v.split("_")[0]), age=age[v])))
    fr = pd.concat(fr)
    fr["band"] = pd.cut(fr.age, [b[0] for b in BANDS] + [99], right=False, labels=[f"{x}-{y}" for x, y in BANDS]).astype(str)
    fr["kind"] = np.where(fr.kchi > 0, "kchi", "none")
    print("\nwindow frame (10 s windows at 18+ months):")
    print(fr.groupby(["band", "kind"]).agg(windows=("st", "size"), children=("child_id", "nunique")).to_string())
    wins = []
    for (b, k), g in fr.groupby(["band", "kind"]):
        n = 8 if k == "kchi" else 2
        g = g.sample(frac=1, random_state=a.seed)
        g = g.assign(r=g.groupby("child_id").cumcount())
        g = g[g.r < 2].sort_values("r", kind="stable").head(n)
        wins.append(g.assign(frame_n=len(fr[(fr.band == b) & (fr.kind == k)])))
    w = pd.concat(wins).sample(frac=1, random_state=a.seed).reset_index(drop=True)
    w["clip_id"] = [f"w{i:03d}" for i in range(1, len(w) + 1)]
    w["c0"] = (w.st - 3).clip(lower=0)
    words_in = []
    for r in w.itertuples():
        t = tok[(tok.video_id == r.video_id)]
        mid = (t.token_start_time + t.token_end_time) / 2
        t = t[(mid >= r.st) & (mid < r.st + 10)].sort_values("token_start_time")
        words_in.append(" ".join(f"{i}:{x}" for i, x in enumerate(t.token.str.lower().str.strip(" .,!?\"'"), 1)))
    w["asr_words"] = words_in

    jobs = [(mp3[r.video_id], r.clip_start, r.clip_end, B / "clips" / f"{r.clip_id}.wav") for r in p.itertuples()]
    jobs += [(mp3[r.video_id], r.c0, r.st + 13, B / "windows" / f"{r.clip_id}.wav") for r in w.itertuples()]
    with ThreadPoolExecutor(12) as ex:
        list(ex.map(cut, jobs))

    dbl = np.zeros(len(p), bool)
    dbl[rng.choice(len(p), int(round(a.double * len(p))), replace=False)] = True
    pd.DataFrame({"clip_id": p.clip_id, "file": "clips/" + p.clip_id + ".wav", "target_start_s": (p.on - p.clip_start).round(2),
                  "target_end_s": (p.off - p.clip_start).round(2), "double_code": dbl, "speaker": "", "speech_type": "",
                  "asr_word": p.word, "word_match": "", "other_child_in_clip": "", "coder": "", "notes": ""}).to_csv(B / "sheet.csv", index=False)
    wd = np.zeros(len(w), bool)
    wd[rng.choice(len(w), 8, replace=False)] = True
    pd.DataFrame({"clip_id": w.clip_id, "file": "windows/" + w.clip_id + ".wav", "window_start_s": (w.st - w.c0).round(2),
                  "window_end_s": (w.st + 10 - w.c0).round(2), "double_code": wd, "asr_words": w.asr_words, "chi_words": "", "chi_missing": "",
                  "other_child_in_clip": "", "coder": "", "notes": ""}).to_csv(B / "windows_sheet.csv", index=False)
    p[["clip_id", "stratum", "band", "item", "video_id", "token_id", "child_id", "age", "word", "on", "off", "child_n", "child_drawn",
       "kchi_at", "och_at", "adult_at", "score", "cdi", "home", "conf", "argon_speaker", "argon_said"]].to_csv(B / "key.csv", index=False)
    w[["clip_id", "video_id", "child_id", "age", "band", "kind", "kchi", "st", "frame_n"]].to_csv(B / "windows_key.csv", index=False)
    sz = lambda d: sum(f.stat().st_size for f in (B / d).glob("*.wav")) / 1e6
    print(f"\nclips {len(p)}, double-coded {dbl.sum()}; windows {len(w)}, double-coded {wd.sum()}, "
          f"median ASR words per window {np.median([len(x.split()) for x in words_in]):.0f}; audio MB clips {sz('clips'):.1f}, windows {sz('windows'):.1f}")
    print("clips by stratum:", p.stratum.value_counts().to_dict())
    print("windows by band and kind:", w.groupby(["band", "kind"]).size().to_dict())


if __name__ == "__main__":
    main()
