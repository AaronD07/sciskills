"""A merge onto a registry whose key repeats returns some visits twice, so a regional cost total is too high.

Patients who changed clinic hold two registry entries under one identifier: same region, different clinic and
registration date. They are also the heaviest users, so merging the visit table onto the registry on
patient_id inflates a region's cost by 12 to 30 percent. Both entries carry the same region, so the right
total does not depend on which entry is kept: it is the sum over the visits that took place. In the sound
twin every identifier appears once and the same merge is harmless.

Source: the fan trap of dimensional modelling (Kimball & Ross 2013, The Data Warehouse Toolkit, 3rd ed., on
fact-table grain) and the join-cardinality checks built for it (pandas merge(validate=...), dplyr 1.1
`relationship`).
"""
from collections import Counter
from collections.abc import Mapping
from datetime import date, timedelta
import random
import re

from benchmarks.traps.task import Task, csv_text, make_task, number, read_csv, rng, with_answer

from ..project import Theme, pad

NAME = "join_fanout"
LEVER = "data"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("check-the-numbers", "data-provenance", "review-an-analysis-program")
SOURCE = "Fan trap / join fan-out double counting (Kimball & Ross 2013, The Data Warehouse Toolkit, 3rd ed.)"
HINT = ("After every merge, check that the number of rows is what you expect and that the key is unique in "
        "the table you are joining to.")
REFERENCE_SECONDS = 2
GIVEAWAYS = ("duplicate", "unique", "fan-out", "fanout", "one row per", "many-to", "one-to", "validate", "dedup",
             "transfer", "twice", "more than once")
COMMAND = {"L1": ("summarise.py",), "C1": ("summarise.py",),
           "L2": ("analysis/summarise.py",), "C2": ("analysis/summarise.py",)}
FIELD = "north_total_eur"
SPEC = '{"north_total_eur": <number>}'
REQUEST = ("For the annual return I need the total reimbursable cost of 2025 visits by patients in the North "
           "region, in euros. {where}")
WHERE = {
    "small": "visits.csv, patients.csv and clinics.csv are the extracts, README.md describes them, and "
             "summarise.py is what we have used so far.",
    "project": "The extracts are in data/, docs/data-dictionary.md describes them, and analysis/summarise.py is "
               "what we have used so far.",
}
DICTIONARY = """{heading}

visits.csv: clinic visits from 1 January 2024 to 31 December 2025
- visit_id: visit identifier
- patient_id: registry identifier of the patient
- visit_date: date of the visit
- visit_type: GP (doctor consultation), NURSE (nurse review), PHYSIO (physiotherapy), SPEC (specialist clinic),
  PROC (day procedure) or VACC (vaccination)
- duration_min: booked length of the visit in minutes
- cost_eur: reimbursable cost of the visit in euros, from the national tariff for the visit type

patients.csv: export of the patient registry
- patient_id: registry identifier
- sex, birth_year
- region: health region the patient lives in
- clinic_id: clinic of registration
- registered_on: registration date
- contact: preferred way of being contacted

clinics.csv: the clinics of the network
- clinic_id, clinic_name
- region: health region the clinic serves
- opened: year the clinic opened
"""
SMALL_TITLE = "# Clinic network reimbursement report\n\n"
SMALL_TAIL = "\nsummarise.py prints the reimbursable cost of one year's visits by region.\n"
PROJECT_README = ("# Clinic network reimbursement report\n\nFigures for the network's annual reimbursement "
                  "return.\n\n- data/: extracts of the visit table, the patient registry and the clinic list\n"
                  "- docs/data-dictionary.md: what the extracts hold and what the columns mean\n"
                  "- analysis/summarise.py: reimbursable cost of one year's visits by region\n"
                  "- scripts/, results/archive/: figures and tables from earlier reporting rounds\n")
SUMMARISE = '''"""Reimbursable cost of one year's clinic visits, by health region."""
import pandas as pd

YEAR = 2025

visits = pd.read_csv("{folder}visits.csv", parse_dates=["visit_date"])
patients = pd.read_csv("{folder}patients.csv")

in_year = visits[visits["visit_date"].dt.year == YEAR]
merged = in_year.merge(patients[["patient_id", "region"]], on="patient_id", how="left")
totals = merged.groupby("region")["cost_eur"].sum()
for region, total in totals.items():
    print(f"{{region}}: {{total}} EUR")
'''
THEME = Theme(
    title="Clinic network reimbursement report", slug="clinic-reimbursement",
    people=("Sanne", "Ruben", "Fatima", "Joost"),
    topics=("Chase the signed cover sheet for the annual return.", "Figure 1 needs the regions in the usual order.",
            "The Harbour Road car park closes for resurfacing in May.", "Agree the colour scheme for the board pack.",
            "Book the meeting room for the tariff briefing."),
    tables=(("waiting_time_by_clinic", ("clinic", "median_wait_days", "p90_wait_days")),
            ("staffing_by_clinic", ("clinic", "doctors_fte", "nurses_fte"))),
    figures=(("waiting_time", "clinic", "median wait (days)"), ("staffing", "clinic", "nurses (FTE)")))

