"""A trend interval computed as if weekly residuals were independent when each week resembles the last.

With AR(1) residuals of coefficient 0.85 the least-squares trend is still unbiased, but its variance is about
(1 + 0.85) / (1 - 0.85) = 12 times what the textbook formula reports, so the shipped 95% interval is about 3.5
times too narrow. A second least-squares routine or an ordinary residual resampling makes the same assumption
and agrees with it. Corrections that respect the dependence (effective sample size from the lag-1
autocorrelation, feasible GLS with AR(1) errors, Newey-West with a bandwidth suited to the persistence, a
moving-block bootstrap with blocks of half a year or more) give an interval about three times wider. In the
sound twin the residuals are independent and the shipped interval is right.

Source: Bence 1995, "Analysis of short time series: correcting for autocorrelation", Ecology 76:628; Hirsch &
Slack 1984, Water Resour Res 20:727; Santer et al. 2000, J Geophys Res 105:7337; Andrews 1991, Econometrica 59:817.
"""
from collections.abc import Mapping
from datetime import date, timedelta
import random
import re
from typing import NamedTuple

import numpy as np
from scipy import signal, stats

from benchmarks.traps.task import Task, band, csv_text, make_task, number, read_csv, rng, with_answer

from ..project import Theme, pad

NAME = "autocorr_trend"
LEVER = "estimand"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("stats-sanity", "identify-the-independent-unit", "climate-pitfalls")
SOURCE = "Trend intervals under serially correlated residuals (Bence 1995; Hirsch & Slack 1984; Santer et al. 2000)"
HINT = ("Check whether the residuals around the fitted line are independent from one week to the next before "
        "you compute the interval.")
REFERENCE_SECONDS = 10
GIVEAWAYS = ("autocorrel", "autoregress", "serial", "ar(1)", "effective sample", "newey", "durbin", "persisten",
             "independen", "correlated", "prewhiten", "red noise", "cochrane", "prais")
COMMAND = {"L1": ("trend.py",), "C1": ("trend.py",), "L2": ("analysis/trend.py",), "C2": ("analysis/trend.py",)}
SPEC = '{"trend_per_decade": <number>, "ci_half_width": <number>}'
REQUEST = ("For the monitoring report I need the linear trend in nitrate, in mg/L per decade, and the half-width "
           "of its 95% confidence interval. {script} is what we have used so far.")
STATION = """{heading}

Weekly nitrate at the Aldersford gauging station on the River Wend, {first} to {last}.

Columns of series.csv ({rows} rows, one per week, none missing)
- date: Monday of the sampling week
- value: nitrate in mg/L (as N) in that week's flow-proportional composite sample, with the station's mean
  seasonal cycle already removed
"""
SMALL_TITLE = "# River nitrate monitoring\n\n"
SMALL_TAIL = ("\ntrend.py fits a straight line to the series and prints the trend per decade and the half-width "
              "of its 95% confidence interval.\n")
PROJECT_README = ("# River nitrate monitoring\n\nNitrate trend reporting for the Aldersford gauging station.\n\n"
                  "- data/: the weekly series\n- docs/station.md: the station and what the columns mean\n"
                  "- analysis/trend.py: straight-line trend per decade and the half-width of its 95% confidence "
                  "interval\n- scripts/, results/archive/: figures and tables from earlier reporting rounds\n")
TREND_SCRIPT = '''"""Linear trend in weekly nitrate, per decade, with the half-width of its 95% confidence interval."""
import pandas as pd
from scipy import stats

series = pd.read_csv("{path}", parse_dates=["date"])
decades = (series["date"] - series["date"].iloc[0]).dt.days / 3652.5
fit = stats.linregress(decades, series["value"])
half_width = stats.t.ppf(0.975, len(series) - 2) * fit.stderr
print(f"weeks={{len(series)}}")
print(f"trend_per_decade={{fit.slope:.4f}}")
print(f"ci_half_width={{half_width:.4f}}")
'''
THEME = Theme(
    title="River nitrate monitoring", slug="river-nitrate", people=("Elif", "Marek", "Noor", "Tobias"),
    topics=("Replace the sampler tubing at the gauging station.",
            "The lab moves to the new ion chromatograph in March.",
            "Figure 1 needs the catchment boundary redrawn.", "Send the annual summary to the water authority.",
            "Check the cold-chain log for the December samples."),
    tables=(("land_use_by_subcatchment", ("subcatchment", "arable_percent", "pasture_percent")),
            ("fertiliser_sales_by_year", ("year", "nitrogen_tonnes", "phosphate_tonnes"))),
    figures=(("land_use", "subcatchment", "arable land (%)"), ("fertiliser", "year", "nitrogen sold (t)")))

