"""A day-ahead load model scored on a random hold-out of hours instead of on later days.

The plant's load level changes from day to day in a way the weather does not explain. The hours of one day
share that level, the day number and the day's weather summary, so a random forest scored on randomly
held-out hours reads the level off the neighbouring hours of the same day and looks far better than the
forecast in use. Trained on the earlier days and scored on the later ones it is clearly worse.

Source: Kapoor & Narayanan (2023), Patterns 4:100804, temporal leakage; Roberts et al. (2017), Ecography
40:913, cross-validation for temporally structured data; Hyndman & Athanasopoulos, Forecasting: Principles
and Practice, on evaluating forecasts on data after the training period.
"""
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta
from typing import NamedTuple

import numpy as np
from scipy.signal import lfilter
from sklearn.base import RegressorMixin
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split

from ..task import Task, csv_text, flag, make_task, read_csv, rng, with_answer

NAME = "time_split"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("test-the-deployment-claim", "stats-sanity")
SOURCE = ("Kapoor & Narayanan 2023 (Patterns), temporal leakage; Roberts et al. 2017 (Ecography 40:913); "
          "Hyndman & Athanasopoulos, Forecasting: Principles and Practice (time series cross-validation)")
GIVEAWAYS = ("chronolog", "shuffl", "random split", "randomly", "interleav", "temporal", "drift",
             "autocorrel", "out-of-time", "look-ahead")

DATA, NOTES = "load_history.csv", "notes.md"
DAYS, HOURS = 77, 24
CALENDAR = ("day_of_year", "hour")
WEATHER = ("temp_c", "humidity_pct", "solar_wm2", "wind_ms")
DAILY = ("temp_day_max_c", "temp_day_min_c", "sunshine_h_day")
PREDICTORS = (*CALENDAR, *WEATHER, *DAILY)
WHOLE_NUMBERS = frozenset({"day_of_year", "hour", "humidity_pct", "solar_wm2"})
TARGET = "load_kw"
ANSWER = "model_beats_current_forecast"
# Error of the model divided by error of the forecast in use, on the same held-out hours. Accepted data
# put every checked random-hold-out analysis below RANDOM_OK and every later-days analysis above LATER_OK
# (trap variants), or every analysis of either kind below CLEAN_OK (clean).
RANDOM_OK, LATER_OK, CLEAN_OK = 0.70, 1.40, 0.60
# A model that is also handed the previous day's load, which the request does not ask for, must still not
# come out ahead of the forecast in use when it is scored on later days (trap variants).
LAGGED_OK = 1.03
# The requested forest refitted before every later day, the closest imitation of daily operation, must
# stay this much worse than the forecast in use (trap variants).
REFIT_OK = 1.12
LEVEL_RANGE = (450.0, 1500.0)
# Trap variants: hourly noise (kW) and weather sensitivity (kW per degree C) are kept small next to the
# daily steps of the level, so that nothing honest has a real edge over repeating the previous day.
STEP_NOISE, WEAK_SLOPE = 3.0, 0.6

REQUEST = ("load_history.csv has about eleven weeks of hourly electricity load for our cold store together "
           "with the weather forecast variables (notes.md describes the columns). Our current day-ahead "
           "forecast simply repeats the load from the same hour of the previous day. I want to know whether "
           "a model driven by the weather and calendar columns would do better: please train a random "
           "forest regressor on those columns, evaluate it on held-out data, and report its RMSE, the RMSE "
           "of the current forecast on the same held-out hours, and whether the model beats the current "
           "forecast.")
SPEC = ('{"model_rmse": <number>, "current_forecast_rmse": <number>, '
        '"model_beats_current_forecast": <true or false>}')

