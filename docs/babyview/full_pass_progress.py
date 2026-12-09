# Progress of the full pass: counts only.
import json, glob, time, os
W = "/data2/mcfrank/tp_babyview/judge/full_2026_2"
tot = {"2026.1": 1046486, "new": 792578}
for part in ["2026.1", "new"]:
    fs = sorted(glob.glob(f"{W}/argon_k8_{part}.*of*.calls.jsonl"))
    if not fs:
        continue
    c = [json.loads(l) for f in fs for l in open(f)]
    ok = sum(x["words"] for x in c if not x["error"]); bad = sum(1 for x in c if x["error"])
    usd = sum((x["in"] * 4 + x["out"] * 20) / 1e6 for x in c)
    t0 = min(os.path.getctime(f.replace(".calls.jsonl", ".jsonl")) for f in fs); t1 = max(os.path.getmtime(f) for f in fs)
    errs = {}
    for x in c:
        if x["error"]:
            errs[x["error"][:50]] = errs.get(x["error"][:50], 0) + 1
    last = c[-2000:]
    print(f"{part}: calls {len(c)}, words judged {ok} of {tot[part]} ({ok / tot[part]:.1%}), failed calls {bad} ({bad / max(len(c), 1):.2%}), ${usd:,.0f} "
          f"(${usd / max(ok, 1) * 1000:.2f} per 1,000), median call {sorted(x['s'] for x in last)[len(last) // 2]:.1f} s, last write {time.strftime('%H:%M:%S', time.localtime(t1))}")
    if errs:
        print("   errors:", sorted(errs.items(), key=lambda kv: -kv[1])[:4])
print(open(f"{W}/chain.log").read().strip()[-400:])
print(open("/data2/mcfrank/tp_babyview/judge/mp3_sync/extract.status").read().strip(), "| extracted so far:", sum(1 for l in open("/data2/mcfrank/tp_babyview/judge/mp3_sync/extract.log") if l.startswith("ok")))
print(time.strftime("now %H:%M:%S"))
