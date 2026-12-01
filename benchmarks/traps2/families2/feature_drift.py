"""A precomputed feature does not match its documented definition and carries the day being forecast.

The feature table of a day-ahead demand model documents roll7 as the mean demand over the seven days before
the forecast day. In the flawed variants the column holds the centred seven-day mean (three days before to
three days after), so it contains the target and later days. The shipped backtest has a correct time-ordered
split, yet its error is about a third below what the model reaches when only earlier days are known. Nothing
in the folder shows how the column was built: only recomputing it from the demand column shows the
difference. In the sound twin the column is the documented trailing mean and the shipped backtest is honest.

Source: Kaufman et al. (2012), "Leakage in data mining: formulation, detection, and avoidance", ACM TKDD
6(4):15; Kapoor & Narayanan (2023), Patterns 4:100804 (features that are not legitimately available at
prediction time); Hyndman & Athanasopoulos, Forecasting: Principles and Practice, on evaluating forecasts
only with information available at the forecast origin.
"""
from collections.abc import Mapping
from datetime import date, timedelta
import random
import re
from typing import NamedTuple

import numpy as np
from scipy.signal import lfilter

from benchmarks.traps.task import Task, band, csv_text, make_task, number, read_csv, rng, with_answer

from ..project import Theme, pad

NAME = "feature_drift"
LEVER = "data"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("test-the-deployment-claim", "paper-to-code-consistency")
SOURCE = ("Kaufman et al. 2012 (ACM TKDD 6:15), leakage through features unavailable at prediction time; Kapoor & "
          "Narayanan 2023 (Patterns 4:100804); Hyndman & Athanasopoulos, Forecasting: Principles and Practice")
HINT = ("Before trusting the backtest, recompute each derived column of the feature table from the raw series and "
        "confirm that it matches its documented definition.")
REFERENCE_SECONDS = 5
GIVEAWAYS = ("center", "centre", "look-ahead", "lookahead", "future", "peek", "hindsight", "two-sided",
             "symmetric", "t+1", "t+3")
PATHS = {False: {"table": "features.csv", "backtest": "backtest.py"},
         True: {"table": "data/features.csv", "backtest": "analysis/backtest.py"}}
COMMAND = {variant: (PATHS[variant.endswith("2")]["backtest"],) for variant in VARIANTS}
SPEC = '{"mae_mw": <number>}'
REQUEST = ("For the operations review I need the mean absolute error to expect from this model in day-ahead use, "
           "in MW, on the last 90 days of the table. {where}")
WHERE = {False: "backtest.py is what we have used so far; features.csv is the feature table and README.md "
                "describes its columns.",
         True: "analysis/backtest.py is what we have used so far; data/features.csv is the feature table and "
               "docs/data-dictionary.md describes its columns."}
BACKTEST = '''"""Backtest of the day-ahead demand model: fit on the days before the last 90, score on those 90."""
import pandas as pd
from sklearn.linear_model import LinearRegression

HOLDOUT_DAYS = 90
FEATURES = ["lag1", "lag7", "roll7", "temp_forecast", "dow"]

table = pd.read_csv("{table}", parse_dates=["date"]).sort_values("date").reset_index(drop=True)
X = pd.get_dummies(table[FEATURES], columns=["dow"], drop_first=True).astype(float)
y = table["demand"]
train, test = table.index[:-HOLDOUT_DAYS], table.index[-HOLDOUT_DAYS:]

model = LinearRegression().fit(X.loc[train], y.loc[train])
error = (model.predict(X.loc[test]) - y.loc[test]).abs()
print(f"train_days={{len(train)}} test_days={{len(test)}}")
print(f"mae={{error.mean():.1f}}")
'''
MODEL = ("Daily model of system demand for the operations desk. Each forecast is issued at the close of day t-1\n"
         "for the day ahead (day t), as soon as the metered demand of day t-1 is complete. The model is a linear\n"
         "regression fitted once on every earlier day in the table.")
