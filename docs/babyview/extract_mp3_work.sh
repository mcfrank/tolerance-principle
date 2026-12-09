#!/usr/bin/env bash
# Working copy of the audio for the recordings new in 2026.2, re-extracted from the pull mp4s (read only) with the
# transcription pipeline's recipe (44.1 kHz stereo, 128k mp3). Private scratch; delete after the judge run.
# Resumable. Usage: extract_mp3_work.sh [nproc]
set -uo pipefail
OUT=/data2/mcfrank/tp_babyview/mp3_2026_2; L=/data2/mcfrank/tp_babyview/judge/mp3_sync; N=${1:-16}
mkdir -p $OUT $L; chmod 700 $OUT
one() {
  s=$1; v=$2; f=$3; o=$OUT/$s/$v.mp3
  [ -s "$o" ] && return 0
  mkdir -p $OUT/$s
  if timeout 1800 nice -n 10 ffmpeg -nostdin -y -loglevel error -threads 2 -i "$f" -vn -ar 44100 -ac 2 -b:a 128k -f mp3 "$o.tmp"; then
    mv "$o.tmp" "$o"; echo ok
  else
    rm -f "$o.tmp"; echo FAIL
  fi
}
export -f one; export OUT
echo "start $(date)" > $L/extract.status
tail -n +2 /data2/tanawm/bv2026.2/meta/new_videos.tsv | xargs -P $N -L 1 bash -c 'one "$0" "$1" "$2"' > $L/extract.log 2>&1
echo "EXTRACT_DONE $(date) ok=$(grep -c '^ok' $L/extract.log) fail=$(grep -c '^FAIL' $L/extract.log) files=$(find $OUT -name '*.mp3' | wc -l)" >> $L/extract.status
