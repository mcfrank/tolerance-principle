"""Figure for the full judge pass over 2026.2: accepted share by age, and why words are rejected.

Reads full_pass_summary.json (aggregates only; a copy of ccn2 judge/full_2026_2/summary.json,
written by 41_full_pass_summary.py) and writes full_pass_by_age.png. Runs anywhere.
Palette checked with the dataviz validator (light surface, adjacent pairs).
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(f"{HERE}/full_pass_summary.json"))
BANDS = ["<12", "12-18", "18-22", "22-26", "26-30", "30+"]
TICKS = ["under 12", "12–18", "18–22", "22–26", "26–30", "30+"]
INK, MUTED, GRID = "#222222", "#666666", "#DDDDDD"
BLUE = "#0072B2"
CLASSES = [  # label, colour, summary keys folded into it
    ("Accepted: target child,\nthat word", BLUE, ["ok"]),
    ("Target child heard,\nbut not that word", "#E69F00", ["3 target child, other word"]),
    ("Adult", "#AA3377", ["1 adult"]),
    ("Another child", "#009E73", ["2 other child"]),
    ("Media, silence\nor unclear", "#D55E00", ["1 media", "3 no speech", "unclear who spoke"]),
]

plt.rcParams.update({"font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"], "font.size": 10, "text.color": INK,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": MUTED,
                     "axes.edgecolor": MUTED, "axes.linewidth": 0.6})
fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 4.9), gridspec_kw={"wspace": 0.24})
x = range(len(BANDS))

# A: accepted share with the interval over children
acc = [S["by_band"][k]["accepted_pct"] for k in BANDS]
lo = [S["boot95_children"][k][0] for k in BANDS]
hi = [S["boot95_children"][k][1] for k in BANDS]
a.vlines(x, lo, hi, color=BLUE, lw=2, zorder=2)
a.plot(x, acc, color=BLUE, lw=2, marker="o", ms=8, mec="white", mew=1.5, zorder=3)
for i, v in enumerate(acc):
    a.annotate(f"{v:.0f}%", (i, v), xytext=(9, -3), textcoords="offset points", ha="left", va="top",
               fontsize=10, color=INK)
a.set_ylim(0, 100)
a.set_xlim(-0.5, len(BANDS) - 0.2)
a.set_xticks(list(x))
a.set_xticklabels([f"{t}\n{S['by_band'][k]['n'] / 1000:,.0f}K\n{S['by_band'][k]['children']}"
                   for t, k in zip(TICKS, BANDS)], fontsize=9, linespacing=1.35)
a.text(-0.03, -0.085, "words\nchildren", transform=a.transAxes, ha="right", va="top", fontsize=9, color=MUTED,
       linespacing=1.35)
a.set_ylabel("Child-labelled words accepted (%)")
a.set_title("Accepted share rises with age", loc="left", fontsize=11, pad=8)
a.text(0.02, 0.96, "Bars: 95% interval,\nresampling children", transform=a.transAxes, va="top",
       fontsize=9, color=MUTED)

# B: what every word is, by age
bottom = [0.0] * len(BANDS)
for label, colour, keys in CLASSES:
    v = [sum(S["problem_pct_by_band"][k][c] for c in keys) for k in BANDS]
    b.bar(x, v, 0.72, bottom=bottom, color=colour, edgecolor="white", linewidth=1.5, label=label, zorder=2)
    for i, (vv, bb) in enumerate(zip(v, bottom)):
        if vv >= 5:
            b.text(i, bb + vv / 2, f"{vv:.0f}", ha="center", va="center", fontsize=9,
                   color="white" if colour in (BLUE, "#AA3377") else INK)
    bottom = [p + q for p, q in zip(bottom, v)]
b.set_ylim(0, 100)
b.set_xticks(list(x))
b.set_xticklabels(TICKS, fontsize=9)
b.set_ylabel("Share of child-labelled words (%)")
b.set_title("Why words are rejected: what the judge heard", loc="left", fontsize=11, pad=8)
h, l = b.get_legend_handles_labels()
b.legend(h[::-1], l[::-1], loc="upper left", bbox_to_anchor=(1.01, 1.0), frameon=False, fontsize=9,
         handlelength=1.1, handleheight=1.1, labelspacing=0.9, borderaxespad=0)

for ax, tag in ((a, "A"), (b, "B")):
    ax.set_xlabel("Child's age (months)")
    ax.yaxis.grid(True, color=GRID, lw=0.6, zorder=0)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.text(-0.13, 1.06, tag, transform=ax.transAxes, fontsize=13, fontweight="bold", va="bottom")

c = S["checks"]
fig.suptitle(f"BabyView 2026.2: {S['overall']['accepted_pct']:.0f}% of words labelled as the child's are "
             "accepted as the target child saying that word", x=0.012, ha="left", fontsize=12.5, fontweight="bold")
fig.text(0.012, 0.012,
         f"{c['words_judged'] / 1e6:.2f} million child-labelled words, {c['children']} children, "
         f"{c['recordings']:,} recordings. Each word judged from audio by Gemini 4 Argon (accept at 50 of 100); "
         "these are the model's decisions, not human codes.\n"
         "The model under-counts other children, so the split between \"another child\" and \"not that word\" is "
         "approximate. Figure drafted with Claude Fable 5.2; not yet reviewed by a human.",
         fontsize=8, color=MUTED, va="bottom", linespacing=1.4)
fig.subplots_adjust(left=0.07, right=0.815, top=0.84, bottom=0.29)
fig.savefig(f"{HERE}/full_pass_by_age.png", dpi=200, facecolor="white")
print("wrote full_pass_by_age.png")
