#!/bin/bash
# Gemini listening pilot on ccn2: both protocols with Gemini 4 Argon (global endpoint), then
# retry any failed whole-clip rows for Gemini 2.5 Flash (us-central1). Launch detached:
#   setsid nohup bash run_gemini.sh </dev/null >listening/gemini_run.log 2>&1 &
set -uo pipefail
source ~/.secrets/vlm-headcam.env
PY=/data2/mcfrank/ladder/condaenv/bin/python
L=/data2/mcfrank/tp_babyview/listening
cd /data2/mcfrank/tp_babyview
for pr in window clip; do
  $PY 19_gemini_rater.py --listening $L --model gemini-4-argon --location global --protocol $pr --workers 8
done
$PY 19_gemini_rater.py --listening $L --model gemini-2.5-flash --protocol clip --workers 8
touch $L/GEMINI_DONE
