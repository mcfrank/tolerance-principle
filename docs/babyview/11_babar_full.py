"""Full BabAR run (pilot 2): VTC 2.0 and BabAR frame scores for every listed recording.

One worker per GPU; each takes every --nshards-th row of <work>/list.tsv. Per chunk of
recordings: decode mp3 -> 16 kHz mono wav in a temp dir, run VTC 2.0 (saving its per-frame
class probabilities), run BabAR over five kinds of segment, then delete the wavs.

Segment labels:
  KCHI, OCH, FEM, MAL   VTC 2.0's own segments from this rerun
  ORIG                  the existing transcript's KCHI stretches (orig_segments.csv)

Outputs in <work> (all private, stay on ccn2):
  vtc_rttm/<vid>.rttm   VTC 2.0 rerun
  vtc_probs/            VTC 2.0 per-frame class probabilities, as VTC writes them
  seg/<vid>.csv         one row per segment: label, onset, offset, frame0, n_frames,
                        phonemes (BabAR greedy decode). Written last: its presence marks
                        the recording as done. frame0 = -1 for segments over 30 s (skipped).
  post/<vid>.npz        lp: BabAR log-probabilities, float16, frames x phoneme classes,
                        50 frames/s; segment i occupies rows frame0 : frame0 + n_frames
  fail_<shard>.txt      recordings that raised an error

Usage (from the BabAR repo root, with its venv):
  CUDA_VISIBLE_DEVICES=0 .venv/bin/python 11_babar_full.py --work .../p2 --babar . \
      --shard 0 --nshards 5
"""

import argparse
import shutil
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F

LABELS = ["KCHI", "OCH", "FEM", "MAL", "ORIG"]


def to_wav(job):
    mp3, wav = job
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", mp3,
                    "-ac", "1", "-ar", "16000", str(wav)], check=False)


