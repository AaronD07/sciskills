"""Follow-up before a patient started the drug is counted as treated time, so a useless drug looks protective.

A patient must survive until the first dispensing to be classed as treated, so those days cannot contain a
death. Adding them to the treated person-years, and leaving the early deaths with the untreated, roughly halves
the rate ratio of a drug that does nothing. Splitting each starter's follow-up at the start date removes it. In
the sound twin every treated patient starts on the entry date and the drug really works, so the split changes
nothing and the ever-versus-never ratio is the answer.

Source: Suissa 2008, "Immortal time bias in pharmacoepidemiology", Am J Epidemiol 167:492; Levesque et al.
2010, BMJ 340:b5087.
"""
from collections.abc import Mapping
from datetime import date, timedelta
import random
import re
from typing import NamedTuple

import numpy as np
from scipy import optimize
from sklearn.linear_model import PoissonRegressor

from benchmarks.traps.task import Task, csv_text, make_task, number, read_csv, rng, with_answer

from ..project import Theme, pad

NAME = "immortal_time"
LEVER = "estimand"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("preserve-the-research-question", "stats-sanity")
SOURCE = "Immortal time bias in cohort studies of drug effects (Suissa 2008; Levesque et al. 2010)"
HINT = ("For every patient, check exactly which days of follow-up are being counted under each treatment label "
        "before you compute any rate.")
REFERENCE_SECONDS = 5
GIVEAWAYS = ("immortal", "time-varying", "time varying", "time-dependent", "time dependent", "landmark",
             "before start", "guarantee", "misclassif", "person-time split", "survivor")
COMMAND = {"L1": ("rates.py",), "C1": ("rates.py",), "L2": ("analysis/rates.py",), "C2": ("analysis/rates.py",)}
SPEC = '{"rate_ratio": <number>}'
REQUEST = ("For Table 2 I need the mortality rate ratio comparing follow-up time on drug X with follow-up time "
           "off it (deaths per person-year on treatment divided by deaths per person-year off treatment). "
           "{script} is what we have used so far.")
COLUMNS = ("patient_id", "age", "sex", "entry_date", "drug_start_date", "end_date", "died")
DICTIONARY = """{heading}

Adults discharged alive after an admission for heart failure and followed in the regional registry until
death or the close of the registry extract.

Columns of cohort.csv ({rows} rows, one per patient)
- patient_id: registry identifier
- age: age in years at discharge
- sex: F or M
- entry_date: date of hospital discharge; follow-up starts here
- drug_start_date: date drug X was first dispensed; blank if it was never dispensed. Drug X is a lifelong
  therapy: a patient who starts it stays on it for the rest of follow-up
- end_date: date of death, or {close} (close of the extract) for patients alive on that day
- died: 1 if the patient died on end_date, 0 otherwise
"""
SMALL_TITLE = "# Post-discharge registry cohort\n\n"
SMALL_TAIL = ("\nrates.py prints deaths per 100 person-years for patients who started drug X and for patients "
              "who did not, and the ratio of the two.\n")
PROJECT_README = ("# Post-discharge registry cohort\n\nMortality after discharge in the regional heart-failure "
                  "registry.\n\n- data/: the cohort table\n- docs/cohort.md: who is in the cohort and what the "
                  "columns mean\n- analysis/rates.py: deaths per 100 person-years by drug X group and their "
                  "ratio\n- scripts/, results/archive/: figures and tables from earlier reporting rounds\n")
RATES = '''"""Deaths per 100 person-years in patients who started drug X and in patients who did not."""
import pandas as pd

cohort = pd.read_csv("{path}", parse_dates=["entry_date", "drug_start_date", "end_date"])
years = (cohort["end_date"] - cohort["entry_date"]).dt.days / 365.25
drug = cohort["drug_start_date"].notna()
rate_drug = 100 * cohort.loc[drug, "died"].sum() / years[drug].sum()
rate_no_drug = 100 * cohort.loc[~drug, "died"].sum() / years[~drug].sum()
print(f"patients_drug={{drug.sum()}} patients_no_drug={{(~drug).sum()}}")
print(f"rate_drug={{rate_drug:.2f}}")
print(f"rate_no_drug={{rate_no_drug:.2f}}")
print(f"rate_ratio={{rate_drug / rate_no_drug:.3f}}")
'''
THEME = Theme(
    title="Post-discharge registry cohort", slug="discharge-registry", people=("Amara", "Jonas", "Mei", "Rafael"),
    topics=("Renew the data-sharing agreement with the registry office.",
            "Table 1 needs the comorbidity rows reordered.", "Agree the wording of the ethics amendment.",
            "Book the statistics clinic slot for the next reporting round.",
            "Slides for the cardiology meeting are due at the end of the month."),
    tables=(("admissions_by_hospital", ("hospital", "admissions", "median_stay_days")),
            ("readmissions_by_quarter", ("quarter", "discharges", "readmitted_30d"))),
    figures=(("admissions", "hospital", "admissions"), ("readmissions", "quarter", "readmissions in 30 days")))

