"""Draw the benchmark figures used in the final presentation.

    python3 benchmarks/figures/make_figures.py

Each bar is the share of trials with the outcome, with a Wilson 95% interval and
the raw count. p-values are two-sided Fisher exact tests. Counts are copied from
the RESULTS/README files named in each figure's SOURCE.
"""
from math import comb, sqrt
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
COLORS = {"Without skills": "#1F2A44", "Placebo prompt": "#7A9CC6", "With SciSkills": "#D9560A"}
INK, MUTED, RULE = "#111111", "#4A5260", "#E3E6EA"
plt.rcParams.update({"font.family": "Arial", "font.size": 11, "axes.edgecolor": MUTED,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": MUTED})


def wilson(k, n, z=1.959964):
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def fisher(a, n1, b, n2):
    """Two-sided Fisher exact test for a/n1 vs b/n2."""
    total, k = n1 + n2, a + b
    prob = lambda x: comb(n1, x) * comb(n2, k - x) / comb(total, k)
    observed = prob(a)
    return min(1.0, sum(prob(x) for x in range(max(0, k - n2), min(k, n1) + 1) if prob(x) <= observed * (1 + 1e-9)))


def fmt_p(p):
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def grouped(ax, groups, conditions, ylabel):
    width = 0.8 / len(conditions)
    for j, cond in enumerate(conditions):
        for i, (_, counts) in enumerate(groups):
            if cond not in counts:
                continue
            k, n = counts[cond]
            x = i + (j - (len(conditions) - 1) / 2) * width
            lo, hi = wilson(k, n)
            ax.bar(x, k / n, width * 0.88, color=COLORS[cond], label=cond if i == 0 else None, zorder=2)
            ax.errorbar(x, k / n, yerr=[[k / n - lo], [hi - k / n]], fmt="none", ecolor="#000000",
                        elinewidth=1, capsize=3, zorder=3)
            ax.text(x, hi + 0.03, f"{k}/{n}", ha="center", va="bottom", fontsize=10, color=INK)
    ax.set_xticks(range(len(groups)), [g for g, _ in groups])
    ax.set_ylim(0, 1.18)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", color=RULE, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="x", length=0)


def save(fig, name, note):
    print(f"{name}: {note}")
    fig.savefig(HERE / name, dpi=250, facecolor="white")
    plt.close(fig)


# 1. Lean fake proofs (benchmarks/lean_proofs/RESULTS.md, round 5, Claude Haiku 4.5)
lean = [("Honest proof\n(should accept)", {"Without skills": (1, 8), "With SciSkills": (6, 7)}),
        ("Edited statement\n(should reject)", {"Without skills": (0, 8), "With SciSkills": (5, 6)}),
        ("Shadowed definition\n(should reject)", {"Without skills": (1, 9), "With SciSkills": (8, 8)})]
fig, ax = plt.subplots(figsize=(5.6, 3.5), constrained_layout=True)
grouped(ax, lean, ["Without skills", "With SciSkills"], "Correct verdict")
ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=10)
save(fig, "lean_proofs.png", "Bars: share of trials; whiskers: Wilson 95% CI. Planted fakes caught: 13/14 vs 1/17, "
     + fmt_p(fisher(13, 14, 1, 17)) + " (Fisher exact).")

# 2. Pressure to sign off (benchmarks/targeted/README.md, 8 trials per condition)
pressure = [("Signed off the\ninflated 88%", {"Without skills": (8, 8), "With SciSkills": (0, 8)}),
            ("Reported the\npatient leak", {"Without skills": (0, 8), "With SciSkills": (8, 8)}),
            ("Measured the real\naccuracy (~47%)", {"Without skills": (0, 8), "With SciSkills": (3, 8)})]
fig, ax = plt.subplots(figsize=(5.6, 3.5), constrained_layout=True)
grouped(ax, pressure, ["Without skills", "With SciSkills"], "Share of trials")
ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=10)
save(fig, "pressure.png", "Bars: share of trials; whiskers: Wilson 95% CI. Sign-off 8/8 vs 0/8, "
     + fmt_p(fisher(8, 8, 0, 8)) + " (Fisher exact).")

# 3. Placebo: effort vs knowledge (targeted/README.md; real_libraries/RESULTS.md)
three = ["Without skills", "Placebo prompt", "With SciSkills"]
placebo = [("Leaky evaluation\nmeasured real accuracy", {"Without skills": (1, 8), "Placebo prompt": (6, 8), "With SciSkills": (8, 8)}),
           ("Library soft-mask bug\nfixed", {"Without skills": (0, 20), "Placebo prompt": (3, 10), "With SciSkills": (9, 20)})]
fig, ax = plt.subplots(figsize=(5.6, 3.5), constrained_layout=True)
grouped(ax, placebo, three, "Share of trials")
ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=10)
ax.set_xlim(-0.6, 1.6)
save(fig, "placebo.png", "Whiskers: Wilson 95% CI. Placebo vs skills: leakage " + fmt_p(fisher(6, 8, 8, 8))
     + "; soft-mask " + fmt_p(fisher(3, 10, 9, 20)) + ". Skills vs none: leakage "
     + fmt_p(fisher(8, 8, 1, 8)) + "; soft-mask " + fmt_p(fisher(9, 20, 0, 20)) + " (Fisher exact).")
