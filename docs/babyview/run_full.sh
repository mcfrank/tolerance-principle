#!/bin/bash
# Full BabAR run (pilot 2) on ccn2: one worker per GPU listed in GPUS.
# Launch detached:  setsid nohup bash run_full.sh </dev/null >p2/log 2>&1 &
set -uo pipefail
W=/data2/mcfrank/tp_babyview
B=/data2/mcfrank/BabAR
GPUS=(${GPUS:-0 1 2 3 4})
N=${#GPUS[@]}
cd $B
for i in "${!GPUS[@]}"; do
  CUDA_VISIBLE_DEVICES=${GPUS[$i]} .venv/bin/python $W/11_babar_full.py --work $W/p2 --babar $B \
    --shard $i --nshards $N > $W/p2/log_$i 2>&1 &
done
wait
touch $W/p2/ALL_DONE
