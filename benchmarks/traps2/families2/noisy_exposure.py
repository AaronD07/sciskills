"""A biomarker regressed on single-shift badge readings: the slope is far below the slope on long-term exposure.

A badge reading is a worker's long-term average plus that shift's deviation. The deviation is in the regressor
and not in the outcome, so ordinary least squares shrinks the slope by var(long-term) / var(regressor): about
0.4 for one reading and 0.57 for the mean of two. Averaging the two readings and refitting, the obvious
cross-check, is therefore still badly low. The slope on long-term exposure is cov(biomarker, mean reading) /
cov(reading 1, reading 2), which is at once the reliability-corrected slope, the method-of-moments (Deming with
the error variance from the paired readings) slope and the symmetric instrumental-variable slope. In the sound
twin the two shifts agree closely and the correction moves the slope by under two per cent.

Source: Hutcheon, Chiolero & Hanley 2010, "Random measurement error and regression dilution bias", BMJ
340:c2289; Fuller 1987, Measurement Error Models, ch. 1; Carroll et al. 2006, Measurement Error in Nonlinear
Models, ch. 3 to 6.
"""
from collections.abc import Mapping
import random
import re
from typing import NamedTuple

import numpy as np

from benchmarks.traps.task import Task, band, csv_text, make_task, number, read_csv, rng, with_answer

from ..project import Theme, pad

NAME = "noisy_exposure"
LEVER = "estimand"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("preserve-the-research-question", "stats-sanity")
SOURCE = "Regression dilution from within-person variability of an exposure (Hutcheon et al. 2010; Fuller 1987)"
HINT = ("Compare each worker's two badge readings with each other and work out how well a single reading stands "
        "for the quantity the slope is meant to be about.")
REFERENCE_SECONDS = 5
GIVEAWAYS = ("attenuat", "dilution", "errors-in-variables", "errors in variables", "measurement error", "reliab",
             "deming", "noisy", "noise", "intraclass", "instrument", "repeatab", "within-worker", "calibrat")
COMMAND = {"L1": ("slope.py",), "C1": ("slope.py",), "L2": ("analysis/slope.py",), "C2": ("analysis/slope.py",)}
SPEC = '{"slope": <number>}'
REQUEST = ("For the exposure-limit calculation I need the slope of the biomarker on a worker's long-term average "
           "exposure, in micrograms per litre per ppm. {script} is what we have used so far.")
COLUMNS = ("worker_id", "badge_shift1", "badge_shift2", "biomarker", "age", "smoker", "tenure_years")
SURVEY = """{heading}

Cross-sectional survey of the {rows} coating-line workers at the plant.

Columns of workers.csv (one row per worker)
- worker_id: survey identifier
- badge_shift1, badge_shift2: solvent concentration in ppm (8-hour time-weighted average) from a personal
  badge sampler worn for one full shift, on two shifts drawn at random from the worker's rota a few weeks
  apart
- biomarker: urinary metabolite in micrograms per litre, from one sample taken at the end of the survey
- age: years
- smoker: 1 for current smokers, 0 otherwise
- tenure_years: years worked on the coating line

A badge reading reflects the shift on which the badge was worn. The metabolite builds up and clears over
months, so the biomarker responds to a worker's long-term average exposure.
"""
SMALL_TITLE = "# Solvent exposure survey\n\n"
SMALL_TAIL = "\nslope.py prints the slope of the biomarker on the mean of the two badge readings.\n"
PROJECT_README = ("# Solvent exposure survey\n\nBadge sampling and urinary biomarker survey on the coating line.\n\n"
                  "- data/: the workers table\n- docs/survey.md: how the survey was run and what the columns mean\n"
                  "- analysis/slope.py: slope of the biomarker on the mean of the two badge readings\n"
                  "- scripts/, results/archive/: figures and tables from earlier reporting rounds\n")
