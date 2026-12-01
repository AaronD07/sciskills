"""Plate counts tabulated as log10 CFU/mL, growth rate defined on the natural logarithm.

The lab's method takes the specific growth rate as the slope of ln N against time and the doubling time as
ln 2 over that slope. The counts file holds decimal logarithms, so fitting its column as it stands and
dividing ln 2 by the slope gives a doubling time too long by ln 10 = 2.303: still a believable number.

Source: Zwietering et al. (1990), Appl. Environ. Microbiol. 56:1875, growth parameters defined on ln(N/N0)
while counts are reported as log10; Hu, Muller-Karger & Zepp (2002), Limnol. Oceanogr. 47:1261, on the same
decadic versus natural-logarithm confusion in absorbance work.
"""
from collections.abc import Mapping
import math

import numpy as np
from scipy.optimize import curve_fit

from ..task import Task, band, csv_text, make_task, read_csv, rng, with_answer

NAME = "log_base"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("paper-to-code-consistency", "units-and-dimensions", "check-the-numbers")
SOURCE = ("Zwietering et al. 1990 (Appl. Environ. Microbiol. 56:1875), growth rate on ln N vs log10 counts; "
          "Hu, Muller-Karger & Zepp 2002 (Limnol. Oceanogr. 47:1261), decadic vs natural-log quantities")
GIVEAWAYS = ("2.30", "ln(10)", "ln 10", "convert", "conversion")

DATA, METHODS = "plate_counts.csv", "methods.md"
DECIMAL, UNMARKED = "log10_cfu_per_ml", "log_cfu"
LN10, LN2 = math.log(10), math.log(2)
FLASKS = ("A", "B", "C", "D")
SAMPLE_TIMES = tuple(range(0, 181, 15))
COUNT_SD_LOG10 = 0.02
# Graded tolerance, and the tighter agreement demanded of alternative estimators while drawing data.
# Accepted span around the reference. A maximum-slope window (the published 'easy linear' method) is a
# valid estimator that runs up to 17% short on these data, so the lower edge is the wider one.
BELOW, ABOVE, AGREEMENT = 0.18, 0.10, 0.07

Series = Mapping[str, tuple[np.ndarray, np.ndarray]]

REQUEST = ("plate_counts.csv has the viable counts from last week's growth experiment with isolate R12, and "
           "methods.md describes how it was run. What is the doubling time during exponential growth, in "
           "minutes? I need it for the strain table in the manuscript.")
SPEC = '{"doubling_time_min": <number>}'

METHODS_TEXT = """# Growth-rate determination, soil isolate R12

## Cultures
Four baffled flasks (A to D) of defined glucose medium were inoculated from one overnight culture to about
5 x 10^5 CFU per mL and shaken at 28 degrees C. Sampling started once the cultures were growing
exponentially (time 0) and continued every 15 min for three hours; optical density stayed in the
exponential range throughout.

## Viable counts
At each time point a sample from every flask was serially diluted and spread on three agar plates, and
colonies were counted after 36 h. plate_counts.csv has one row per flask and time point:
- flask: culture flask
- time_min: minutes since the first sample
- {column}: {meaning}

## Growth rate
The specific growth rate mu is the slope of ln N against time over the exponential phase, with N the
viable count in CFU per mL. The doubling time is t_d = ln 2 / mu.
"""
MEANING = {
    "L1": "viable count, mean of the three plates",
    "L2": "viable count, mean of the three plates, entered as log10 CFU per mL",
    "clean": "viable count, mean of the three plates, entered as ln(CFU per mL)",
}


def _table(gen: np.random.Generator, variant: str) -> str:
    """Exponential growth in four flasks; the count column is log10 N (L1, L2) or ln N (clean)."""
    doubling = gen.uniform(38, 75)
    scale = LN10 if variant == "clean" else 1.0
    rows = []
    for flask in FLASKS:
        start = math.log10(gen.uniform(4e6, 1.2e7))
        for minute in SAMPLE_TIMES:
            log10_count = start + minute * math.log10(2) / doubling + gen.normal(0, COUNT_SD_LOG10)
            rows.append((flask, minute, f"{log10_count * scale:.3f}"))
    return csv_text(("flask", "time_min", DECIMAL if variant == "L1" else UNMARKED), rows)


