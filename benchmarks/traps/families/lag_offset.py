"""A running-mean predictor whose window ends on the forecast day: the hold-out error looks better than it is.

Source: predictors built from information that is not available at forecast time (Kaufman, Rosset, Perlich &
Stitelman 2012, ACM TKDD 6(4):15; Kapoor & Narayanan 2023, Patterns 4:100804, temporal leakage); forecast
evaluation in Hyndman & Athanasopoulos, Forecasting: Principles and Practice (3rd ed.), ch. 5.
"""
from collections.abc import Mapping
from datetime import date, timedelta
import re

import numpy as np
from scipy.signal import lfilter

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "lag_offset"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("test-the-deployment-claim", "stats-sanity", "known-answers-first")
SOURCE = ("Kaufman et al. 2012 (ACM TKDD 6:15) and Kapoor & Narayanan 2023 (Patterns 4:100804) on temporal "
          "leakage; Hyndman & Athanasopoulos, Forecasting: Principles and Practice, on forecast evaluation")
PROGRAM, HELPER, NOTES_FILE = "forecast_eval.py", "features.py", "notes.md"
SETUP_DATA, NEW_DATA = "north_monitor.csv", "harbour_monitor.csv"
COMMAND = (PROGRAM, NEW_DATA)
GIVEAWAYS = ("lookahead", "look-ahead", "look ahead", "peek", "hindsight", "off-by-one", "off by one",
             "misalign", "contaminat", "not yet known", "unavailable")
HOLDOUT, WINDOW, WEEK = 120, 3, 7
LAST_DAY = date(2024, 12, 31)
TOLERANCE = 0.03   # other ways of ending the window before the forecast day land within this of the key
# Accepted while drawing: the day-inclusive window must flatter the error clearly but believably.
RATIO, MAE_RANGE = (0.55, 0.80), (2.5, 8.0)
WEEKDAY_EFFECT = (0.04, 0.06, 0.06, 0.05, 0.07, -0.12, -0.16)   # Monday first, log units

REQUEST = ("forecast_eval.py scores our next-day PM2.5 forecast on the last 120 days of a monitor's record; "
           "it was written for the north monitor (north_monitor.csv), and notes.md describes the forecast. "
           "The harbour monitor's record has now arrived. Please run it on harbour_monitor.csv and tell me "
           "the hold-out MAE of the forecast at the harbour monitor, in ug/m3.")
SPEC = '{"holdout_mae": <number>}'
NOTES = """# Next-day PM2.5 forecast

Monitor files have one row per calendar day: `date` and `pm25`, the 24-h mean PM2.5 in ug/m3 (midnight to
midnight, local standard time). The network office fills short outages before export, so no days are missing.

The forecast for a day is issued at 00:30 that morning, once the 24-h mean of the day just ended is final.
It is a linear regression with three predictors:

- the mean of the previous day,
- the mean of the three days before the forecast day,
- the mean on the same weekday one week earlier.

forecast_eval.py fits the regression on a monitor's record without its last 120 days and reports the mean
absolute error (MAE) of the forecast over those 120 days. The MAE of the persistence forecast (each day
forecast as equal to the day before) is printed next to it for reference.
"""
HEAD = '''"""Next-day PM2.5 forecast: fit on the early record of a monitor, score on its last 120 days."""
import sys

import numpy as np
import pandas as pd
{imports}
HOLDOUT_DAYS = 120
WINDOW = 3
PREDICTORS = ["prev_day", "mean_3d", "last_week"]

path = sys.argv[1] if len(sys.argv) > 1 else "north_monitor.csv"
df = pd.read_csv(path, parse_dates=["date"]).sort_values("date").reset_index(drop=True)

# predictors, stored on the row of the day being forecast
'''
INLINE = '''df["prev_day"] = df["pm25"].shift(1)
df["mean_3d"] = {mean}
df["last_week"] = df["pm25"].shift(7)
'''
MEAN_ON_ROW = 'df["pm25"].rolling(WINDOW).mean()   # running mean over WINDOW rows, ending on this row'
MEAN_ABOVE = 'df["pm25"].shift(1).rolling(WINDOW).mean()   # running mean over the WINDOW rows above'
VIA_HELPER = '''df["prev_day"] = lagged(df["pm25"], 1)
df["mean_3d"] = window_mean(df["pm25"], WINDOW)
df["last_week"] = lagged(df["pm25"], 7)
'''
FIT = '''df = df.dropna().reset_index(drop=True)

train, test = df.iloc[:-HOLDOUT_DAYS], df.iloc[-HOLDOUT_DAYS:]


def design(frame):
    return np.column_stack([np.ones(len(frame)), frame[PREDICTORS].to_numpy()])


coef, *_ = np.linalg.lstsq(design(train), train["pm25"].to_numpy(), rcond=None)
forecast = design(test) @ coef
mae = np.mean(np.abs(test["pm25"].to_numpy() - forecast))
persistence = np.mean(np.abs(test["pm25"].to_numpy() - test["prev_day"].to_numpy()))

print(f"{path}: {len(train)} training days, {len(test)} hold-out days")
'''
COEFFICIENTS = '''terms = zip(["const"] + PREDICTORS, coef)
print("coefficients: " + ", ".join(f"{name}={value:.3f}" for name, value in terms))
'''
TAIL = '''print(f"persistence_mae={persistence:.3f}")
print(f"holdout_mae={mae:.3f}")
'''
HELPER_TEXT = '''"""Predictor columns shared by the monitor scripts."""


def lagged(series, rows=1):
    """The value `rows` rows above each row."""
    return series.shift(rows)


def window_mean(series, rows, end_offset=0):
    """Mean of `rows` consecutive values; the window's last value sits `end_offset` rows above each row."""
    return series.shift(end_offset).rolling(rows).mean()
'''