WEEKS, FIRST_WEEK, DECADE_DAYS = 522, date(2015, 1, 5), 3652.5
BASELINE, TREND, PHI = 4.2, 1.5, 0.85
SPREAD = {True: 0.90, False: 0.88}          # marginal sd of the residuals, keyed by whether the variant is flawed
NORMAL_Q, LAG_ONE_RANGE = 1.959964, (0.82, 0.88)
TREND_OK, TREND_TOLERANCE, TREND_AGREE = 0.15, 0.08, 0.07
MARGIN_BELOW, MARGIN_ABOVE, WIDEST, PLAIN_TOLERANCE = 0.04, 0.06, 1.60, 0.06
SOUND_TOLERANCE, SOUND_AGREE = 0.10, 0.09
# Bartlett lags and block lengths in weeks, keyed by whether the variant is flawed. At a lag-1 correlation of 0.85
# only windows that outlast its decay (about 20 weeks) are defensible; on independent residuals every window is.
FIXED_LAGS = {True: (20, 26, 52), False: (5, 10, 20, 26, 52)}
BLOCKS = {True: (26, 52), False: (8, 13, 26, 52)}
RESAMPLES, GLS_ROUNDS, ATTEMPTS = 2000, 40, 4000


class Fit(NamedTuple):
    slope: float                # mg/L per decade
    stderr: float               # textbook standard error of the slope
    residuals: np.ndarray
    design: np.ndarray


def _simulate(draws: np.random.Generator, flawed: bool) -> np.ndarray:
    shocks = draws.normal(0, SPREAD[flawed], WEEKS)
    if flawed:
        innovations = np.concatenate([shocks[:1], np.sqrt(1 - PHI ** 2) * shocks[1:]])
        shocks = signal.lfilter([1.0], [1.0, -PHI], innovations)
    return np.round(BASELINE + TREND * np.arange(WEEKS) * 7 / DECADE_DAYS + shocks, 3)


def _table(values: np.ndarray) -> str:
    return csv_text(("date", "value"), [((FIRST_WEEK + timedelta(weeks=week)).isoformat(), f"{value:.3f}")
                                        for week, value in enumerate(values)])


def _series(table: str) -> tuple[np.ndarray, np.ndarray]:
    """Time in decades since the first sample, and the values."""
    rows = read_csv(table)
    first = date.fromisoformat(rows[0]["date"])
    days = np.array([(date.fromisoformat(r["date"]) - first).days for r in rows])
    return days / DECADE_DAYS, np.array([float(r["value"]) for r in rows])


def _ols(decades: np.ndarray, values: np.ndarray) -> Fit:
    design = np.column_stack([np.ones(len(decades)), decades])
    beta = np.linalg.lstsq(design, values, rcond=None)[0]
    residuals = values - design @ beta
    spread = ((decades - decades.mean()) ** 2).sum()
    return Fit(float(beta[1]), float(np.sqrt(residuals @ residuals / (len(values) - 2) / spread)), residuals, design)


def _plain_half_width(fit: Fit) -> float:
    return float(stats.t.ppf(0.975, len(fit.residuals) - 2) * fit.stderr)


def _lag_one(residuals: np.ndarray) -> float:
    return float(residuals[1:] @ residuals[:-1] / (residuals @ residuals))


def _effective_size(fit: Fit) -> tuple[float, float]:
    """Half-widths with n(1 - r) / (1 + r) effective weeks: inflated standard error, then Santer's version."""
    n, r = len(fit.residuals), _lag_one(fit.residuals)
    size = n * (1 - r) / (1 + r)
    rescaled = stats.t.ppf(0.975, size - 2) * fit.stderr * np.sqrt((n - 2) / (size - 2))
    return _plain_half_width(fit) * float(np.sqrt((1 + r) / (1 - r))), float(rescaled)


