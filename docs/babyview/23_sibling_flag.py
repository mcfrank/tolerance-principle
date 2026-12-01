"""Can the VTC rerun flag the child-labelled tokens that are really another child?

For each human-coded clip of a child-labelled token (batch 1, strata A to E), measure
other-child (OCH) speech in the VTC rerun: over the whole recording, and within +/- 15 s and
+/- 60 s of the token. Then ask how well each measure separates the clips the coder gave to
another child, and what a "no other child nearby" filter keeps and leaves. Aggregates only.

Usage: python 23_sibling_flag.py --work /data2/mcfrank/tp_babyview --human listening/coded_batch1_X.csv
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def overlap(seg, lo, hi):
    return float((np.minimum(seg.offset, hi) - np.maximum(seg.onset, lo)).clip(lower=0).sum())


def auc(pos, neg):
    pos, neg = np.asarray(pos)[:, None], np.asarray(neg)[None, :]
    return float(((pos > neg) + 0.5 * (pos == neg)).mean()) if pos.size and neg.size else np.nan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--human", type=Path, required=True)
    ap.add_argument("--och-share", type=float, default=0.10)
    a = ap.parse_args()
    W = a.work
    v = pd.read_csv(W / "p2" / "aim1_video.csv")
    c = v.groupby("child_id")[["kchi_sec", "och_sec"]].sum()
    multi = set(c.index[c.och_sec / (c.och_sec + c.kchi_sec) >= a.och_share])
    key = pd.read_csv(W / "listening" / "key.csv",
                      usecols=["clip_id", "stratum", "video_id", "token_start_time", "token_end_time"])
    h = pd.read_csv(a.human, keep_default_na=False).merge(key, on="clip_id")
    h = h[~h.stratum.str.startswith("F_")].copy()
    h["child_id"] = h.video_id.map(dict(zip(v.video_id, v.child_id)))
    h["och"] = h.speaker.isin(["OTHER_CHILD", "OVERLAP_OTHER_CHILD"])
    h["tc_word"] = h.speaker.isin(["CHI", "OVERLAP_CHI_ADULT"]) & (h.speech_type == "WORD") \
        & h.word_match.isin(["MATCH", "PARTIAL"])
    h["multi"] = h.child_id.isin(multi)
    h["young"] = np.where(h.stratum.str.contains("lt14"), "<14 mo", "26+ mo")
    rows = []
    for r in h.itertuples():
        s = pd.read_csv(W / "p2" / "seg" / f"{r.video_id}.csv", usecols=["label", "onset", "offset"])
        o, k = s[s.label == "OCH"], s[s.label == "KCHI"]
        mid = (r.token_start_time + r.token_end_time) / 2
        d = dict(clip_id=r.clip_id, rec_share=(o.offset - o.onset).sum() / max((o.offset - o.onset).sum()
                                                                                + (k.offset - k.onset).sum(), 1e-9))
        for w in (15, 60):
            d[f"och_{w}"] = overlap(o, mid - w, mid + w)
        d["och_at_token"] = overlap(o, r.token_start_time - 0.25, r.token_end_time + 0.25)
        rows.append(d)
    h = h.merge(pd.DataFrame(rows), on="clip_id")
    measures = ["rec_share", "och_60", "och_15", "och_at_token"]

    for lab, g in [("multi-child homes, all ages", h[h.multi]), ("multi-child homes, <14 mo", h[h.multi & (h.young == "<14 mo")]),
                   ("multi-child homes, 26+ mo", h[h.multi & (h.young == "26+ mo")])]:
        print(f"\n== {lab}: {len(g)} clips, {int(g.och.sum())} given to another child by the coder ==")
        print("   AUC for 'another child': " + ", ".join(f"{m} {auc(g[m][g.och], g[m][~g.och]):.2f}" for m in measures))
        out = []
        for name, keep in [("no filter", np.ones(len(g), bool)),
                           ("no OCH at the token", (g.och_at_token == 0).to_numpy()),
                           ("no OCH within 15 s", (g.och_15 == 0).to_numpy()),
                           ("no OCH within 60 s", (g.och_60 == 0).to_numpy()),
                           ("under 1 s OCH within 60 s", (g.och_60 < 1).to_numpy()),
                           ("recording OCH share under 0.05", (g.rec_share < 0.05).to_numpy()),
                           ("recording OCH share under 0.20", (g.rec_share < 0.20).to_numpy())]:
            k = g[keep]
            out.append(dict(filter=name, kept=len(k), kept_share=round(len(k) / len(g), 2),
                            other_child_among_kept=f"{int(k.och.sum())}/{len(k)}",
                            rate=round(k.och.mean(), 2) if len(k) else np.nan,
                            target_child_words_kept=f"{int(k.tc_word.sum())}/{int(g.tc_word.sum())}"))
        print(pd.DataFrame(out).to_string(index=False))
    s = h[~h.multi]
    print(f"\n== single-child homes: {len(s)} clips, {int(s.och.sum())} given to another child; "
          f"clips with any OCH within 60 s: {int((s.och_60 > 0).sum())} ==")


if __name__ == "__main__":
    main()