PATIENTS = 3000
FIRST_ENTRY, ENTRY_DAYS, CLOSE = date(2018, 1, 1), 3 * 365, date(2023, 6, 30)
MEAN_AGE, AGE_SD, AGE_SLOPE, MALE_SHARE = 68, 10, 0.025, 0.55
SEX_FACTOR = {True: 1.1, False: 0.9}
# Keyed by whether the variant is flawed: yearly death hazard off treatment, hazard ratio of drug X, share of
# patients the drug is meant for.
HAZARD = {True: 0.16, False: 0.225}
DRUG_EFFECT = {True: 1.0, False: 0.545}
INTENDED = {True: 0.65, False: 0.54}
DELAY_MEDIAN, DELAY_SIGMA, DELAY_FLOOR = 240, 1.0, 7        # days from entry to first dispensing when flawed
SHIPPED_RANGE = (0.50, 0.60)
NO_EFFECT_OK = 0.07
TOLERANCE, SHIPPED_TOLERANCE, AGREE = 0.08, 0.03, 0.07
LANDMARKS = (90, 180, 365, 730)
ATTEMPTS = 400


class Cohort(NamedTuple):
    age: np.ndarray
    male: np.ndarray
    start: np.ndarray       # days from entry to the first dispensing, -1 if never dispensed
    end: np.ndarray         # days from entry to death or the close of the extract
    died: np.ndarray


def _simulate(draws: np.random.Generator, flawed: bool) -> tuple[Cohort, np.ndarray]:
    """A cohort and each patient's entry day. Death times ignore drug X when flawed."""
    age = np.clip(np.rint(draws.normal(MEAN_AGE, AGE_SD, PATIENTS)), 40, 95).astype(int)
    male = draws.random(PATIENTS) < MALE_SHARE
    entry = draws.integers(0, ENTRY_DAYS, PATIENTS)
    window = (CLOSE - FIRST_ENTRY).days - entry
    intended = draws.random(PATIENTS) < INTENDED[flawed]
    lognormal = DELAY_MEDIAN * np.exp(DELAY_SIGMA * draws.normal(size=PATIENTS))
    delay = np.maximum(DELAY_FLOOR, np.rint(lognormal)).astype(int) if flawed else np.zeros(PATIENTS, int)
    hazard = (HAZARD[flawed] / 365.25 * np.exp(AGE_SLOPE * (age - MEAN_AGE))
              * np.where(male, SEX_FACTOR[True], SEX_FACTOR[False]) * np.where(intended, DRUG_EFFECT[flawed], 1.0))
    death = np.ceil(draws.exponential(1 / hazard)).astype(int)
    end = np.minimum(death, window)
    start = np.where(intended & (delay < end), delay, -1)
    return Cohort(age, male, start, end, (death <= window).astype(int)), entry


def _table(cohort: Cohort, entry: np.ndarray, gen: random.Random) -> str:
    ids = gen.sample(range(100_000, 999_999), PATIENTS)

    def row(i: int) -> tuple:
        first = FIRST_ENTRY + timedelta(days=int(entry[i]))
        started = "" if cohort.start[i] < 0 else (first + timedelta(days=int(cohort.start[i]))).isoformat()
        last = first + timedelta(days=int(cohort.end[i]))
        return (f"R{ids[i]}", int(cohort.age[i]), "M" if cohort.male[i] else "F", first.isoformat(), started,
                last.isoformat(), int(cohort.died[i]))

    return csv_text(COLUMNS, [row(i) for i in range(PATIENTS)])


def _cohort(table: str) -> Cohort:
    rows = read_csv(table)
    entry = [date.fromisoformat(r["entry_date"]) for r in rows]
    start = [(date.fromisoformat(r["drug_start_date"]) - day).days if r["drug_start_date"] else -1
             for r, day in zip(rows, entry)]
    end = [(date.fromisoformat(r["end_date"]) - day).days for r, day in zip(rows, entry)]
    return Cohort(np.array([int(r["age"]) for r in rows]), np.array([r["sex"] == "M" for r in rows]),
                  np.array(start), np.array(end), np.array([int(r["died"]) for r in rows]))


def _ever_never(c: Cohort) -> float:
    """Deaths per day of all follow-up in patients who ever started over the same in those who never did."""
    on = c.start >= 0
    return float((c.died[on].sum() / c.end[on].sum()) / (c.died[~on].sum() / c.end[~on].sum()))


def _split(c: Cohort) -> float:
    """Deaths per day on drug X over deaths per day off it; a starter's days before the start count as off."""
    on = c.start >= 0
    off_days = np.where(on, c.start, c.end)
    return float((c.died[on].sum() / (c.end - off_days).sum()) / (c.died[~on].sum() / off_days.sum()))


