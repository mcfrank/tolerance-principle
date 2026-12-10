"""Figure for batch 4: the child-speech judge against a human coder.

Reads batch4_score.json (aggregates only; a copy of ccn2 listening/batch4_score.json, written
by 44_batch4_score.py) and writes batch4_validation.png. Runs anywhere.
Palette checked with the dataviz validator (light surface).
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
J = json.load(open(f"{HERE}/batch4_score.json"))
INK, MUTED, GRID = "#222222", "#666666", "#DDDDDD"
BLUE, RED = "#0072B2", "#D55E00"
BANDS = ["18-22", "22-26", "26-30", "30-99"]
TICKS = ["12–18", "18–22", "22–26", "26–30", "30+"]

plt.rcParams.update({"font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"], "font.size": 10, "text.color": INK,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": MUTED,
                     "axes.edgecolor": MUTED, "axes.linewidth": 0.6})
fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 4.9), gridspec_kw={"wspace": 0.5, "width_ratios": [1.3, 1]})


def series(ax, xs, est, ci, colour, dx, side, label=None):
    xs = [x + dx for x in xs]
    ax.vlines(xs, [100 * c[0] for c in ci], [100 * c[1] for c in ci], color=colour, lw=2, zorder=2)
    ax.plot(xs, [100 * e for e in est], color=colour, lw=0, marker="o", ms=8, mec="white", mew=1.5, zorder=3, label=label)
    for x, e in zip(xs, est):
        ax.annotate(f"{100 * e:.0f}%", (x, 100 * e), xytext=(8 * side, 0), textcoords="offset points",
                    ha="left" if side > 0 else "right", va="center", fontsize=10, color=INK)


# A: share of words that are right, before and after the judge
T, P = J["A_true"], J["A_layer"]
series(a, [1, 2, 3, 4], [P[k]["P"] for k in BANDS], [P[k]["P_ci"] for k in BANDS], BLUE, -0.07, -1, "Words the judge accepts")
series(a, [1, 2, 3, 4], [T[k]["true"] for k in BANDS], [T[k]["true_ci"] for k in BANDS], RED, 0.07, 1, "Every word labelled as the child's")
series(a, [0], [J["B"]["true"]], [J["B"]["true_ci"]], BLUE, 0, 1)
a.legend(loc="lower right", frameon=False, fontsize=9.5, handletextpad=0.3, borderaxespad=0.6, labelspacing=0.5)
a.text(0, 100 * J["B"]["true_ci"][0] - 4, "accepted words\nonly; the rest\nwere not coded", ha="center", va="top", fontsize=8.5, color=MUTED, linespacing=1.25)
a.axvline(0.5, color=GRID, lw=1)
a.set_ylim(0, 100)
a.set_xlim(-0.55, 4.55)
a.set_xticks(range(5))
a.set_xticklabels([f"{t}\n{n}\n{c}" for t, n, c in zip(TICKS, [J["B"]["n"]] + [T[k]["n"] for k in BANDS], [J["B"]["children"]] + [T[k]["children"] for k in BANDS])],
                  fontsize=9, linespacing=1.35)
a.text(-0.03, -0.085, "clips\nchildren", transform=a.transAxes, ha="right", va="top", fontsize=9, color=MUTED, linespacing=1.35)
a.set_ylabel("Words the coder confirms (%)")
a.set_xlabel("Child's age (months)")
a.set_title("How many of the words are right", loc="left", fontsize=11, pad=8)
a.yaxis.grid(True, color=GRID, lw=0.6, zorder=0)

# B: of the words the child said, how many survive each step
C = J["C"]["unweighted"]
steps = [("In the transcript", "recall: transcribed at all"), ("...and labelled\nas the child", "recall: same, fixed labels"),
         ("...and accepted\nby the judge", "recall: same and accepted by the layer")]
ys = [2, 1, 0]
for y, (lab, key) in zip(ys, steps):
    e, (lo, hi) = C[key]["est"], C[key]["ci"]
    b.barh(y, 100 * e, 0.5, color=BLUE, zorder=2)
    b.hlines(y, 100 * lo, 100 * hi, color=INK, lw=1.5, zorder=3)
    b.text(100 * hi + 2, y, f"{100 * e:.0f}%  ({round(e * J['C']['heard'])} of {J['C']['heard']})", va="center", fontsize=10)
b.set_yticks(ys)
b.set_yticklabels([s[0] for s in steps], fontsize=9.5, color=INK, linespacing=1.25)
b.set_xlim(0, 150)
b.set_xticks([0, 25, 50, 75, 100])
b.set_ylim(-0.6, 2.6)
b.set_xlabel("Words the target child said (%)")
b.set_title("How many of the child's words survive", loc="left", fontsize=11, pad=8)
b.xaxis.grid(True, color=GRID, lw=0.6, zorder=0)
b.tick_params(axis="x", colors=MUTED)
for s in ("top", "right"):
    b.spines[s].set_visible(False)

for ax, tag, dx in ((a, "A", -0.11), (b, "B", -0.42)):
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.text(dx, 1.06, tag, transform=ax.transAxes, fontsize=13, fontweight="bold", va="bottom")

L = P["all 18+"]
fig.suptitle("BabyView child-speech judge against a human coder, 18 months and over:\n"
             f"{100 * L['P']:.0f}% of the words it accepts are right ({100 * T['all 18+']['true']:.0f}% before judging), "
             f"and it keeps {100 * L['R']:.0f}% of the right ones",
             x=0.012, y=0.985, ha="left", va="top", fontsize=12, fontweight="bold", linespacing=1.35)
fig.text(0.012, 0.012,
         f"\"Confirms\" = the coder heard the target child say that word. One coder, blind to age and to the judge. A: {T['all 18+']['n']} random child-labelled words at 18+ months\n"
         f"and {J['B']['n']} judge-accepted words at 12\u201318 months, 23 children with CDIs. F1 at 18+: {100 * L['F1']:.0f}% with the judge, {100 * L['F1_all']:.0f}% for trusting every word. "
         f"B: {J['C']['heard']} words the coder heard\nin 40 ten-second windows at 18+ months. Lines: 95% intervals, resampling children. "
         "Two coders agree well at 18+ months (kappa 0.86) but not at 12\u201318 (0.29).\n"
         "Figure drafted with Claude Fable 5.2; not yet reviewed by a human.",
         fontsize=8, color=MUTED, va="bottom", linespacing=1.4)
fig.subplots_adjust(left=0.065, right=0.985, top=0.8, bottom=0.33)
fig.savefig(f"{HERE}/batch4_validation.png", dpi=200, facecolor="white")
print("wrote batch4_validation.png")
