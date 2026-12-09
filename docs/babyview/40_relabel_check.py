"""Does the speaker-rule fix add good key-child words or bad ones? A judge-only check on 2026.1.

The fix (see 39_frame_2026_2.py) moves about 7% of 2026.1's key-child words to another speaker
("lost") and brings in about 8% that had another label ("gained"). No human-coded batch sampled
the gained words. This draws words at 18+ months from each group (kept, gained, lost), has the
Argon judge rate them with the settings of the full pass, and compares the share it accepts.
The judge is not truth (F1 0.75-0.87 against one coder at 18+), so read the shares as relative.

  --draw N   write <work>/judge/relabel_items.csv (private): N words per group, fixed seed
  (then)     python 35_judge_scale.py --work . --items judge/relabel_items.csv --out judge/relabel --tag base_k8 --per-call 8 --workers 12
  default    score <work>/judge/relabel/base_k8.jsonl. Prints counts only.

Usage: python 40_relabel_check.py --work /data2/mcfrank/tp_babyview [--draw 400]
"""

import argparse
import importlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
S = importlib.import_module("37_second_coder")
F = importlib.import_module("39_frame_2026_2")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--draw", type=int, default=0)
    a = ap.parse_args()
    W = a.work
    items = W / "judge/relabel_items.csv"
    if a.draw:
        old, fix = F.load(F.OLD), F.load(F.FIX1)
        assert (old.video_id.values == fix.video_id.values).all() and (old.token_id.values == fix.token_id.values).all()
        t = old.rename(columns={"speaker": "old"}).assign(fixed=fix.speaker.values)
        t = t[t.alpha & t.on.notna() & t.off.notna() & (t.off > t.on) & (t.off - t.on <= 3)]
        t["word"] = t.token.str.lower().str.strip(" .,!?\"'")
        t = t[t.word.notna() & (t.word != "") & ((t.old == "KCHI") | (t.fixed == "KCHI"))]
        ri = pd.read_csv(f"{F.R1}/outputs/release_index.tsv", sep="\t", dtype=str)
        reg = pd.read_csv(W / "judge/r2026_2/videos_airtable_2026-12-07.csv", dtype=str, low_memory=False)
        reg["age"] = (pd.to_datetime(reg.date, errors="coerce") - pd.to_datetime(reg.date_birth_rounded, errors="coerce")).dt.days / 30.44
        age = ri.merge(reg[["unique_video_id", "age"]], left_on="rec_id", right_on="unique_video_id").set_index("video_id").age
        t["age"] = t.video_id.map(age).round(1)
        t = t[t.age >= 18]
        t = t[t.video_id.map({v: os.path.exists(f"{F.R1}/mp3/{v.split('_')[0]}/{v}.mp3") for v in t.video_id.unique()})]
        t["grp"] = np.select([(t.old == "KCHI") & (t.fixed == "KCHI"), t.fixed == "KCHI"], ["kept", "gained"], "lost")
        t["item"] = t.video_id + "|" + t.token_id.astype(str)
        t["subj"] = t.video_id.str.split("_").str[0]
        n = t.grp.value_counts()
        print("18+ months, 2026.1, frame filters:", n.to_dict(), "; children", t.subj.nunique())
        print(f"  old frame = kept + lost: lost is {n['lost'] / (n['kept'] + n['lost']):.1%}; fixed frame = kept + gained: gained is {n['gained'] / (n['kept'] + n['gained']):.1%}")
        d = pd.concat([g.sample(min(a.draw, len(g)), random_state=11) for _, g in t.groupby("grp")]).sample(frac=1, random_state=11)
        d[["item", "video_id", "token_id", "on", "off", "word", "grp", "old", "fixed", "age"]].to_csv(items, index=False)
        os.chmod(items, 0o600)
        json.dump({k: int(v) for k, v in n.items()}, open(W / "judge/relabel_counts.json", "w"))
        print("drew", d.grp.value_counts().to_dict(), "from", d.video_id.str.split("_").str[0].nunique(), "children")
        return
    d = pd.read_csv(items, dtype={"video_id": str})
    r = pd.DataFrame([json.loads(x) for x in open(W / "judge/relabel/base_k8.jsonl")])
    r = r[r.error == ""].drop_duplicates("item", keep="last")
    d = d.merge(r[["item", "conf", "speaker", "said"]], on="item", how="left")
    print(f"items {len(d)}, answered {d.conf.notna().sum()}")
    d = d[d.conf.notna()]
    d["acc"] = d.conf >= 50
    d["subj"] = d.video_id.str.split("_").str[0]
    sh = {}
    for g in ["kept", "gained", "lost"]:
        x = d[d.grp == g]
        lo, hi = S.wilson(int(x.acc.sum()), len(x))
        sh[g] = x.acc.mean()
        print(f"{g}: n {len(x)} ({x.subj.nunique()} children); judge accepts {x.acc.mean():.0%} [{lo:.0%}, {hi:.0%}]; judge hears the target child speaking {x.speaker.astype(str).str.upper().str.contains('TARGET').mean():.0%}")
    for g, col in [("gained", "old"), ("lost", "fixed")]:
        x = d[d.grp == g]
        print(f"  {g}, by {col} label:", {k: f"{v.acc.mean():.0%} (n {len(v)})" for k, v in x.groupby(col)})
    n = json.load(open(W / "judge/relabel_counts.json"))
    po = (n["kept"] * sh["kept"] + n["lost"] * sh["lost"]) / (n["kept"] + n["lost"])
    pf = (n["kept"] * sh["kept"] + n["gained"] * sh["gained"]) / (n["kept"] + n["gained"])
    print(f"judge-accepted share of the whole key-child frame at 18+: old labels {po:.1%}, fixed labels {pf:.1%}")
    print(f"accepted words per 1,000 old-frame words: old {1000 * po:.0f}, fixed {1000 * pf * (n['kept'] + n['gained']) / (n['kept'] + n['lost']):.0f}")
    print("judge speaker answers:", d.groupby("grp").speaker.agg(lambda s: s.value_counts(normalize=True).round(2).to_dict()).to_dict())


if __name__ == "__main__":
    main()