def read_rttm(path):
    out = []
    if path.exists():
        for line in open(path):
            p = line.split()
            if len(p) >= 8 and p[7] in LABELS:
                out.append((p[7], float(p[3]), float(p[4])))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--babar", type=Path, required=True)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--nshards", type=int, default=1)
    ap.add_argument("--chunk", type=int, default=60)
    ap.add_argument("--limit", type=int, default=0, help="stop after this many recordings (smoke test)")
    a = ap.parse_args()
    babar = a.babar.resolve()
    sys.path.insert(0, str(babar / "src"))
    sys.path.insert(0, str(babar / "VTC"))
    from scripts.infer import main as vtc_infer
    from babar.infer import load_model
    from babar.datamodules.contextual_vtc_datamodule import ContextualVTCDataModule

    W = a.work
    for d in ["vtc_rttm", "vtc_probs", "seg", "post", "seg_rttm"]:
        (W / d).mkdir(exist_ok=True)
    lst = pd.read_csv(W / "list.tsv", sep="\t").iloc[a.shard::a.nshards]
    lst = lst[[not (W / "seg" / f"{v}.csv").exists() for v in lst.video_id]]
    if a.limit:
        lst = lst.head(a.limit)
    seg = pd.read_csv(W / "orig_segments.csv")
    orig = {v: g for v, g in seg[seg.video_id.isin(lst.video_id)].groupby("video_id")}
    print(f"shard {a.shard}/{a.nshards}: {len(lst)} recordings to do", flush=True)

    model = load_model(babar / "weights" / "best.ckpt",
                       babar / "weights" / "vocab-phoneme-tinyvox.json", device="cuda")
    model = model.to("cuda").half().eval()
    tmp = W / f"tmp{a.shard}"
    fail = open(W / f"fail_{a.shard}.txt", "a")
    t0, done, audio_s = time.time(), 0, 0.0

    for c0 in range(0, len(lst), a.chunk):
        ch = lst.iloc[c0:c0 + a.chunk]
        shutil.rmtree(tmp, ignore_errors=True)
        (tmp / "wav").mkdir(parents=True)
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(to_wav, [(m, tmp / "wav" / f"{v}.wav") for v, m in zip(ch.video_id, ch.mp3)]))
        for w in (tmp / "wav").glob("*.wav"):
            if w.stat().st_size < 3200:      # under 0.1 s: failed or empty decode
                w.unlink()
        try:
            vtc_infer(wavs=str(tmp / "wav"), output=str(tmp / "vtc"),
                      config=str(babar / "VTC" / "VTC-2" / "model" / "config.toml"),
                      checkpoint=str(babar / "VTC" / "VTC-2" / "model" / "best.ckpt"),
                      batch_size=128, thresholds=babar / "VTC" / "thresholds" / "f1.toml",
                      device="cuda", save_probs=True)
        except Exception:
            fail.write(f"VTC chunk {c0}\n{traceback.format_exc()}\n")
            fail.flush()
            continue
        for p in (tmp / "vtc").rglob("*"):
            if p.is_file() and p.parent.name not in ("rttm", "raw_rttm") and p.suffix != ".csv":
                shutil.move(str(p), str(W / "vtc_probs" / p.name))

        for vid in ch.video_id:
            wav = tmp / "wav" / f"{vid}.wav"
            try:
                if not wav.exists():
                    raise FileNotFoundError("no wav decoded")
                rttm = tmp / "vtc" / "rttm" / f"{vid}.rttm"
                segs = read_rttm(rttm)
                if rttm.exists():
                    shutil.copy(rttm, W / "vtc_rttm" / rttm.name)
                if vid in orig:
                    segs += [("ORIG", r.onset, r.offset - r.onset) for r in orig[vid].itertuples()]
                sr = W / "seg_rttm" / f"{vid}.rttm"
                with open(sr, "w") as f:
                    for lab, on, dur in segs:
                        f.write(f"SPEAKER {vid} 1 {on:.3f} {dur:.3f} <NA> <NA> {lab} <NA> <NA>\n")
                rows, chunks, nfr = [], [], 0
                dm = ContextualVTCDataModule(audio_path=wav, rttm_path=sr, context_duration=20.0,
                                             batch_size=32, num_workers=4, speaker_filter=LABELS,
                                             max_utt_dur=30.0, device="cuda")
                dm.set_processor(model.processor)
                dm.setup()
                if len(dm.dataset) > 0:
                    for batch in dm.dataloader():
                        with torch.no_grad():
                            batch["array"] = batch["array"].to("cuda", dtype=torch.float16)
                            hs, lens, valid = model.get_hidden_states(batch)
                            logits = model.get_logits(hs)
                            preds = model.decoder.decode(model.mask_logits(logits, valid))
                            lp = F.log_softmax(logits.float(), dim=-1)
                        for i, pred in enumerate(preds):
                            T = int(lens[i])
                            on = float(batch["utterance_onset_sec"][i])
                            rows.append(dict(label=batch["speaker"][i], onset=round(on, 3),
                                             offset=round(on + float(batch["utterance_duration_sec"][i]), 3),
                                             frame0=nfr, n_frames=T, phonemes=pred))
                            chunks.append(lp[i, :T].cpu().numpy().astype(np.float16))
                            nfr += T
                for u in dm.filtered_utterances:
                    rows.append(dict(label=u["speaker"], onset=round(u["onset"] / 1000, 3),
                                     offset=round(u["offset"] / 1000, 3), frame0=-1, n_frames=0, phonemes=""))
                if chunks:
                    np.savez_compressed(W / "post" / f"{vid}.npz", lp=np.concatenate(chunks))
                pd.DataFrame(rows, columns=["label", "onset", "offset", "frame0", "n_frames", "phonemes"]
                             ).to_csv(W / "seg" / f"{vid}.csv", index=False)
                audio_s += wav.stat().st_size / 32000
                done += 1
            except Exception:
                fail.write(f"{vid}\n{traceback.format_exc()}\n")
                fail.flush()
        el = time.time() - t0
        print(f"shard {a.shard}: {done}/{len(lst)} recordings, {audio_s / 3600:.1f} h audio, "
              f"{el / 60:.1f} min ({audio_s / max(el, 1):.0f}x real time)", flush=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"shard {a.shard} finished", flush=True)


if __name__ == "__main__":
    main()