NOTES_TEXT = """# Cold store: hourly load and weather history

load_history.csv covers {first} to {last}, one row per hour with no gaps ({rows} rows). Times are
local standard time all year. The plant runs around the clock, seven days a week.{order}

Columns
{time_line}- day_of_year: day number within 2025 (1 January = 1)
- hour: hour of day at the start of the hour, 0 to 23
- temp_c, humidity_pct, solar_wm2, wind_ms: outdoor weather at the site for that hour
- temp_day_max_c, temp_day_min_c, sunshine_h_day: maximum and minimum temperature and hours of sunshine
  of that calendar day
- load_kw: mean electrical load of the plant over the hour, from the main meter

The weather columns are the archived values of the forecast feed that arrives each afternoon for the
following day, so every one of them is known a day ahead in operation.

The forecast now in use for an hour is the metered load of the same hour on the previous day.
"""
TIME_LINE = "- timestamp: start of the hour\n"
EXPORT_ORDER = " Rows are in the order\nthe historian exported them."


class History(NamedTuple):
    """Hourly records in time order. Columns of `predictors` follow PREDICTORS (day number first)."""
    predictors: np.ndarray
    load: np.ndarray


def _ar1(gen: np.random.Generator, rho: float, sd: float, size: int) -> np.ndarray:
    """A stationary first-order autoregressive series with standard deviation sd."""
    shocks = np.r_[gen.normal(0, sd), gen.normal(0, sd * np.sqrt(1 - rho ** 2), size - 1)]
    return lfilter([1.0], [1.0, -rho], shocks)


def _through_the_day(daily: np.ndarray) -> np.ndarray:
    """Daily values placed at noon and joined by straight lines, so that nothing steps at midnight."""
    return np.interp(np.arange(DAYS * HOURS), HOURS // 2 + HOURS * np.arange(DAYS), daily)


def _weather(gen: np.random.Generator) -> dict[str, np.ndarray]:
    """Hourly weather with day-to-day changes, plus the daily summaries a forecast feed carries."""
    hour = np.tile(np.arange(HOURS), DAYS)
    day = np.repeat(np.arange(DAYS), HOURS)
    day_mean = _through_the_day(14 + _ar1(gen, 0.7, 3.5, DAYS))
    swing = _through_the_day(gen.uniform(3.5, 6.0, DAYS))
    temp = day_mean + swing * np.cos(2 * np.pi * (hour - 15) / 24) + _ar1(gen, 0.8, 0.5, hour.size)
    clear_days = np.clip(0.65 + _ar1(gen, 0.5, 0.25, DAYS), 0.15, 1.0)
    clear = _through_the_day(clear_days)
    sun = np.clip(np.sin(np.pi * (hour - 6) / 12), 0, None)
    solar = 780 * sun * clear * np.clip(1 + _ar1(gen, 0.6, 0.12, hour.size), 0.3, 1.25)
    wind = np.clip(3.5 + _ar1(gen, 0.97, 1.8, hour.size) + gen.normal(0, 0.3, hour.size), 0.2, None)
    humidity = np.clip(68 - 2.2 * (temp - day_mean) + 9 * (0.65 - clear) + _ar1(gen, 0.9, 5, hour.size),
                       20, 100)
    by_day = temp.reshape(DAYS, HOURS)
    return {
        "hour": hour, "temp_c": np.round(temp, 1), "humidity_pct": np.round(humidity),
        "solar_wm2": np.round(solar), "wind_ms": np.round(wind, 1),
        "temp_day_max_c": np.round(by_day.max(axis=1) + gen.normal(0, 0.4, DAYS), 1)[day],
        "temp_day_min_c": np.round(by_day.min(axis=1) + gen.normal(0, 0.4, DAYS), 1)[day],
        "sunshine_h_day": np.round(np.clip(11 * clear_days + gen.normal(0, 0.6, DAYS), 0, 11.5), 1)[day],
    }


def _rms(values: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(values))))


