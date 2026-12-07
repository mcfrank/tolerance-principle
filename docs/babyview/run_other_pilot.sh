#!/bin/bash
# Pilot (2026-12-07): does asking the judge "is another child audible in this clip?" help?
# All 377 batch 4 clips, Argon, 8 words per call. Three runs: the current prompt, the prompt with
# the extra question, and the extra question with 5 s of context (what the coders heard).
# Run on ccn2: bash run_other_pilot.sh   (prints counts only; answers stay in judge/other/)
cd /data2/mcfrank/tp_babyview
source ~/.secrets/vlm-headcam.env
PY=/data2/mcfrank/ladder/condaenv/bin/python
$PY - <<'PYEOF'
import pandas as pd
k = pd.read_csv("listening/batch4/key.csv", dtype={"video_id": str, "word": str})
k.rename(columns={"clip_id": "item"})[["item", "video_id", "on", "off", "word"]].to_csv("judge/b4_items.csv", index=False)
print("items", len(k))
PYEOF
chmod 600 judge/b4_items.csv
$PY 35_judge_scale.py --work . --items judge/b4_items.csv --out judge/other --per-call 8 --workers 12 --tag base_k8
$PY 35_judge_scale.py --work . --items judge/b4_items.csv --out judge/other --per-call 8 --workers 12 --tag other_k8 --ask-other
$PY 35_judge_scale.py --work . --items judge/b4_items.csv --out judge/other --per-call 8 --workers 12 --tag other_k8_pad5 --ask-other --pad 5
echo PILOT_DONE