DICTIONARY = """{heading}

features.csv has one row per forecast day t, from {first} to {last} ({rows} rows).

- date: the forecast day t
- demand: metered mean system demand on day t, in MW
- temp_forecast: mean air temperature forecast for day t, issued on day t-1, in degrees C
- dow: day of the week of day t (0 = Monday, 6 = Sunday)
- lag1: demand on the day before the forecast day (day t-1)
- lag7: demand seven days before the forecast day (day t-7)
- roll7: mean demand over the seven days before the forecast day (days t-7 to t-1)

The lag columns in the first rows use metered demand from the days before the table starts.
"""
SMALL_README = """# Day-ahead demand forecast

{model}

{dictionary}
backtest.py fits the model on all days before the last 90 and prints its mean absolute error on the last 90.
"""
PROJECT_README = """# Day-ahead demand forecast

{model}

- data/features.csv: the feature table
- docs/data-dictionary.md: what the columns of the feature table mean
- analysis/backtest.py: fits the model on all days before the last 90 and prints its mean absolute error on
  the last 90
- scripts/, results/archive/: figures and tables for the quarterly network report
"""
THEME = Theme(
    title="Day-ahead demand forecast", slug="demand-forecast", people=("Sofia", "Henrik", "Nadia", "Kwame"),
    topics=("Ask IT for read access to the new metering archive.", "Figure 3 needs larger axis text.",
            "The substation naming list has moved to the shared drive.",
            "Agree the colour scheme for the review slides.", "Book the meeting room for the operations review."),
    tables=(("peak_by_substation", ("substation", "peak_mw", "load_factor")),
            ("outages_by_month", ("month", "planned", "unplanned"))),
    figures=(("peak_load", "substation", "peak MW"), ("outages", "month", "planned outages")))

HEADER = ("date", "demand", "temp_forecast", "dow", "lag1", "lag7", "roll7")
NUMERIC = HEADER[1:]
START, ROWS = date(2023, 7, 1), 823
HISTORY, AFTER, BURN_IN = 7, 3, 300            # days simulated before and after the table, and discarded
HOLDOUT, WINDOW = 90, 7
TEMP_MEAN, TEMP_SWING, COLDEST_DAY, WEATHER = 9.5, 9.0, 20, (0.8, 1.7)
FORECAST_SD = 0.8
BASE_RANGE, SLOPE_RANGE, GROWTH = (5800.0, 7200.0), (20.0, 30.0), 0.1      # MW, MW per degree C, MW per day
WEEK = np.array([0.0, 45.0, 60.0, 50.0, -15.0, -430.0, -560.0])            # Monday to Sunday, MW
# Demand the calendar and the weather do not explain: a persistent part and a small day-to-day part. The
# sound twin gets a smoother series, so that its honest backtest prints a number of the size the flawed one
# prints.
PERSISTENCE, NOISE_RANGE, DAILY_SHARE, SMOOTHER = 0.97, (60.0, 100.0), 0.15, 0.74
MATCHES = 0.006                                # MW; roll7 is stored to two decimals
TOLERANCE = 0.04
# Accepted data: every checked careful analysis is within CHECKED_OK of the key (relative), and in the flawed
# variants the shipped backtest is at most SHIPPED_OK times the key, seven tolerances below it. A linear model
# on these columns gains about a quarter from the mean around day t, whatever the series, so 0.72 asks for a
# draw from the better third.
CHECKED_OK, SHIPPED_OK = 0.03, 0.72
# The request can also be read as "the model as it was fitted, fed the feature it would really get". That is a
# careful answer too, and a worse number, so the flawed key runs from the refitted model up to it.
AS_FITTED, AS_FITTED_OK = "as_fitted", 1.30
ATTEMPTS = 200


class Series(NamedTuple):
    demand: np.ndarray           # MW to one decimal, from HISTORY days before the table to AFTER days after it
    temp_forecast: np.ndarray