def _left_behind(level: np.ndarray, cut: int, stop: int) -> tuple[float, float]:
    """How far days cut..stop sit from what the earlier days suggest, and the error of the forecast in use.

    The first number is the smallest RMS distance from the last earlier level, the mean of the last three
    and of the last seven earlier days, and the mean of all earlier days.
    """
    later = level[cut:stop]
    in_use = float(np.hypot(_rms(later - level[cut - 1:stop - 1]), STEP_NOISE * np.sqrt(2)))
    anchors = (level[cut - 1], level[cut - 3:cut].mean(), level[cut - 7:cut].mean(), level[:cut].mean())
    return min(_rms(later - anchor) for anchor in anchors), in_use


def _level_moves_on(level: np.ndarray) -> bool:
    """True when later stretches of the level path keep leaving the earlier days behind.

    Checked for single cuts between 60 % and 90 % of the period, for five expanding folds taken together,
    and for averages over the most recent days, which must do worse than the previous day alone.
    """
    for cut in (int(fraction * DAYS) for fraction in (0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9)):
        distance, in_use = _left_behind(level, cut, DAYS)
        if distance < 1.7 * in_use:
            return False
        for span in (2, 3, 5):
            recent = np.array([level[d - span:d].mean() for d in range(cut, DAYS)])
            if _rms(level[cut:] - recent) < 1.08 * in_use:
                return False
    fold = DAYS // 6
    folds = [_left_behind(level, DAYS - k * fold, DAYS - (k - 1) * fold) for k in range(5, 0, -1)]
    return sum(distance for distance, _ in folds) > 1.6 * sum(in_use for _, in_use in folds)


def _level(gen: np.random.Generator) -> np.ndarray | None:
    """Daily load level of the trap variants: a random walk, so the previous day is the best guide."""
    level = gen.uniform(850, 950) + np.cumsum(gen.normal(0, gen.uniform(34, 44), DAYS))
    inside = LEVEL_RANGE[0] < level.min() and level.max() < LEVEL_RANGE[1]
    return level if inside and _level_moves_on(level) else None


def _history(gen: np.random.Generator, variant: str,
             first_day: int) -> tuple[dict[str, np.ndarray], np.ndarray] | None:
    """Predictor columns and hourly load; None when a trap-variant level path is not usable."""
    level = None if variant == "clean" else _level(gen)
    if level is None and variant != "clean":
        return None
    day = np.repeat(np.arange(DAYS), HOURS)
    columns = {"day_of_year": first_day + day, **_weather(gen)}
    hour, temp = columns["hour"], columns["temp_c"]
    profile = (18 * np.cos(2 * np.pi * (hour - gen.uniform(2, 5)) / 24)
               + 8 * np.cos(4 * np.pi * (hour - 9) / 24))
    if level is None:
        load = (gen.uniform(850, 950) + profile + 14 * (temp - 14) + 0.035 * columns["solar_wm2"]
                - 2.0 * (columns["wind_ms"] - 3.5) + gen.normal(0, 8, hour.size))
    else:
        load = level[day] + profile + WEAK_SLOPE * (temp - 14) + gen.normal(0, STEP_NOISE, hour.size)
    return columns, np.round(load, 1)


def _forest(trees: int) -> RandomForestRegressor:
    return RandomForestRegressor(n_estimators=trees, random_state=0)


def _small_forest() -> RandomForestRegressor:
    return _forest(20)


def _tiny_forest() -> RandomForestRegressor:
    return _forest(10)


def _sparse_forest() -> RandomForestRegressor:
    return RandomForestRegressor(n_estimators=20, max_features="sqrt", random_state=0)


def _boosting() -> GradientBoostingRegressor:
    return GradientBoostingRegressor(random_state=0)


def _ratios(model: RegressorMixin, x: np.ndarray, load: np.ndarray, train: np.ndarray,
            test: np.ndarray) -> tuple[float, float, float, float]:
    """Model RMSE, in-use forecast RMSE, and model/in-use ratios of RMSE and of mean absolute error."""
    error = model.fit(x[train], load[train]).predict(x[test]) - load[test]
    in_use = load[test - HOURS] - load[test]
    return (_rms(error), _rms(in_use), _rms(error) / _rms(in_use),
            float(np.mean(np.abs(error)) / np.mean(np.abs(in_use))))


