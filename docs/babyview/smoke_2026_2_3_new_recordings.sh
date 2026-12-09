#!/usr/bin/env bash
# Smoke 3: new recordings (audio re-extracted today), two shards at once, then consolidate and summarise.
set -uo pipefail
cd /data2/mcfrank/tp_babyview
set -a; source ~/.secrets/vlm-headcam.env; set +a
PY=/data2/mcfrank/ladder/condaenv/bin/python
IDX=/ccn2b/dataset/babyview/2026.2/outputs/release_index.tsv
ROOTS="/data2/mcfrank/tp_babyview/mp3_2026_2 /ccn2b/dataset/babyview/2026.1/mp3"
zcat judge/smoke/frame_new_partial.csv.gz | head -1601 > judge/smoke/items_new.csv
for i in 0 1; do
  $PY -B child_speech/judge_child_speech.py run --items judge/smoke/items_new.csv --index $IDX --mp3-root $ROOTS --out judge/smoke --tag new_k8 --per-call 8 --workers 48 --max-usd 3 --shard $i/2 | grep -e '^{' -e STOPPED -e RUN_DONE &
done; wait
$PY -B child_speech/judge_child_speech.py consolidate --items judge/smoke/items_new.csv --out judge/smoke --tag new_k8
$PY - <<'PY'
import pandas as pd, json
d = pd.read_parquet("judge/smoke/new_k8.parquet")
f = pd.read_csv("judge/frame_2026_2.csv.gz", usecols=["item", "age"], dtype={"item": str})
d["item"] = d.video_id + "|" + d.token_id.astype(str)
d = d.merge(f, on="item", how="left")
d["band"] = pd.cut(d.age, [0, 12, 18, 22, 26, 30, 99], right=False, labels=["<12", "12-18", "18-22", "22-26", "26-30", "30+"])
c = d.target_child_said
print(f"new recordings: {len(d)} words, judged {c.notna().sum()}, {d.video_id.nunique()} recordings, {d.video_id.str.split('_').str[0].nunique()} children")
print(f"  accepted {d.accept.mean():.0%}; answers at 0-20 {(c <= 20).mean():.0%}, 21-79 {((c > 20) & (c < 80)).mean():.0%}, 80-100 {(c >= 80).mean():.0%}")
print("  judge speaker:", d.speaker.value_counts(normalize=True).round(2).to_dict())
print("  accepted by age band:", {k: f"{v.accept.mean():.0%} (n {len(v)})" for k, v in d.groupby("band", observed=True)})
# port check: new runner against the old runner on the same 1,200 words, same grouping
a = pd.DataFrame([json.loads(x) for x in open("judge/relabel/base_k8.jsonl")]).drop_duplicates("item", keep="last").set_index("item").conf
b = pd.DataFrame([json.loads(x) for x in open("judge/smoke/port_k8.jsonl")]).query("error == ''").drop_duplicates("item", keep="last").set_index("item").conf
j = pd.concat([a.rename("old"), b.rename("new")], axis=1).dropna()
same = ((j.old >= 50) == (j.new >= 50))
print(f"port check, {len(j)} words: same accept/reject decision {same.mean():.1%}; identical score {(j.old == j.new).mean():.1%}; accepted old {(j.old >= 50).mean():.1%}, new {(j.new >= 50).mean():.1%}")
PY
echo SMOKE3_DONE
