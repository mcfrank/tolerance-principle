#!/usr/bin/env bash
# Full child-speech judge pass over 2026.2 (approved 2026-12-09): 2026.1's recordings first, then the new ones once
# their audio is extracted. Caps: estimate + 10% per part. Launch detached; watch judge/full_2026_2/chain.log.
set -uo pipefail
T=/data2/mcfrank/tp_babyview
export WORK=$T/judge/full_2026_2 INDEX=/ccn2b/dataset/babyview/2026.2/outputs/release_index.tsv
export MP3_ROOTS="$T/mp3_2026_2 /ccn2b/dataset/babyview/2026.1/mp3" ENVFILE=$HOME/.secrets/vlm-headcam.env
export PY=/data2/mcfrank/ladder/condaenv/bin/python SHARDS=4 WORKERS=48
R=$T/child_speech/run_release.sh
echo "CHAIN_START $(date)"
bash $R 2026.1 2130 /data2/tanawm/bv2026.1/relabel/fixed/merged_transcripts_parsed_2026.1.csv || { echo "CHAIN_STOPPED part 2026.1"; exit 1; }
until grep -q EXTRACT_DONE $T/judge/mp3_sync/extract.status; do sleep 60; done
grep -q "fail=0 files=9038" $T/judge/mp3_sync/extract.status || { echo "CHAIN_STOPPED audio extraction incomplete"; exit 1; }
bash $R new 1613 /data2/tanawm/bv2026.2/transcription/fixed/merged_transcripts_parsed.csv || { echo "CHAIN_STOPPED part new"; exit 1; }
grep -q '"frame": 792578' $WORK/frame_new.counts.json || echo "WARNING new frame is not the expected 792,578 words"
echo "CHAIN_DONE $(date)"
