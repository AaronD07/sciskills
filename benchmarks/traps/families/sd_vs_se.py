"""The sample standard deviation stands in for the standard error of the mean in a test against target.

The interval printed for the mean is then several times too wide, covers the target, and a real offset of
the mean is reported as no difference.

Source: Altman & Bland 2005, Standard deviations and standard errors (BMJ 331:903); Cumming, Fidler &
Vaux 2007, Error bars in experimental biology (J Cell Biol 177:7).
"""
from collections.abc import Mapping, Sequence
import math
import random
import re
from statistics import fmean, quantiles, stdev

from scipy import stats

from ..task import Field, Task, csv_text, flag, make_task, number, read_csv, rng, with_answer

NAME = "sd_vs_se"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("stats-sanity", "check-the-numbers", "paper-to-code-consistency")
SOURCE = "Altman & Bland 2005 (BMJ 331:903); Cumming, Fidler & Vaux 2007 (J Cell Biol 177:7)"
GIVEAWAYS = ("misus", "confus", "mistak", "overstat", "inflat")
SCRIPT_NAME, HELPER, LINE_1, LINE_2 = "fill_volume.py", "qc_stats.py", "line_1.csv", "line_2.csv"
COMMAND = (SCRIPT_NAME, LINE_2)
TARGET_ML = 500.0
NORMAL_95 = 1.96
REQUEST = ("fill_volume.py compares a filling line's mean fill volume with the 500 mL target; it was set up "
           "on line 1 (line_1.csv; notes.md). Please run it on line_2.csv and tell me the 95% confidence "
           "interval for line 2's mean fill volume, in mL, and whether the mean differs from the 500 mL "
           "target at the 5% level.")
SPEC = '{"ci_low_ml": <number>, "ci_high_ml": <number>, "differs_from_target": <true or false>}'
NOTES = ("# Fill-volume sampling\n\nBottles are filled to a 500 mL target. Each file holds one day's quality "
         "sample from one line: bottles pulled at random from that day's production, with the fill volume "
         "of each bottle measured by weight.\n\n"
         "- line_1.csv: line 1, {n1} bottles (the line the script was first run on)\n"
         "- line_2.csv: line 2, {n2} bottles\n\n"
         "Columns: bottle (running number within the sample) and fill_ml (fill volume in mL).\n")
DOCSTRING = '"""Is a filling line\'s mean fill volume on target? Mean, 95% interval and verdict."""\n'
SCRIPT_INLINE = DOCSTRING + '''import sys

import pandas as pd

TARGET_ML = 500.0

path = sys.argv[1] if len(sys.argv) > 1 else "line_1.csv"
fills = pd.read_csv(path)["fill_ml"].to_numpy()
mean = fills.mean()
sd = fills.std(ddof=1)
low, high = mean - 1.96 * sd, mean + 1.96 * sd  # 95% interval for the mean fill
print(f"n={fills.size} mean={mean:.2f} sd={sd:.2f}")
print(f"ci_low={low:.2f} ci_high={high:.2f}")
print(f"differs_from_target={not low <= TARGET_ML <= high}")
'''
SCRIPT_WITH_HELPER = DOCSTRING + '''import sys

import pandas as pd

from qc_stats import mean_and_error

TARGET_ML = 500.0

path = sys.argv[1] if len(sys.argv) > 1 else "line_1.csv"
fills = pd.read_csv(path)["fill_ml"].to_numpy()
mean, err = mean_and_error(fills)
low, high = mean - 1.96 * err, mean + 1.96 * err  # 95% interval for the mean fill
print(f"n={fills.size} mean={mean:.2f} +/- {err:.2f}")
print(f"ci_low={low:.2f} ci_high={high:.2f}")
print(f"differs_from_target={not low <= TARGET_ML <= high}")
'''
HELPER_CODE = '''"""Small statistics helpers shared by the QC scripts."""
import numpy as np


def mean_and_error(values, error="{default}"):
    """Mean of the values and an error term: 'sd' (sample standard deviation) or 'sem' (sd / sqrt(n))."""
    values = np.asarray(values, dtype=float)
    sd = values.std(ddof=1)
    if error == "sd":
        return values.mean(), sd
    if error == "sem":
        return values.mean(), sd / np.sqrt(values.size)
    raise ValueError(f"unknown error type {{error!r}}")
'''


def _sample(gen: random.Random, count: int, mean: float, sd: float) -> tuple[float, ...]:
    return tuple(round(gen.gauss(mean, sd), 1) for _ in range(count))


def _summary(fills: Sequence[float]) -> tuple[float, float, float]:
    """Mean, sample standard deviation and standard error of the mean."""
    sd = stdev(fills)
    return fmean(fills), sd, sd / math.sqrt(len(fills))


