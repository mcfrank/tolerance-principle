#!/bin/bash
# Pilot for pass 1 (35_judge_scale.py): which model, how many words per call, how fast.
# Launch detached:  setsid nohup bash run_judge_pilot.sh </dev/null >judge/pilot.log 2>&1 &
set -uo pipefail
source ~/.secrets/vlm-headcam.env
PY=/data2/mcfrank/ladder/condaenv/bin/python
cd /data2/mcfrank/tp_babyview
# A. models on the 349 clips a human has coded, one word per call
for m in gemini-4-argon gemini-4-hydrogen gemini-4-neon gemini-4-carbon gemini-3.8-flash; do
  $PY 35_judge_scale.py --work . --items judge/coded_items.csv --out judge/models --model $m --workers 24
done
# B. eight words per call
for m in gemini-4-argon gemini-4-hydrogen; do
  $PY 35_judge_scale.py --work . --items judge/coded_items.csv --out judge/models --model $m --per-call 8 --workers 12
done
# C. speed: fresh words from the full list at three levels of parallel calls
until grep -q FINISHED judge_frame.log; do sleep 10; done
$PY 35_judge_scale.py --work . --items judge/frame.csv.gz --out judge/speed --tag w16 --offset 0 --limit 500 --workers 16
$PY 35_judge_scale.py --work . --items judge/frame.csv.gz --out judge/speed --tag w64 --offset 500 --limit 1500 --workers 64
$PY 35_judge_scale.py --work . --items judge/frame.csv.gz --out judge/speed --tag w160 --offset 2000 --limit 3000 --workers 160
touch judge/PILOT_DONE
