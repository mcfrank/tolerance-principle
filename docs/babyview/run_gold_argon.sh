#!/bin/bash
# Gemini 4 Argon on the paper's hand-coded snippets: three modes x two prompts (29_gold_argon.py).
# Launch detached:  setsid nohup bash run_gold_argon.sh </dev/null >gold/argon_run.log 2>&1 &
set -uo pipefail
source ~/.secrets/vlm-headcam.env
PY=/data2/mcfrank/ladder/condaenv/bin/python
cd /data2/mcfrank/tp_babyview
for mode in transcribe verify30 verify3; do
  for prompt in plain informed; do
    for try in 1 2; do     # second pass retries rows that errored
      $PY 29_gold_argon.py --work . --mode $mode --prompt $prompt --workers 8
    done
  done
done
touch gold/ARGON_DONE