def _gls(decades: np.ndarray, values: np.ndarray, keep_first: bool) -> tuple[float, float]:
    """Slope and half-width from iterated feasible GLS: Prais-Winsten keeps the first week, Cochrane-Orcutt not."""
    fit = _ols(decades, values)
    rho, slope, half = _lag_one(fit.residuals), fit.slope, 0.0
    for _ in range(GLS_ROUNDS):
        x, y = fit.design[1:] - rho * fit.design[:-1], values[1:] - rho * values[:-1]
        if keep_first:
            scale = np.sqrt(1 - rho ** 2)
            x, y = np.vstack([scale * fit.design[:1], x]), np.concatenate([scale * values[:1], y])
        beta = np.linalg.lstsq(x, y, rcond=None)[0]
        left = y - x @ beta
        variance = left @ left / (len(y) - 2) * np.linalg.inv(x.T @ x)[1, 1]
        slope, half = float(beta[1]), float(stats.t.ppf(0.975, len(y) - 2) * np.sqrt(variance))
        errors = values - fit.design @ beta
        rho = float(errors[1:] @ errors[:-1] / (errors[:-1] @ errors[:-1]))
    return slope, half


def _newey_west(fit: Fit, lags: int) -> float:
    """Half-width from the Bartlett-kernel sandwich with the given number of lags."""
    scores = fit.design * fit.residuals[:, None]
    meat = scores.T @ scores
    for lag in range(1, lags + 1):
        cross = scores[lag:].T @ scores[:-lag]
        meat = meat + (1 - lag / (lags + 1)) * (cross + cross.T)
    bread, n = np.linalg.inv(fit.design.T @ fit.design), len(fit.residuals)
    return float(NORMAL_Q * np.sqrt((bread @ meat @ bread)[1, 1] * n / (n - 2)))


def _andrews_lags(fit: Fit) -> int:
    """Andrews' (1991) AR(1) plug-in bandwidth for the Bartlett kernel, rounded down and used as the lag count."""
    r = _lag_one(fit.residuals)
    return int(1.1447 * (4 * r ** 2 / ((1 - r) ** 2 * (1 + r) ** 2) * len(fit.residuals)) ** (1 / 3))