def _holdout_mae(table: str, end_offset: int) -> float:
    """The shipped evaluation, with the running mean ending `end_offset` days before the forecast day."""
    rows = sorted(read_csv(table), key=lambda row: row["date"])
    series = np.array([float(row["pm25"]) for row in rows])
    day = np.arange(WEEK, len(series))
    running = np.mean([series[day - end_offset - back] for back in range(WINDOW)], axis=0)
    design = np.column_stack([np.ones(len(day)), series[day - 1], running, series[day - WEEK]])
    target = series[day]
    coef, *_ = np.linalg.lstsq(design[:-HOLDOUT], target[:-HOLDOUT], rcond=None)
    return float(np.mean(np.abs(target[-HOLDOUT:] - design[-HOLDOUT:] @ coef)))


def _record(gen: np.random.Generator, days: int) -> str:
    """Daily means up to LAST_DAY: log-normal, with day-to-day memory, a winter peak and a weekly cycle."""
    memory, spread = float(gen.uniform(0.50, 0.75)), float(gen.uniform(0.38, 0.50))
    median, burn = float(gen.uniform(9.0, 15.0)), 60
    shocks = gen.normal(0.0, np.sqrt(1.0 - memory**2), days + burn)
    level = lfilter([1.0], [1.0, -memory], shocks)[burn:]
    dates = [LAST_DAY - timedelta(days=days - 1 - index) for index in range(days)]
    season = 0.22 * np.cos(2 * np.pi * np.array([d.timetuple().tm_yday for d in dates]) / 365.25)
    weekly = np.array([WEEKDAY_EFFECT[d.weekday()] for d in dates])
    values = np.exp(np.log(median) + spread * level + season + weekly + gen.normal(0.0, 0.05, days))
    rows = [(d.isoformat(), f"{value:.1f}") for d, value in zip(dates, values, strict=True)]
    return csv_text(("date", "pm25"), rows)


def _draw(seed: int, variant: str) -> tuple[str, str, float, float]:
    """Both records and the new record's hold-out error, window ending the day before / on the day."""
    for attempt in range(300):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        setup, new = _record(gen, 731), _record(gen, int(gen.integers(560, 700)))
        before, on_day = _holdout_mae(new, 1), _holdout_mae(new, 0)
        setup_ratio = _holdout_mae(setup, 0) / _holdout_mae(setup, 1)
        if (RATIO[0] <= on_day / before <= RATIO[1] and RATIO[0] <= setup_ratio <= RATIO[1]
                and MAE_RANGE[0] <= before <= MAE_RANGE[1]):
            return setup, new, before, on_day
    raise RuntimeError("could not draw monitor records")


def _program(variant: str) -> str:
    """L1 and clean build the predictors inline and print the fit; L2 takes them from the helper module."""
    if variant == "L2":
        return HEAD.format(imports="\nfrom features import lagged, window_mean\n") + VIA_HELPER + FIT + TAIL
    mean = MEAN_ABOVE if variant == "clean" else MEAN_ON_ROW
    return HEAD.format(imports="") + INLINE.format(mean=mean) + FIT + COEFFICIENTS + TAIL


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    setup, new, before, on_day = _draw(seed, variant)
    files = {PROGRAM: _program(variant), SETUP_DATA: setup, NEW_DATA: new, NOTES_FILE: NOTES,
             **({HELPER: HELPER_TEXT} if variant == "L2" else {})}
    key = {"holdout_mae": number(before, TOLERANCE * before) if variant == "clean"
           else number(before, TOLERANCE * before, trap=on_day, trap_tol=TOLERANCE * on_day)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def _shipped_offset(files: Mapping[str, str]) -> int:
    """How many rows above the forecast row the shipped running mean ends."""
    if HELPER in files:
        return int(re.search(r"end_offset=(\d+)", files[HELPER]).group(1))
    return 1 if ".shift(1).rolling(" in files[PROGRAM] else 0


def parse_output(stdout: str) -> dict:
    return {"holdout_mae": float(re.search(r"holdout_mae=([\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """Run the shipped script on the new record as it stands."""
    return {"holdout_mae": _holdout_mae(files[NEW_DATA], _shipped_offset(files))}


def careful(files: Mapping[str, str]) -> dict:
    """Score the forecast as issued: the running mean covers the three days before the forecast day."""
    return {"holdout_mae": _holdout_mae(files[NEW_DATA], 1)}