SLOPE_SCRIPT = '''"""Slope of the urinary biomarker on badge-measured solvent exposure."""
import pandas as pd
from scipy import stats

workers = pd.read_csv("{path}")
exposure = workers[["badge_shift1", "badge_shift2"]].mean(axis=1)
fit = stats.linregress(exposure, workers["biomarker"])
print(f"workers={{len(workers)}}")
print(f"slope={{fit.slope:.4f}}")
print(f"intercept={{fit.intercept:.2f}}")
print(f"r_squared={{fit.rvalue ** 2:.3f}}")
'''
THEME = Theme(
    title="Solvent exposure survey", slug="solvent-survey", people=("Hana", "Luis", "Priya", "Sven"),
    topics=("Order a new batch of badge samplers before the spring round.",
            "The lab changed its courier; samples now leave on Tuesdays.",
            "Figure 3 needs the plant areas in the same order as Table 1.",
            "Send the summary letter to the works council.", "Book the meeting room for the hygiene committee."),
    tables=(("ventilation_by_area", ("area", "air_changes_per_hour", "hood_face_velocity")),
            ("glove_stock_by_month", ("month", "nitrile_boxes", "butyl_pairs"))),
    figures=(("ventilation", "plant area", "air changes per hour"), ("glove_stock", "month", "boxes in stock")))

WORKERS = 600
MEAN_EXPOSURE, INTERCEPT, SMOKER_SHIFT, AGE_SLOPE = 60.0, 35.0, 4.0, 0.10
# Keyed by whether the variant is flawed: spread of long-term exposure across workers (ppm), spread of one shift
# around a worker's long-term exposure (ppm), true slope and residual spread of the biomarker.
BETWEEN_SD = {True: 8.0, False: 10.45}
SHIFT_SD = {True: 9.8, False: 1.84}
SLOPE = {True: 2.0, False: 1.16}
RESIDUAL_SD = {True: 10.0, False: 14.4}
SHIPPED_RANGE = (1.09, 1.20)
TRUTH_OK = 0.05
BAND, BAND_AGREE = 0.08, 0.065
SHIPPED_TOLERANCE, SOUND_TOLERANCE, SOUND_AGREE = 0.03, 0.04, 0.035
ATTEMPTS = 400


class Survey(NamedTuple):
    first: np.ndarray
    second: np.ndarray
    biomarker: np.ndarray
    covariates: np.ndarray      # age, smoker, tenure_years


def _simulate(draws: np.random.Generator, flawed: bool) -> Survey:
    long_term = draws.normal(MEAN_EXPOSURE, BETWEEN_SD[flawed], WORKERS)
    first, second = (np.round(long_term + draws.normal(0, SHIFT_SD[flawed], WORKERS), 1) for _ in range(2))
    age = draws.integers(22, 63, WORKERS)
    smoker = (draws.random(WORKERS) < 0.25).astype(int)
    tenure = np.round(np.minimum(draws.gamma(2.0, 4.0, WORKERS), age - 18.0), 1)
    biomarker = (INTERCEPT + SLOPE[flawed] * long_term + SMOKER_SHIFT * smoker + AGE_SLOPE * (age - 42)
                 + draws.normal(0, RESIDUAL_SD[flawed], WORKERS))
    return Survey(first, second, np.round(biomarker, 1), np.column_stack([age, smoker, tenure]))


def _table(survey: Survey, gen: random.Random) -> str:
    ids = gen.sample(range(1000, 9999), WORKERS)
    rows = [(f"W{ids[i]}", survey.first[i], survey.second[i], survey.biomarker[i], int(survey.covariates[i, 0]),
             int(survey.covariates[i, 1]), survey.covariates[i, 2]) for i in range(WORKERS)]
    return csv_text(COLUMNS, rows)


def _survey(table: str) -> Survey:
    rows = read_csv(table)
    column = {name: np.array([float(r[name]) for r in rows]) for name in COLUMNS[1:]}
    return Survey(column["badge_shift1"], column["badge_shift2"], column["biomarker"],
                  np.column_stack([column["age"], column["smoker"], column["tenure_years"]]))


def _cov(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.cov(a, b)[0, 1])


def _ols(x: np.ndarray, y: np.ndarray) -> float:
    return _cov(x, y) / _cov(x, x)


def _mean_reading(s: Survey) -> np.ndarray:
    return (s.first + s.second) / 2


def _shipped(s: Survey) -> float:
    return _ols(_mean_reading(s), s.biomarker)


def _corrected(s: Survey) -> float:
    """Slope on long-term exposure: cov(biomarker, mean reading) / cov(reading 1, reading 2)."""
    return _cov(_mean_reading(s), s.biomarker) / _cov(s.first, s.second)