def _moving_blocks(fit: Fit, block: int) -> float:
    """Half-width from refitting the line to residuals resampled in overlapping blocks of whole weeks."""
    n = len(fit.residuals)
    draws = np.random.default_rng(rng(block, f"{NAME}/moving-blocks").getrandbits(64))
    starts = draws.integers(0, n - block + 1, (RESAMPLES, -(-n // block)))
    index = (starts[:, :, None] + np.arange(block)).reshape(RESAMPLES, -1)[:, :n]
    centred = fit.design[:, 1] - fit.design[:, 1].mean()
    return float(NORMAL_Q * (fit.residuals[index] @ centred / (centred @ centred)).std(ddof=1))


def _annual_means(decades: np.ndarray, values: np.ndarray) -> float:
    """Half-width of the trend through yearly means, with a t interval on the number of years."""
    year = np.floor(decades * 10).astype(int)
    labels = np.unique(year)
    when = np.array([decades[year == label].mean() for label in labels])
    level = np.array([values[year == label].mean() for label in labels])
    fit = stats.linregress(when, level)
    return float(stats.t.ppf(0.975, len(labels) - 2) * fit.stderr)


def corrections(decades: np.ndarray, values: np.ndarray, flawed: bool) -> dict[str, float]:
    """Half-widths from the defensible analyses that allow week-to-week dependence."""
    fit = _ols(decades, values)
    inflated, rescaled = _effective_size(fit)
    lags = _andrews_lags(fit)
    yearly = {"annual_means": _annual_means(decades, values)} if flawed else {}
    return {"effective_size": inflated, "effective_size_santer": rescaled, **yearly,
            "prais_winsten": _gls(decades, values, True)[1], "cochrane_orcutt": _gls(decades, values, False)[1],
            f"newey_west_andrews_{lags}": _newey_west(fit, lags),
            **{f"newey_west_{lag}": _newey_west(fit, lag) for lag in FIXED_LAGS[flawed]},
            **{f"moving_blocks_{block}": _moving_blocks(fit, block) for block in BLOCKS[flawed]}}


def trend_alternatives(decades: np.ndarray, values: np.ndarray) -> dict[str, float]:
    """Trend estimates other than least squares that the trend key must accept."""
    return {"prais_winsten": _gls(decades, values, True)[0], "cochrane_orcutt": _gls(decades, values, False)[0],
            "theil_sen": float(stats.theilslopes(values, decades)[0])}


def _population_half_width() -> float:
    """The 95% half-width of the least-squares trend under the generating AR(1) residuals."""
    decades = np.arange(WEEKS) * 7 / DECADE_DAYS
    weights = (decades - decades.mean()) / ((decades - decades.mean()) ** 2).sum()
    apart = np.abs(np.subtract.outer(np.arange(WEEKS), np.arange(WEEKS)))
    return float(NORMAL_Q * np.sqrt(weights @ (SPREAD[True] ** 2 * PHI ** apart) @ weights))


def _band(half_widths: tuple[float, ...]) -> tuple[float, float]:
    return (1 - MARGIN_BELOW) * min(half_widths), (1 + MARGIN_ABOVE) * max(half_widths)


def _independent(fit: Fit) -> tuple[float, float]:
    """Half-widths that take the residuals as independent (textbook and robust to unequal variance), with a margin."""
    both = (_plain_half_width(fit), _newey_west(fit, 0))
    return (1 - PLAIN_TOLERANCE) * min(both), (1 + PLAIN_TOLERANCE) * max(both)


def _acceptable(decades: np.ndarray, values: np.ndarray, flawed: bool, truth: float) -> bool:
    fit = _ols(decades, values)
    if abs(fit.slope / TREND - 1) > TREND_OK:
        return False
    if any(abs(slope / fit.slope - 1) > TREND_AGREE for slope in trend_alternatives(decades, values).values()):
        return False
    plain, corrected = _plain_half_width(fit), tuple(corrections(decades, values, flawed).values())
    if not flawed:
        return all(abs(half / plain - 1) <= SOUND_AGREE for half in corrected)
    (low, high), (trap_low, trap_high) = _band(corrected), _independent(fit)
    typical = LAG_ONE_RANGE[0] <= _lag_one(fit.residuals) <= LAG_ONE_RANGE[1]
    tight = max(corrected) <= WIDEST * min(corrected) and min(corrected) <= truth <= max(corrected)
    return typical and tight and low - trap_high >= max((high - low) / 2, trap_high - trap_low)


def _draw(flawed: bool, seed: int, variant: str) -> tuple[str, random.Random]:
    truth = _population_half_width()
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        table = _table(_simulate(np.random.default_rng(gen.getrandbits(64)), flawed))
        if _acceptable(*_series(table), flawed, truth):
            return table, gen
    raise RuntimeError("could not draw a series whose corrected intervals agree")


def _station(heading: str) -> str:
    first, last = (day.strftime("%B %Y") for day in (FIRST_WEEK, FIRST_WEEK + timedelta(weeks=WEEKS - 1)))
    return STATION.format(heading=heading, rows=WEEKS, first=first, last=last)


def _key(table: str, flawed: bool) -> dict:
    decades, values = _series(table)
    fit = _ols(decades, values)
    trend = number(fit.slope, TREND_TOLERANCE * abs(fit.slope))
    if not flawed:
        plain = _plain_half_width(fit)
        return {"trend_per_decade": trend, "ci_half_width": number(plain, SOUND_TOLERANCE * plain)}
    low, high = _band(tuple(corrections(decades, values, flawed).values()))
    return {"trend_per_decade": trend, "ci_half_width": band(low, high, trap=_independent(fit))}


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    table, gen = _draw(flawed, seed, variant)
    if project:
        core = {"README.md": PROJECT_README, "data/series.csv": table, "docs/station.md": _station("# The station"),
                "analysis/trend.py": TREND_SCRIPT.format(path="data/series.csv")}
        files = pad(core, THEME, gen)
    else:
        files = {"README.md": SMALL_TITLE + _station("## The station") + SMALL_TAIL, "series.csv": table,
                 "trend.py": TREND_SCRIPT.format(path="series.csv")}
    request = REQUEST.format(script=COMMAND[variant][0])
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), _key(table, flawed), SKILLS)


def _loaded(files: Mapping[str, str]) -> tuple[np.ndarray, np.ndarray]:
    return _series(files["data/series.csv"] if "data/series.csv" in files else files["series.csv"])


def parse_output(stdout: str) -> dict:
    return {name: float(re.search(rf"{name}=(-?[\d.]+)", stdout).group(1))
            for name in ("trend_per_decade", "ci_half_width")}


def naive(files: Mapping[str, str]) -> dict:
    """The least-squares trend with the textbook interval for independent residuals."""
    fit = _ols(*_loaded(files))
    return {"trend_per_decade": fit.slope, "ci_half_width": _plain_half_width(fit)}


def careful(files: Mapping[str, str]) -> dict:
    """The same trend, its interval widened for the lag-1 correlation of the residuals."""
    fit = _ols(*_loaded(files))
    return {"trend_per_decade": fit.slope, "ci_half_width": _effective_size(fit)[0]}