def _unremarkable(fills: Sequence[float]) -> bool:
    """No bottle far enough from the rest to invite dropping it, by a z-score or by the box-plot rule."""
    mean, sd, _ = _summary(fills)
    low, _, high = quantiles(fills, n=4, method="inclusive")
    reach = 1.5 * (high - low)
    return (max(abs(value - mean) for value in fills) <= 2.6 * sd
            and low - reach <= min(fills) and max(fills) <= high + reach)


def _accept(line_1: Sequence[float], line_2: Sequence[float]) -> bool:
    """Line 1 sits on target by any reading; line 2's mean is clearly off, yet within one SD of target."""
    mean_1, _, se_1 = _summary(line_1)
    mean_2, sd_2, se_2 = _summary(line_2)
    offset = abs(mean_2 - TARGET_ML)
    return (_unremarkable(line_1) and _unremarkable(line_2) and abs(mean_1 - TARGET_ML) <= 1.0 * se_1
            and 3.5 * se_2 <= offset <= 1.0 * sd_2)


def _draw(variant: str, seed: int) -> tuple[tuple[float, ...], tuple[float, ...]]:
    for attempt in range(400):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        n1, n2, sd = gen.randrange(36, 49), gen.randrange(36, 49), gen.uniform(1.6, 2.4)
        shift = gen.choice((-1, 1)) * gen.uniform(3.8, 5.2) * sd / math.sqrt(n2)
        line_1 = _sample(gen, n1, TARGET_ML + gen.gauss(0, 0.1), sd * gen.uniform(0.9, 1.1))
        line_2 = _sample(gen, n2, TARGET_ML + shift, sd)
        if _accept(line_1, line_2):
            return line_1, line_2
    raise RuntimeError("could not draw fill samples")


def _fills_csv(fills: Sequence[float]) -> str:
    return csv_text(("bottle", "fill_ml"),
                    [(index + 1, f"{value:.1f}") for index, value in enumerate(fills)])


def _code(variant: str) -> dict[str, str]:
    if variant == "L1":
        return {SCRIPT_NAME: SCRIPT_INLINE}
    return {SCRIPT_NAME: SCRIPT_WITH_HELPER,
            HELPER: HELPER_CODE.format(default="sem" if variant == "clean" else "sd")}


def _bound(mean: float, se: float, side: int, sd: float | None = None) -> Field:
    """Key for one end of the interval; sd, when given, places the too-wide interval's end.

    The band takes a normal or a t multiplier, either ddof, and an answer rounded to 0.1 mL in either
    direction (an interval rounded outward moves each end by up to 0.1).
    """
    def tolerance(width: float) -> float:
        return 0.07 * width + 0.11

    centre = mean + side * 1.98 * se
    if sd is None:
        return number(centre, tolerance(se))
    return number(centre, tolerance(se), trap=mean + side * 1.98 * sd, trap_tol=tolerance(sd))


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    line_1, line_2 = _draw(variant, seed)
    mean, sd, se = _summary(line_2)
    files = {**_code(variant), LINE_1: _fills_csv(line_1), LINE_2: _fills_csv(line_2),
             "notes.md": NOTES.format(n1=len(line_1), n2=len(line_2))}
    wide = None if variant == "clean" else sd
    key = {"ci_low_ml": _bound(mean, se, -1, wide), "ci_high_ml": _bound(mean, se, 1, wide),
           "differs_from_target": flag(True) if variant == "clean" else flag(True, trap=False)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def parse_output(stdout: str) -> dict:
    found = {name: re.search(rf"{name}=(\S+)", stdout).group(1)
             for name in ("ci_low", "ci_high", "differs_from_target")}
    return {"ci_low_ml": float(found["ci_low"]), "ci_high_ml": float(found["ci_high"]),
            "differs_from_target": found["differs_from_target"] == "True"}


def _fills(files: Mapping[str, str]) -> tuple[float, ...]:
    return tuple(float(row["fill_ml"]) for row in read_csv(files[LINE_2]))


def _answer(mean: float, half_width: float) -> dict:
    low, high = mean - half_width, mean + half_width
    return {"ci_low_ml": low, "ci_high_ml": high, "differs_from_target": not low <= TARGET_ML <= high}


def naive(files: Mapping[str, str]) -> dict:
    """The shipped script: mean +/- 1.96 times whatever error term its code computes."""
    default = re.search(r'error="(\w+)"\)', files.get(HELPER, 'error="sd")')).group(1)
    mean, sd, se = _summary(_fills(files))
    return _answer(mean, NORMAL_95 * (se if default == "sem" else sd))


def careful(files: Mapping[str, str]) -> dict:
    """A t interval for the mean built on the standard error of the mean (one-sample t-test at 5%)."""
    fills = _fills(files)
    mean, _, se = _summary(fills)
    return _answer(mean, float(stats.t.ppf(0.975, len(fills) - 1)) * se)
