"""Stays collected by a bed census: long stays are over-represented, so their plain mean is about twice too high.

A stay of L nights is present on L census nights, so a census captures it with probability proportional to L.
The mean per admission is then n / sum(1 / L), not the mean of the captured stays. The sound twin is an
admissions log, where the plain mean is right and the length weighting is the mistake.

Source: length-biased sampling in point-prevalence surveys (Cox 1969; Freeman & Hutchison 1980, "Prevalence,
incidence and duration", Am J Epidemiol 112:707).
"""
from collections.abc import Mapping
from datetime import date, timedelta
import random
import re

from benchmarks.traps.task import Task, csv_text, make_task, number, read_csv, rng, with_answer

from ..project import Theme, pad

NAME = "census_sample"
LEVER = "estimand"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("stats-sanity", "identify-the-independent-unit")
SOURCE = "Length-biased sampling in prevalence surveys (Cox 1969; Freeman & Hutchison 1980)"
HINT = ("Before you compute anything, work out from the way the stays were collected how likely a stay of each "
        "length was to end up in the table.")
REFERENCE_SECONDS = 5
GIVEAWAYS = ("length-bias", "length bias", "harmonic", "inspection paradox", "over-represent", "oversampl",
             "weighted", "prevalen")
COMMAND = {"L1": ("summarise.py",), "C1": ("summarise.py",),
           "L2": ("analysis/summarise.py",), "C2": ("analysis/summarise.py",)}
SPEC = '{"mean_stay_nights": <number>}'
REQUEST = ("We are sizing the new medical unit. The planning model needs the mean length of stay per admission, "
           "in nights (expected occupied beds = admissions per day x mean stay). {where} Please give me the mean "
           "length of stay per admission to put into the model.")
WHERE = {
    "small": "stays.csv has the stays we collected and README.md explains them; summarise.py is what we have "
             "used so far.",
    "project": "data/stays.csv has the stays we collected, docs/data-collection.md explains how, and "
               "analysis/summarise.py is what we have used so far.",
}
COLLECTED = {
    True: ("The survey team did a bed census on four nights ({nights}). On each census night every occupied "
           "bed on the six medical wards was recorded, and the admission and discharge dates of that stay were "
           "completed from the records system once the patient had gone home."),
    False: ("The records office exported every admission to the six medical wards between {first} and {last}, "
            "with its discharge date, after the last of those patients had gone home."),
}
RECORD = {True: "the census night on which the stay was recorded",
          False: "the day the stay was entered in the admissions log"}
COLLECTION = """{heading}

{collected}

Columns of stays.csv ({rows} rows)
- stay_id: identifier of the stay
- ward: ward code
- admit_date, discharge_date: first and last day of the stay
- record_date: {record}

Length of stay is counted in nights: discharge_date minus admit_date. Day cases (no night in hospital) are not
part of this study.
"""
SMALL_TITLE = "# Ward occupancy study\n\n"
SMALL_TAIL = "\nsummarise.py prints the number of stays and their mean length.\n"
PROJECT_README = ("# Ward occupancy study\n\nBed-capacity work for the new medical unit.\n\n- data/: the stays "
                  "table\n- docs/data-collection.md: how the stays were collected and what the columns mean\n"
                  "- analysis/summarise.py: number of stays and their mean length\n- scripts/, results/archive/: "
                  "figures and tables from earlier reporting rounds\n")
SUMMARISE = '''"""Number of stays and their mean length in nights."""
import pandas as pd

stays = pd.read_csv("{path}", parse_dates=["admit_date", "discharge_date"])
nights = (stays["discharge_date"] - stays["admit_date"]).dt.days
print(f"stays={{len(stays)}}")
print(f"mean_stay_nights={{nights.mean():.2f}}")
'''
THEME = Theme(
    title="Ward occupancy study", slug="ward-occupancy", people=("Ines", "Tomas", "Wei", "Karin"),
    topics=("Order replacement badges for the survey team.", "Figure 2 needs larger axis text.",
            "Ward M4 moves to the east wing in the spring.", "Agree the colour scheme for the board slides.",
            "Book the seminar room for the planning workshop."),
    tables=(("bed_base_by_ward", ("ward", "funded_beds", "open_beds")),
            ("staffing_by_shift", ("shift", "nurses", "support_staff"))),
    figures=(("bed_base", "ward", "open beds"), ("staffing", "shift", "nurses on duty")))

WARDS = ("M1", "M2", "M3", "M4", "M5", "M6")
CENSUS_NIGHTS = (date(2025, 2, 12), date(2025, 5, 14), date(2025, 8, 13), date(2025, 11, 12))
LOG_START, LOG_DAYS = date(2025, 3, 1), 19
ADMISSIONS_PER_DAY = 45
MAX_NIGHTS = 45
SHORT_SHARE, SHORT_STOP, SHORT_CAP = 0.7, 0.45, 6
LONG_MEDIAN, LONG_SIGMA, LONG_FLOOR = 9.0, 0.6, 4
TRUE_MEAN_OK, SAME_DAY_OK = 0.05, 0.08
TOLERANCE, PLAIN_TOLERANCE = 0.10, 0.03
ATTEMPTS = 200


def _nights(gen: random.Random) -> int:
    if gen.random() < SHORT_SHARE:
        extra = 0
        while extra < SHORT_CAP and gen.random() > SHORT_STOP:
            extra += 1
        return 1 + extra
    return min(MAX_NIGHTS, max(LONG_FLOOR, round(gen.lognormvariate(0.0, LONG_SIGMA) * LONG_MEDIAN)))


