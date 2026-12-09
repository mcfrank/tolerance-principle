#!/usr/bin/env bash
# Judge-only check of the speaker-rule fix (40_relabel_check.py). Run on ccn2 from the work folder.
set -uo pipefail
cd /data2/mcfrank/tp_babyview
source ~/.secrets/vlm-headcam.env
.venv/bin/python -W ignore 40_relabel_check.py --work . --draw 400
/data2/mcfrank/ladder/condaenv/bin/python -W ignore 35_judge_scale.py --work . --items judge/relabel_items.csv --out judge/relabel --tag base_k8 --per-call 8 --workers 12
.venv/bin/python -W ignore 40_relabel_check.py --work .
echo DONE