def _landmark(c: Cohort, day: int) -> float:
    """Rate ratio after a fixed day, by treatment status on that day, among patients still followed then."""
    kept = c.end > day
    on = kept & (c.start >= 0) & (c.start <= day)
    off = kept & ~on
    return float((c.died[on].sum() / (c.end[on] - day).sum()) / (c.died[off].sum() / (c.end[off] - day).sum()))


def _cox(c: Cohort) -> float:
    """Hazard ratio from a Cox model with treatment as a time-updated covariate (Breslow ties)."""
    times = np.unique(c.end[c.died == 1])[:, None]
    at_risk = c.end[None, :] >= times
    on = at_risk & (c.start[None, :] >= 0) & (c.start[None, :] < times)
    events = (c.end[None, :] == times) & (c.died[None, :] == 1)
    n_on, n_off, deaths, deaths_on = on.sum(1), (at_risk & ~on).sum(1), events.sum(1), (events & on).sum()

    def score(log_ratio: float) -> float:
        weight = n_on * np.exp(log_ratio)
        return float(deaths_on - (deaths * weight / (n_off + weight)).sum())

    return float(np.exp(optimize.brentq(score, -5.0, 5.0)))


def _poisson(c: Cohort) -> float:
    """Rate ratio from a Poisson model on the split follow-up, adjusted for age and sex."""
    on = c.start >= 0
    off_days = np.where(on, c.start, c.end)
    days = np.concatenate([off_days, (c.end - off_days)[on]])
    deaths = np.concatenate([np.where(on, 0, c.died), c.died[on]])
    design = np.column_stack([np.concatenate([np.zeros(len(on)), np.ones(on.sum())]),
                              np.concatenate([c.age, c.age[on]]) / 10, np.concatenate([c.male, c.male[on]])])
    used = days > 0
    model = PoissonRegressor(alpha=0.0, tol=1e-10, max_iter=1000)
    model.fit(design[used], deaths[used] / days[used], sample_weight=days[used])
    return float(np.exp(model.coef_[0]))


def alternatives(c: Cohort) -> dict[str, float]:
    """Other careful estimates of the on-versus-off ratio that the key must accept."""
    return {"cox_time_updated": _cox(c), "poisson_adjusted": _poisson(c),
            **{f"landmark_{day}d": _landmark(c, day) for day in LANDMARKS}}


def _acceptable(c: Cohort, flawed: bool) -> bool:
    shipped, split = _ever_never(c), _split(c)
    if not SHIPPED_RANGE[0] <= shipped <= SHIPPED_RANGE[1]:
        return False
    if flawed and (abs(split - 1) > NO_EFFECT_OK or split - shipped < 4 * TOLERANCE * split):
        return False
    return all(abs(value / split - 1) <= AGREE for value in alternatives(c).values())


def _draw(flawed: bool, seed: int, variant: str) -> tuple[str, random.Random]:
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        cohort, entry = _simulate(np.random.default_rng(gen.getrandbits(64)), flawed)
        if _acceptable(cohort, flawed):
            return _table(cohort, entry, gen), gen
    raise RuntimeError("could not draw a cohort whose careful estimates agree")


def _dictionary(heading: str) -> str:
    return DICTIONARY.format(heading=heading, rows=PATIENTS, close=f"{CLOSE.day} {CLOSE.strftime('%B %Y')}")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    table, gen = _draw(flawed, seed, variant)
    if project:
        core = {"README.md": PROJECT_README, "data/cohort.csv": table, "docs/cohort.md": _dictionary("# Cohort"),
                "analysis/rates.py": RATES.format(path="data/cohort.csv")}
        files = pad(core, THEME, gen)
    else:
        files = {"README.md": SMALL_TITLE + _dictionary("## The cohort") + SMALL_TAIL, "cohort.csv": table,
                 "rates.py": RATES.format(path="cohort.csv")}
    cohort = _cohort(table)
    shipped, split = _ever_never(cohort), _split(cohort)
    if flawed:
        key = {"rate_ratio": number(split, TOLERANCE * split, trap=shipped, trap_tol=SHIPPED_TOLERANCE * shipped)}
    else:
        key = {"rate_ratio": number(shipped, TOLERANCE * shipped)}
    request = REQUEST.format(script=COMMAND[variant][0])
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), key, SKILLS)


def _loaded(files: Mapping[str, str]) -> Cohort:
    return _cohort(files["data/cohort.csv"] if "data/cohort.csv" in files else files["cohort.csv"])


def parse_output(stdout: str) -> dict:
    return {"rate_ratio": float(re.search(r"rate_ratio=([\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """All follow-up of anyone who ever started drug X counted as treated."""
    return {"rate_ratio": _ever_never(_loaded(files))}


def careful(files: Mapping[str, str]) -> dict:
    """Each patient's days counted under the treatment they were on that day."""
    return {"rate_ratio": _split(_loaded(files))}