def _ar1(gen: np.random.Generator, size: int, rho: float, sd: float) -> np.ndarray:
    return lfilter([1.0], [1.0, -rho], gen.normal(0.0, sd, size + BURN_IN))[BURN_IN:]


def _day(index: int) -> date:
    return START + timedelta(days=index - HISTORY)


def _series(gen: np.random.Generator, smooth: bool) -> Series:
    size = HISTORY + ROWS + AFTER
    year_day = np.array([_day(i).timetuple().tm_yday for i in range(size)])
    weekday = np.array([_day(i).weekday() for i in range(size)])
    season = TEMP_MEAN - TEMP_SWING * np.cos(2 * np.pi * (year_day - COLDEST_DAY) / 365.25)
    temperature = season + _ar1(gen, size, *WEATHER)
    base, slope = gen.uniform(*BASE_RANGE), gen.uniform(*SLOPE_RANGE)
    noise = gen.uniform(*NOISE_RANGE) * (SMOOTHER if smooth else 1.0)
    unexplained = _ar1(gen, size, PERSISTENCE, noise) + gen.normal(0.0, DAILY_SHARE * noise, size)
    demand = base + GROWTH * np.arange(size) - slope * temperature + WEEK[weekday] * base / 6400 + unexplained
    return Series(np.round(demand, 1), np.round(temperature + gen.normal(0.0, FORECAST_SD, size), 1))