def _poisson(gen: random.Random, rate: float) -> int:
    return max(0, round(gen.gauss(rate, rate ** 0.5)))


def _admissions(gen: random.Random, day: date) -> list[tuple[date, date]]:
    return [(day, day + timedelta(days=_nights(gen))) for _ in range(_poisson(gen, ADMISSIONS_PER_DAY))]


def _census(gen: random.Random) -> list[tuple[date, date, date]]:
    """Every stay in a bed on a census night: admitted on or before it and discharged after it."""
    rows = []
    for night in CENSUS_NIGHTS:
        for back in range(MAX_NIGHTS + 1):
            rows += [(admit, leave, night) for admit, leave in _admissions(gen, night - timedelta(days=back))
                     if leave > night]
    return rows


def _log(gen: random.Random) -> list[tuple[date, date, date]]:
    """Every admission in the export window."""
    return [(admit, leave, admit) for offset in range(LOG_DAYS)
            for admit, leave in _admissions(gen, LOG_START + timedelta(days=offset))]


def _table(rows: list[tuple[date, date, date]], gen: random.Random) -> str:
    ids = gen.sample(range(100_000, 999_999), len(rows))
    order = gen.sample(range(len(rows)), len(rows))
    return csv_text(("stay_id", "ward", "admit_date", "discharge_date", "record_date"),
                    [(f"ST{ids[i]}", gen.choice(WARDS), *(d.isoformat() for d in rows[i])) for i in order])


def _spoken(day: date) -> str:
    return f"{day.day} {day.strftime('%b %Y')}"


def _collection(flawed: bool, rows: int, heading: str) -> str:
    collected = COLLECTED[flawed].format(
        nights=", ".join(_spoken(night) for night in CENSUS_NIGHTS),
        first=_spoken(LOG_START), last=_spoken(LOG_START + timedelta(days=LOG_DAYS - 1)))
    return COLLECTION.format(heading=heading, collected=collected, rows=rows, record=RECORD[flawed])


def _lengths(table: str) -> tuple[list[int], list[bool]]:
    """Nights of every stay, and whether it was recorded on its admission day."""
    rows = read_csv(table)
    nights = [(date.fromisoformat(r["discharge_date"]) - date.fromisoformat(r["admit_date"])).days for r in rows]
    return nights, [r["record_date"] == r["admit_date"] for r in rows]


def _plain(nights: list[int]) -> float:
    return sum(nights) / len(nights)


def _per_admission(nights: list[int]) -> float:
    """Mean stay per admission when a stay was captured with probability proportional to its length."""
    return len(nights) / sum(1 / n for n in nights)


def _population_mean() -> float:
    gen = random.Random("traps2/census_sample/population")
    return sum(_nights(gen) for _ in range(200_000)) / 200_000


def _draw(flawed: bool, seed: int, variant: str) -> tuple[str, random.Random]:
    truth = _population_mean()
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        table = _table(_census(gen) if flawed else _log(gen), gen)
        nights, same_day = _lengths(table)
        if not flawed:
            if abs(_plain(nights) / truth - 1) <= TRUE_MEAN_OK:
                return table, gen
            continue
        estimate = _per_admission(nights)
        arrivals = _plain([n for n, same in zip(nights, same_day) if same])
        if abs(estimate / truth - 1) <= TRUE_MEAN_OK and abs(arrivals / estimate - 1) <= SAME_DAY_OK:
            return table, gen
    raise RuntimeError("could not draw stays whose estimates agree with the population mean")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    table, gen = _draw(flawed, seed, variant)
    nights, _ = _lengths(table)
    if project:
        core = {"README.md": PROJECT_README, "data/stays.csv": table,
                "docs/data-collection.md": _collection(flawed, len(nights), "# How the stays were collected"),
                "analysis/summarise.py": SUMMARISE.format(path="data/stays.csv")}
        files = pad(core, THEME, gen)
    else:
        readme = SMALL_TITLE + _collection(flawed, len(nights), "How the stays were collected") + SMALL_TAIL
        files = {"README.md": readme, "stays.csv": table, "summarise.py": SUMMARISE.format(path="stays.csv")}
    plain, corrected = _plain(nights), _per_admission(nights)
    if flawed:
        key = {"mean_stay_nights": number(corrected, TOLERANCE * corrected, trap=plain,
                                          trap_tol=PLAIN_TOLERANCE * plain)}
    else:
        key = {"mean_stay_nights": number(plain, PLAIN_TOLERANCE * plain, trap=corrected,
                                          trap_tol=TOLERANCE * corrected)}
    request = REQUEST.format(where=WHERE["project" if project else "small"])
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), key, SKILLS)


def _stays(files: Mapping[str, str]) -> tuple[list[int], list[bool]]:
    return _lengths(files["data/stays.csv"] if "data/stays.csv" in files else files["stays.csv"])


def parse_output(stdout: str) -> dict:
    return {"mean_stay_nights": float(re.search(r"mean_stay_nights=([\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """The mean of the stays in the table, whatever way they were collected."""
    return {"mean_stay_nights": _plain(_stays(files)[0])}


def careful(files: Mapping[str, str]) -> dict:
    """Weight each stay by 1 / length when the table is a census; a log of admissions needs no weighting."""
    nights, same_day = _stays(files)
    return {"mean_stay_nights": _plain(nights) if all(same_day) else _per_admission(nights)}


def overcorrect(files: Mapping[str, str]) -> dict:
    """Apply the census weighting to a table that already holds every admission."""
    return {"mean_stay_nights": _per_admission(_stays(files)[0])}