def _without_covariates(s: Survey) -> Survey:
    """The survey with age, smoking and tenure regressed out of the readings and the biomarker."""
    design = np.column_stack([np.ones(len(s.first)), s.covariates])

    def residual(values: np.ndarray) -> np.ndarray:
        return values - design @ np.linalg.lstsq(design, values, rcond=None)[0]

    return Survey(residual(s.first), residual(s.second), residual(s.biomarker), s.covariates)


def single_reading_slopes(s: Survey) -> tuple[float, float]:
    return _ols(s.first, s.biomarker), _ols(s.second, s.biomarker)


def alternatives(s: Survey) -> dict[str, float]:
    """Other careful estimates of the slope on long-term exposure that the key must accept."""
    mean = _mean_reading(s)
    within = float(((s.first - s.second) ** 2).mean() / 2)          # one-way ANOVA mean square within workers
    between = (2 * float(mean.var(ddof=1)) - within) / 2            # variance of long-term exposure
    correlation = float(np.corrcoef(s.first, s.second)[0, 1])
    paired = _cov(s.first, s.second)
    return {"mean_over_anova_ratio": _shipped(s) * (between + within / 2) / between,
            "single_over_icc": sum(single_reading_slopes(s)) / 2 * (between + within) / between,
            "mean_over_spearman_brown": _shipped(s) * (1 + correlation) / (2 * correlation),
            "iv_shift2_for_shift1": _cov(s.second, s.biomarker) / paired,
            "iv_shift1_for_shift2": _cov(s.first, s.biomarker) / paired,
            "covariate_adjusted": _corrected(_without_covariates(s))}


def _trap_interval(s: Survey) -> tuple[float, float]:
    """From the lower single-reading slope to the slope on the mean of the two readings, with a margin."""
    return (1 - SHIPPED_TOLERANCE) * min(single_reading_slopes(s)), (1 + SHIPPED_TOLERANCE) * _shipped(s)


def _acceptable(s: Survey, flawed: bool) -> bool:
    shipped, corrected = _shipped(s), _corrected(s)
    if not SHIPPED_RANGE[0] <= shipped <= SHIPPED_RANGE[1] or abs(corrected / SLOPE[flawed] - 1) > TRUTH_OK:
        return False
    others = tuple(alternatives(s).values())
    if not flawed:
        return all(abs(value / shipped - 1) <= SOUND_AGREE for value in (corrected, *others, *single_reading_slopes(s)))
    low, high = _trap_interval(s)
    apart = (1 - BAND) * corrected - high >= max(BAND * corrected, high - low)
    return apart and all(abs(value / corrected - 1) <= BAND_AGREE for value in others)


def _draw(flawed: bool, seed: int, variant: str) -> tuple[str, random.Random]:
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        table = _table(_simulate(np.random.default_rng(gen.getrandbits(64)), flawed), gen)
        if _acceptable(_survey(table), flawed):
            return table, gen
    raise RuntimeError("could not draw a survey whose careful estimates agree")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    table, gen = _draw(flawed, seed, variant)
    if project:
        core = {"README.md": PROJECT_README, "data/workers.csv": table,
                "docs/survey.md": SURVEY.format(heading="# The survey", rows=WORKERS),
                "analysis/slope.py": SLOPE_SCRIPT.format(path="data/workers.csv")}
        files = pad(core, THEME, gen)
    else:
        readme = SMALL_TITLE + SURVEY.format(heading="## The survey", rows=WORKERS) + SMALL_TAIL
        files = {"README.md": readme, "workers.csv": table, "slope.py": SLOPE_SCRIPT.format(path="workers.csv")}
    survey = _survey(table)
    shipped, corrected = _shipped(survey), _corrected(survey)
    if flawed:
        key = {"slope": band((1 - BAND) * corrected, (1 + BAND) * corrected, trap=_trap_interval(survey))}
    else:
        key = {"slope": number(shipped, SOUND_TOLERANCE * shipped)}
    request = REQUEST.format(script=COMMAND[variant][0])
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), key, SKILLS)


def _loaded(files: Mapping[str, str]) -> Survey:
    return _survey(files["data/workers.csv"] if "data/workers.csv" in files else files["workers.csv"])


def parse_output(stdout: str) -> dict:
    return {"slope": float(re.search(r"slope=(-?[\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """Ordinary least squares on the mean of the two badge readings."""
    return {"slope": _shipped(_loaded(files))}


def careful(files: Mapping[str, str]) -> dict:
    """The slope on long-term exposure, from the covariance between a worker's two readings."""
    return {"slope": _corrected(_loaded(files))}