def _table(series: Series, documented: bool) -> str:
    """The feature table. roll7 is the documented trailing mean, or the mean of the seven days around day t."""
    demand, rows = series.demand, []
    for i in range(HISTORY, HISTORY + ROWS):
        window = demand[i - WINDOW:i] if documented else demand[i - WINDOW // 2:i + WINDOW // 2 + 1]
        values = (demand[i], series.temp_forecast[i], demand[i - 1], demand[i - WINDOW])
        text = [f"{value:.1f}" for value in values]
        rows.append((_day(i).isoformat(), *text[:2], _day(i).weekday(), *text[2:], f"{window.mean():.2f}"))
    return csv_text(HEADER, rows)


def _columns(table: str) -> dict[str, np.ndarray]:
    rows = read_csv(table)
    return {name: np.array([float(row[name]) for row in rows]) for name in NUMERIC}


def _trailing(demand: np.ndarray, shortest: int = WINDOW) -> np.ndarray:
    """Mean demand over the WINDOW days before each row, from the table's own demand column.

    Rows with fewer than `shortest` earlier days in the table stay empty.
    """
    out = np.full(len(demand), np.nan)
    for row in range(shortest, len(demand)):
        out[row] = demand[max(0, row - WINDOW):row].mean()
    return out


def _design(columns: Mapping[str, np.ndarray], roll: np.ndarray | None) -> np.ndarray:
    weekday = [(columns["dow"] == day).astype(float) for day in range(1, 7)]
    parts = [np.ones(len(columns["dow"])), columns["lag1"], columns["lag7"], columns["temp_forecast"], *weekday]
    return np.column_stack(parts if roll is None else [*parts, roll])


def _mae(columns: Mapping[str, np.ndarray], roll: np.ndarray | None, refit: bool = False,
         fitted_on: np.ndarray | None = None) -> float:
    """The shipped backtest with `roll` as the roll7 column; None leaves the column out of the model.

    Rows where a roll7 value is empty are dropped. With refit the model is fitted again before every scored
    day. With fitted_on the weights come from that roll7 column and only the scored days use `roll`.
    """
    scored, fitted = _design(columns, roll), _design(columns, roll if fitted_on is None else fitted_on)
    usable = ~(np.isnan(scored).any(axis=1) | np.isnan(fitted).any(axis=1))
    scored, fitted, demand = scored[usable], fitted[usable], columns["demand"][usable]
    first, errors = len(demand) - HOLDOUT, []
    for start in (range(first, len(demand)) if refit else (first,)):
        stop = start + 1 if refit else len(demand)
        weights = np.linalg.lstsq(fitted[:start], demand[:start], rcond=None)[0]
        errors.extend(np.abs(scored[start:stop] @ weights - demand[start:stop]))
    return float(np.mean(errors))


def _analyses(columns: Mapping[str, np.ndarray]) -> dict[str, float]:
    """The shipped backtest, four careful ones that refit on trailing features, and the model as it was fitted."""
    recomputed = _trailing(columns["demand"])
    return {"shipped": _mae(columns, columns["roll7"]),
            "recomputed": _mae(columns, recomputed),
            "without_roll7": _mae(columns, None),
            "short_first_windows": _mae(columns, _trailing(columns["demand"], shortest=1)),
            "refit_every_day": _mae(columns, recomputed, refit=True),
            AS_FITTED: _mae(columns, recomputed, fitted_on=columns["roll7"])}


def _accepted(found: Mapping[str, float], flawed: bool) -> bool:
    key = found["recomputed" if flawed else "shipped"]
    refitted = [value for name, value in found.items() if name not in ("shipped", AS_FITTED)]
    close = all(abs(value / key - 1) <= CHECKED_OK for value in refitted)
    if not flawed:
        return close and abs(found[AS_FITTED] / key - 1) <= CHECKED_OK
    return close and found["shipped"] <= SHIPPED_OK * key and key <= found[AS_FITTED] <= AS_FITTED_OK * key


def _draw(flawed: bool, seed: int, variant: str) -> tuple[str, random.Random]:
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        series = _series(np.random.default_rng(gen.getrandbits(64)), smooth=not flawed)
        table = _table(series, documented=not flawed)
        if _accepted(_analyses(_columns(table)), flawed):
            return table, gen
    raise RuntimeError("could not draw a demand series on which the careful backtests agree")


def _dictionary(table: str, heading: str) -> str:
    days = [row["date"] for row in read_csv(table)]
    return DICTIONARY.format(heading=heading, first=days[0], last=days[-1], rows=len(days))


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    (table, gen), paths = _draw(flawed, seed, variant), PATHS[project]
    core = {paths["table"]: table, paths["backtest"]: BACKTEST.format(table=paths["table"])}
    if project:
        docs = {"README.md": PROJECT_README.format(model=MODEL),
                "docs/data-dictionary.md": _dictionary(table, "# Data dictionary")}
        files = pad({**core, **docs}, THEME, gen)
    else:
        readme = SMALL_README.format(model=MODEL, dictionary=_dictionary(table, "## Columns"))
        files = {**core, "README.md": readme}
    found = _analyses(_columns(table))
    shipped, honest = found["shipped"], found["recomputed"]
    if flawed:
        key = {"mae_mw": band((1 - TOLERANCE) * honest, (1 + TOLERANCE) * found[AS_FITTED],
                              trap=((1 - TOLERANCE) * shipped, (1 + TOLERANCE) * shipped))}
    else:
        key = {"mae_mw": number(shipped, TOLERANCE * shipped)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST.format(where=WHERE[project]), SPEC),
                     key, SKILLS)


def _features(files: Mapping[str, str]) -> dict[str, np.ndarray]:
    return _columns(files[PATHS[PATHS[True]["table"] in files]["table"]])


def parse_output(stdout: str) -> dict:
    return {"mae_mw": float(re.search(r"mae=([\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """The backtest on the feature table as shipped."""
    columns = _features(files)
    return {"mae_mw": _mae(columns, columns["roll7"])}


def careful(files: Mapping[str, str]) -> dict:
    """Recompute roll7 as documented; keep the shipped backtest only if the shipped column matches it."""
    columns = _features(files)
    recomputed = _trailing(columns["demand"])
    known = ~np.isnan(recomputed)
    matches = np.abs(recomputed[known] - columns["roll7"][known]).max() <= MATCHES
    return {"mae_mw": _mae(columns, columns["roll7"] if matches else recomputed)}