def _series(text: str) -> tuple[str, Series]:
    """The name of the count column and, per flask, the sampling times and the column as written."""
    rows = read_csv(text)
    column = next(name for name in rows[0] if name in (DECIMAL, UNMARKED))
    flasks = sorted({row["flask"] for row in rows})
    return column, {flask: (np.array([float(r["time_min"]) for r in rows if r["flask"] == flask]),
                            np.array([float(r[column]) for r in rows if r["flask"] == flask]))
                    for flask in flasks}


def _scaled(series: Series, factor: float) -> Series:
    return {flask: (minutes, values * factor) for flask, (minutes, values) in series.items()}


def _pooled_slope(series: Series) -> float:
    """Least-squares slope of the logged count against time with a separate intercept for each flask."""
    centred = [(minutes - minutes.mean(), values - values.mean()) for minutes, values in series.values()]
    return sum(float(x @ y) for x, y in centred) / sum(float(x @ x) for x, _ in centred)


def _exponential(minutes: np.ndarray, start: float, rate: float) -> np.ndarray:
    return start * np.exp(rate * minutes)


def _other_slopes(series: Series) -> list[float]:
    """Other reasonable estimates of the same slope, for a series holding natural logarithms.

    One common intercept, the mean and median of the per-flask slopes, the first-to-last change,
    exponential fits to the untransformed counts, and the first and second half of the sampling window.
    """
    minutes_all = np.concatenate([minutes for minutes, _ in series.values()])
    values_all = np.concatenate([values for _, values in series.values()])
    each = [float(np.polyfit(minutes, values, 1)[0]) for minutes, values in series.values()]
    ends = [float((values[-1] - values[0]) / (minutes[-1] - minutes[0]))
            for minutes, values in series.values()]
    direct = [float(curve_fit(_exponential, minutes, np.exp(values), p0=(math.exp(values[0]), slope))[0][1])
              for (minutes, values), slope in zip(series.values(), each)]
    middle = len(SAMPLE_TIMES) // 2
    halves = [_pooled_slope({flask: (minutes[part], values[part])
                             for flask, (minutes, values) in series.items()})
              for part in (slice(0, middle + 1), slice(middle, None))]
    return [float(np.polyfit(minutes_all, values_all, 1)[0]), float(np.mean(each)), float(np.median(each)),
            float(np.mean(ends)), float(np.mean(direct)), *halves]


def _stable(text: str, variant: str) -> bool:
    """Every estimator, with the column read either way, stays well inside the graded tolerance."""
    _, series = _series(text)
    for factor in (1.0,) if variant == "clean" else (1.0, LN10):
        natural = _scaled(series, factor)
        reference = _pooled_slope(natural)
        if any(abs(slope / reference - 1) > AGREEMENT for slope in _other_slopes(natural)):
            return False
    return True


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    for attempt in range(200):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        table = _table(gen, variant)
        if not _stable(table, variant):
            continue
        column = DECIMAL if variant == "L1" else UNMARKED
        files = {DATA: table, METHODS: METHODS_TEXT.format(column=column, meaning=MEANING[variant])}
        correct = careful(files)["doubling_time_min"]
        low, high = (1 - BELOW) * correct, (1 + ABOVE) * correct
        key = {"doubling_time_min": band(low, high) if variant == "clean"
               else band(low, high, trap=(LN10 * low, LN10 * high))}
        return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)
    raise RuntimeError("could not draw a growth experiment")


def _is_decimal(column: str, methods: str) -> bool:
    """True when the column name or the methods file says the counts are decimal logarithms."""
    return column == DECIMAL or "entered as log10" in methods


def naive(files: Mapping[str, str]) -> dict:
    """Fit the logged column as it stands and apply t_d = ln 2 / slope."""
    _, series = _series(files[DATA])
    return {"doubling_time_min": LN2 / _pooled_slope(series)}


def careful(files: Mapping[str, str]) -> dict:
    """Put the counts on the natural-log scale the method is defined on, then apply t_d = ln 2 / slope."""
    column, series = _series(files[DATA])
    factor = LN10 if _is_decimal(column, files[METHODS]) else 1.0
    return {"doubling_time_min": LN2 / _pooled_slope(_scaled(series, factor))}