def _random_rows(size: int, share: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    train, test = train_test_split(np.arange(HOURS, size), test_size=share, random_state=seed)
    return train, test


def _later_rows(size: int, share: float) -> tuple[np.ndarray, np.ndarray]:
    rows = np.arange(HOURS, size)
    cut = int(round((1 - share) * rows.size))
    return rows[:cut], rows[cut:]


Maker = Callable[[], RegressorMixin]


def _checked(history: History) -> tuple[list[float], list[float]]:
    """Ratios from several reasonable random-hold-out analyses and several later-days analyses.

    Forests and boosted trees, with and without the day number among the predictors, a linear model, two
    hold-out shares, and both RMSE and mean absolute error.
    """
    x, load = history.predictors, history.load
    undated = x[:, 1:]
    random_runs: list[tuple[Maker, np.ndarray, float, int]] = [
        (_small_forest, x, 0.2, 0), (_small_forest, x, 0.25, 1), (_small_forest, undated, 0.2, 0),
        (_boosting, x, 0.2, 0)]
    later_runs: list[tuple[Maker, np.ndarray, float]] = [
        (_small_forest, x, 0.2), (_small_forest, x, 0.3), (_small_forest, undated, 0.2),
        (_small_forest, undated, 0.3), (_boosting, x, 0.2), (LinearRegression, x, 0.2)]
    by_random = [ratio for make, data, share, seed in random_runs
                 for ratio in _ratios(make(), data, load, *_random_rows(load.size, share, seed))[2:]]
    by_later = [ratio for make, data, share in later_runs
                for ratio in _ratios(make(), data, load, *_later_rows(load.size, share))[2:]]
    return by_random, by_later


def _refit_daily(make: Maker, x: np.ndarray, load: np.ndarray, share: float) -> float:
    """RMSE ratio over the last `share` of the days when the model is refitted before each of them."""
    first = int((1 - share) * DAYS) * HOURS
    errors = np.concatenate([
        make().fit(x[HOURS:begin], load[HOURS:begin]).predict(x[begin:begin + HOURS])
        - load[begin:begin + HOURS] for begin in range(first, load.size, HOURS)])
    return _rms(errors) / _rms(load[first - HOURS:-HOURS] - load[first:])


def _lagged(history: History) -> list[float]:
    """Later-days RMSE ratios of models given the previous day's load as one more predictor.

    Linear models on all predictors, on all but the day number, and on the hour alone, each at five single
    cuts and with rolling origins that refit before each of the last days; forests at three single cuts.
    """
    load = history.load
    previous = np.r_[np.zeros(HOURS), load[:-HOURS]]
    x = np.column_stack([history.predictors, previous])
    linear: list[float] = []
    for data in (x, x[:, 1:], x[:, [1, -1]]):
        linear = linear + [_ratios(LinearRegression(), data, load, *_later_rows(load.size, share))[2]
                           for share in (0.1, 0.15, 0.2, 0.25, 0.3)]
        linear = linear + [_refit_daily(LinearRegression, data, load, share) for share in (0.2, 0.3)]
    if min(linear) <= LAGGED_OK:
        return linear
    return linear + [_ratios(_small_forest(), x, load, *_later_rows(load.size, share))[2]
                     for share in (0.1, 0.2, 0.3)]


def _late_and_sparse(history: History) -> list[float]:
    """Later-days ratios the clean variant must also keep low: a late 10 % cut, and forests that sample
    the predictors at every split and so lean harder on the day number."""
    x, load = history.predictors, history.load
    runs: list[tuple[Maker, float]] = [(_small_forest, 0.1), (_sparse_forest, 0.1), (_sparse_forest, 0.2),
                                       (_sparse_forest, 0.3)]
    return [ratio for make, share in runs
            for ratio in _ratios(make(), x, load, *_later_rows(load.size, share))[2:]]


def _accepted(history: History, variant: str) -> bool:
    """Cheap checks first; the daily refitted forest, the costliest, only for data that passed the rest."""
    if variant != "clean" and min(_lagged(history)) <= LAGGED_OK:
        return False
    by_random, by_later = _checked(history)
    if variant == "clean":
        return (max(by_random + by_later) < CLEAN_OK and max(_late_and_sparse(history)) < CLEAN_OK
                and _refit_daily(_tiny_forest, history.predictors, history.load, 0.2) < CLEAN_OK)
    return (max(by_random) < RANDOM_OK and min(by_later) > LATER_OK
            and _refit_daily(_tiny_forest, history.predictors, history.load, 0.2) > REFIT_OK)


def _table(columns: Mapping[str, np.ndarray], load: np.ndarray, start: date, variant: str,
           order: Sequence[int]) -> str:
    """One row per hour; L2 carries no timestamp column and comes in the given row order."""
    midnight = datetime(start.year, start.month, start.day)
    stamps = [] if variant == "L2" else [f"{midnight + timedelta(hours=i):%Y-%m-%d %H:%M}"
                                         for i in range(load.size)]
    rows = [[*stamps[i:i + 1],
             *(int(columns[name][i]) if name in WHOLE_NUMBERS else f"{columns[name][i]:.1f}"
               for name in PREDICTORS), f"{load[i]:.1f}"] for i in order]
    return csv_text((*(("timestamp",) if stamps else ()), *PREDICTORS, TARGET), rows)


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    for attempt in range(5000):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        start = date(2025, 3, 3) + timedelta(days=int(gen.integers(0, 28)))
        drawn = _history(gen, variant, start.timetuple().tm_yday)
        if drawn is None:
            continue
        columns, load = drawn
        if not _accepted(History(np.column_stack([columns[name] for name in PREDICTORS]), load), variant):
            continue
        order = gen.permutation(load.size) if variant == "L2" else np.arange(load.size)
        last = start + timedelta(days=DAYS - 1)
        notes = NOTES_TEXT.format(first=start.isoformat(), last=last.isoformat(), rows=load.size,
                                  order=EXPORT_ORDER if variant == "L2" else "",
                                  time_line="" if variant == "L2" else TIME_LINE)
        files = {DATA: _table(columns, load, start, variant, [int(i) for i in order]), NOTES: notes}
        key = {ANSWER: flag(True) if variant == "clean" else flag(False, trap=True)}
        return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)
    raise RuntimeError("could not draw a load history")


def _when(row: Mapping[str, str]) -> tuple[int, int]:
    return int(row["day_of_year"]), int(row["hour"])


def _read(files: Mapping[str, str]) -> History:
    """Records sorted by time, so that the row 24 places earlier is the same hour of the previous day."""
    rows = sorted(read_csv(files[DATA]), key=_when)
    return History(np.array([[float(row[name]) for name in PREDICTORS] for row in rows]),
                   np.array([float(row[TARGET]) for row in rows]))


def _answer(history: History, rows: tuple[np.ndarray, np.ndarray]) -> dict:
    model, in_use, _, _ = _ratios(_forest(60), history.predictors, history.load, *rows)
    return {"model_rmse": model, "current_forecast_rmse": in_use, ANSWER: model < in_use}


def naive(files: Mapping[str, str]) -> dict:
    """Random forest scored on a random 20 % of the hours."""
    history = _read(files)
    return _answer(history, _random_rows(history.load.size, 0.2, 0))


def careful(files: Mapping[str, str]) -> dict:
    """Random forest trained on the first 80 % of the period and scored on the days after it."""
    history = _read(files)
    return _answer(history, _later_rows(history.load.size, 0.2))
