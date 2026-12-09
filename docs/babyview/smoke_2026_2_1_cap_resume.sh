#!/usr/bin/env bash
# Smoke 1: the cleaned-up runner on the 1,200 words the old runner judged earlier today (same order, same grouping).
set -uo pipefail
cd /data2/mcfrank/tp_babyview
set -a; source ~/.secrets/vlm-headcam.env; set +a
PY=/data2/mcfrank/ladder/condaenv/bin/python
J="$PY -B child_speech/judge_child_speech.py run --items judge/relabel_items.csv --index /ccn2b/dataset/babyview/2026.2/outputs/release_index.tsv --mp3-root /data2/mcfrank/tp_babyview/mp3_2026_2 /ccn2b/dataset/babyview/2026.1/mp3 --out judge/smoke --tag port_k8 --per-call 8 --workers 48"
echo "== cap at \$1"; $J --max-usd 1.0
echo "== resume, cap at \$5"; $J --max-usd 5.0
echo "== resume again (nothing to do)"; $J --max-usd 5.0
echo SMOKE1_DONE