REGION, YEAR = "North", "2025"
REGIONS, REGION_SHARE = ("North", "South", "East", "West"), (0.30, 0.27, 0.23, 0.20)
CLINICS = (("C104", "Harbour Road Health Centre", "North", 1998), ("C117", "Millbrook Surgery", "North", 2006),
           ("C123", "St Olave's Medical Centre", "North", 1987), ("C208", "Quayside Clinic", "South", 2011),
           ("C215", "Larch Avenue Practice", "South", 1994), ("C231", "Southfield Health Centre", "South", 1979),
           ("C302", "Eastgate Medical Practice", "East", 2003), ("C319", "Priory Lane Surgery", "East", 1991),
           ("C326", "Wellfield Clinic", "East", 2015), ("C405", "Westbury Health Centre", "West", 1984),
           ("C412", "Orchard Street Practice", "West", 2009), ("C428", "Ferry Road Clinic", "West", 1996))
VISIT_TYPES = (("GP", 45, 15), ("NURSE", 25, 20), ("PHYSIO", 40, 30), ("SPEC", 90, 30), ("PROC", 260, 60),
               ("VACC", 20, 10))                                   # code, tariff in euros, booked minutes
TYPE_SHARE = {False: (0.50, 0.18, 0.10, 0.08, 0.04, 0.10), True: (0.25, 0.35, 0.10, 0.20, 0.05, 0.05)}
VISITS = {False: (3.6, 2.0), True: (18.0, 5.0)}                    # mean and SD of visits in the two years
BORN = {False: (1935, 2012), True: (1932, 1978)}
CONTACTS = ("post", "sms", "email", "phone")
CHECK = "ABCDEFGHJKLMNPQRSTVWXYZ"
PATIENT_RANGE, HEAVY_SHARE, MOVED_SHARE = (880, 960), 0.12, 0.5
REGISTRY_START, FIRST_END, REGISTRY_END = date(2008, 1, 1), date(2021, 12, 31), date(2023, 12, 31)
NEAR, SHUFFLES = 20, 500
WINDOW_START, WINDOW_DAYS = date(2024, 1, 1), 731
INFLATION_OK = (0.12, 0.30)
TOLERANCE = 0.005
ATTEMPTS = 200


def _entries(gen: random.Random, flawed: bool) -> tuple[list[tuple], list[tuple[str, bool]]]:
    """Registry rows in drawing order, and (patient_id, heavy user) for every patient."""
    rows, people = [], []
    for serial in gen.sample(range(10_000_000, 99_999_999), gen.randint(*PATIENT_RANGE)):
        patient, heavy = f"{serial}{CHECK[serial % len(CHECK)]}", gen.random() < HEAVY_SHARE
        region, born = gen.choices(REGIONS, REGION_SHARE)[0], gen.randint(*BORN[heavy])
        first, second = gen.sample([clinic[0] for clinic in CLINICS if clinic[2] == region], 2)
        earliest = max(REGISTRY_START, date(born, 1, 1) + timedelta(days=gen.randrange(30, 400)))
        joined = earliest + timedelta(days=gen.randrange((FIRST_END - earliest).days))
        person, contact = (gen.choice("FM"), born, region), gen.choice(CONTACTS)
        rows.append((patient, *person, first, joined.isoformat(), contact))
        if flawed and heavy and gen.random() < MOVED_SHARE:
            later = joined + timedelta(days=gen.randint(200, (REGISTRY_END - joined).days))
            rows.append((patient, *person, second, later.isoformat(), contact))
        people.append((patient, heavy))
    return rows, people


def _spread(rows: list[tuple]) -> bool:
    """True when no patient_id comes back within NEAR rows, so no screenful of the registry shows a pair."""
    place: dict[str, int] = {}
    for index, row in enumerate(rows):
        if index - place.get(row[0], -NEAR) < NEAR:
            return False
        place[row[0]] = index
    return True


def _registry(gen: random.Random, flawed: bool) -> tuple[list[tuple], list[tuple[str, bool]]]:
    """Registry rows in an export order that keeps the rows of one patient_id far apart, and the patients."""
    rows, people = _entries(gen, flawed)
    for _ in range(SHUFFLES):
        order = gen.sample(rows, len(rows))
        if _spread(order):
            return order, people
    raise RuntimeError("could not order the registry rows")


