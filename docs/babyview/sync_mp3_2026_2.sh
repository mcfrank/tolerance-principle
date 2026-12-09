#!/usr/bin/env bash
# Copy the canonical mp3 audio of the recordings new in 2026.2 from Oak into the shared release tree. One stream:
# Oak delivered about 0.6 MB/s on 2026-12-09 however many streams were used. Resumable; no deletes.
# The log holds file names (recording ids): keep it private, read only its counts.
set -uo pipefail
SRC=oak-dtn:/oak/stanford/groups/mcfrank/babyview-2026.2/mp3
DST=/ccn2b/dataset/babyview/2026.2/mp3
L=/data2/mcfrank/tp_babyview/judge/mp3_sync
mkdir -p "$DST" "$L"; chmod 700 "$L"
echo "start $(date)" > "$L/status"
until nice -n 10 rsync -rt "$SRC/" "$DST/" > "$L/rsync.log" 2>&1; do echo "retry $(date)" >> "$L/status"; sleep 300; done
echo "SYNC_DONE $(date) files $(find "$DST" -name '*.mp3' | wc -l) bytes $(du -sb "$DST" | cut -f1)" >> "$L/status"
