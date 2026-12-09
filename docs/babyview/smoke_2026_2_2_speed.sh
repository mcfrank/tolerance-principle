#!/usr/bin/env bash
# Smoke 2: where is the speed limit? Fresh 2026.1 words (throwaway), different numbers of parallel calls and processes.
set -uo pipefail
cd /data2/mcfrank/tp_babyview
set -a; source ~/.secrets/vlm-headcam.env; set +a
PY=/data2/mcfrank/ladder/condaenv/bin/python
run() {  # tag offset limit workers
  $PY -B child_speech/judge_child_speech.py run --items judge/frame.csv.gz --index /ccn2b/dataset/babyview/2026.1/outputs/release_index.tsv \
    --mp3-root /ccn2b/dataset/babyview/2026.1/mp3 --out judge/smoke --tag $1 --offset $2 --limit $3 --per-call 8 --workers $4 --max-usd 3 | grep '^{'
}
echo "== 1 process x 12"; run sp_w12 200000 640 12
echo "== 1 process x 48"; run sp_w48 201000 1200 48
echo "== 4 processes x 12 at once"
for i in 0 1 2 3; do run sp_p4_$i $((203000 + i * 1000)) 640 12 & done; wait
echo "== 4 processes x 48 at once"
for i in 0 1 2 3; do run sp_q4_$i $((208000 + i * 2000)) 1600 48 & done; wait
echo SMOKE2_DONE