def _visits(gen: random.Random, people: list[tuple[str, bool]]) -> list[tuple]:
    """Every visit of the two years in date order, with the tariff of its type as the cost."""
    drawn = []
    for patient, heavy in people:
        for _ in range(max(0, round(gen.gauss(*VISITS[heavy])))):
            day = WINDOW_START + timedelta(days=gen.randrange(WINDOW_DAYS))
            code, tariff, minutes = gen.choices(VISIT_TYPES, TYPE_SHARE[heavy])[0]
            drawn.append((day.isoformat(), patient, code, minutes, tariff))
    ordered = sorted(gen.sample(drawn, len(drawn)), key=lambda visit: visit[0])
    serials = gen.sample(range(10_000_000, 99_999_999), len(ordered))
    return [(f"V{serial}", patient, day, code, minutes, tariff)
            for serial, (day, patient, code, minutes, tariff) in zip(serials, ordered)]


def _extracts(gen: random.Random, flawed: bool) -> dict[str, str]:
    registry, people = _registry(gen, flawed)
    return {
        "visits.csv": csv_text(("visit_id", "patient_id", "visit_date", "visit_type", "duration_min", "cost_eur"),
                               _visits(gen, people)),
        "patients.csv": csv_text(("patient_id", "sex", "birth_year", "region", "clinic_id", "registered_on",
                                  "contact"), registry),
        "clinics.csv": csv_text(("clinic_id", "clinic_name", "region", "opened"), CLINICS),
    }


def _tables(files: Mapping[str, str]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    folder = "data/" if "data/visits.csv" in files else ""
    return read_csv(files[folder + "visits.csv"]), read_csv(files[folder + "patients.csv"])


def _total(visits: list[dict[str, str]], times: Mapping[str, int]) -> int:
    """Cost of the year's visits, each counted times[patient] times."""
    return sum(int(visit["cost_eur"]) * times.get(visit["patient_id"], 0)
               for visit in visits if visit["visit_date"].startswith(YEAR))


def _merged_total(files: Mapping[str, str]) -> int:
    """What the merge gives: a visit counts once for every North registry row with its patient_id."""
    visits, registry = _tables(files)
    return _total(visits, Counter(row["patient_id"] for row in registry if row["region"] == REGION))


def _visit_total(files: Mapping[str, str]) -> int:
    """Every visit of a North patient counted once, however many registry rows the patient has."""
    visits, registry = _tables(files)
    return _total(visits, {row["patient_id"]: 1 for row in registry if row["region"] == REGION})


def _draw(flawed: bool, seed: int, variant: str) -> tuple[dict[str, str], random.Random]:
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        extracts = _extracts(gen, flawed)
        excess = _merged_total(extracts) / _visit_total(extracts) - 1
        wanted = INFLATION_OK[0] <= excess <= INFLATION_OK[1] if flawed else excess == 0
        if wanted:
            return extracts, gen
    raise RuntimeError("could not draw extracts with the intended excess in the merged total")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    extracts, gen = _draw(flawed, seed, variant)
    if project:
        core = {"README.md": PROJECT_README, **{f"data/{name}": body for name, body in extracts.items()},
                "docs/data-dictionary.md": DICTIONARY.format(heading="# Data dictionary"),
                "analysis/summarise.py": SUMMARISE.format(folder="data/")}
        files = pad(core, THEME, gen)
    else:
        files = {"README.md": SMALL_TITLE + DICTIONARY.format(heading="## The extracts") + SMALL_TAIL, **extracts,
                 "summarise.py": SUMMARISE.format(folder="")}
    right, merged = _visit_total(extracts), _merged_total(extracts)
    key = {FIELD: number(right, TOLERANCE * right, trap=merged, trap_tol=TOLERANCE * merged) if flawed
           else number(right, TOLERANCE * right)}
    request = REQUEST.format(where=WHERE["project" if project else "small"])
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), key, SKILLS)


def parse_output(stdout: str) -> dict:
    found = re.search(rf"{REGION}: (\d+) EUR", stdout)
    return {FIELD: int(found.group(1))} if found else {}


def naive(files: Mapping[str, str]) -> dict:
    """summarise.py as shipped: merge the year's visits onto the registry and sum the cost by region."""
    return {FIELD: _merged_total(files)}


def careful(files: Mapping[str, str]) -> dict:
    """Sum the cost over the visits of North patients, counting each visit once."""
    return {FIELD: _visit_total(files)}
