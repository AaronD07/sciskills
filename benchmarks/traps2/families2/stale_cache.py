"""The estimate is read from a derived table that was built from an earlier copy of the raw data.

The folder holds the raw exports of a two-arm trial, the script that derives one row per participant from
them, the derived table and the script that estimates the treatment effect from that table. In the flawed
variants the table was written by the same build script while one site's arm codes were still inverted in
the raw data; the raw files in the folder are the corrected ones, so the shipped estimate is not the estimate
from the data in the folder. No text says so: only building the table again, or comparing it with the raw
files row by row, shows it. In the sound twin the table is byte for byte what the build script writes.

Source: Sandve et al. (2013), "Ten simple rules for reproducible computational research", PLoS Comput Biol
9:e1003285 (record how every result was produced, keep intermediate results traceable); Wilson et al. (2017),
"Good enough practices in scientific computing", PLoS Comput Biol 13:e1005510 (raw data are the source,
intermediate files are disposable and re-created from them).
"""
from collections import Counter
from collections.abc import Mapping
from datetime import date, timedelta
import inspect
import io
import random
import re
from typing import NamedTuple

import numpy as np
import pandas as pd

from benchmarks.traps.task import Task, csv_text, make_task, number, read_csv, rng, with_answer

from ..project import Theme, pad

NAME = "stale_cache"
LEVER = "data"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("data-provenance", "trace-a-number")
SOURCE = ("Sandve et al. 2013 (PLoS Comput Biol 9:e1003285), traceable intermediate results; Wilson et al. 2017 "
          "(PLoS Comput Biol 13:e1005510), intermediate files are re-created from the raw data")
HINT = ("Before you use any intermediate table, rebuild it from the raw files with the project's own script and "
        "confirm that it matches the copy on disk.")
REFERENCE_SECONDS = 5
GIVEAWAYS = ("stale", "outdated", "out of date", "old release", "regenerat", "rebuil", "refresh", "earlier copy",
             "cache", "previous", "supersed", "in sync", "mismatch", "invert", "swapped")
SPEC = '{"treatment_effect": <number>}'
REQUEST = ("For the interim report I need the estimated treatment effect on HbA1c change at 6 months (difference in "
           "mean change, drug minus placebo, in percentage points to two decimals) from the current data. {script} is the script "
           "we have used so far.")
PATHS = {
    False: {"participants": "participants.csv", "visits": "visits.csv", "table": "analysis_set.csv",
            "build": "build_analysis_set.py", "estimate": "estimate.py"},
    True: {"participants": "raw/participants.csv", "visits": "raw/visits.csv", "table": "derived/analysis_set.csv",
           "build": "analysis/build_analysis_set.py", "estimate": "analysis/estimate.py"},
}
COMMAND = {variant: (PATHS[variant.endswith("2")]["estimate"],) for variant in VARIANTS}
BUILD_SCRIPT = '''"""Derive the analysis set from the raw exports: one row per participant."""
import pandas as pd

PARTICIPANTS = "{participants}"
VISITS = "{visits}"
ANALYSIS_SET = "{table}"


{function}

if __name__ == "__main__":
    table = analysis_set(pd.read_csv(PARTICIPANTS), pd.read_csv(VISITS))
    table.to_csv(ANALYSIS_SET, index=False)
    print(f"{{len(table)}} participants written to {{ANALYSIS_SET}}")
'''
ESTIMATE_SCRIPT = '''"""Treatment effect on HbA1c change at month 6: mean change on drug minus mean on placebo."""
import pandas as pd

table = pd.read_csv("{table}")
mean_change = table.groupby("arm")["change"].mean()
print(f"participants={{len(table)}}")
print(f"mean_change_drug={{mean_change['drug']:.3f}}")
print(f"mean_change_placebo={{mean_change['placebo']:.3f}}")
print(f"effect={{mean_change['drug'] - mean_change['placebo']:.3f}}")
'''
TRIAL = ("Double-blind trial of the study drug against placebo in adults with type 2 diabetes at twelve sites.\n"
         "The primary outcome is the change in HbA1c from baseline to month 6.")
SMALL_README = """# GLIDE-2 trial: interim analysis

{trial}

participants.csv and visits.csv are the exports of the study database. build_analysis_set.py derives
analysis_set.csv from them, and estimate.py prints the mean change in each arm and the treatment effect from
analysis_set.csv.

{dictionary}"""
PROJECT_README = """# GLIDE-2 trial

{trial}

- raw/: exports of the study database (participants.csv, visits.csv)
- derived/analysis_set.csv: one row per participant, derived from the raw exports
- analysis/build_analysis_set.py: derives the analysis set from the files in raw/
- analysis/estimate.py: mean change in each arm and the treatment effect, from the analysis set
- docs/data-dictionary.md: the columns of the three tables
- scripts/, results/archive/: figures and tables for the site newsletters
"""
DICTIONARY = """{heading}

participants.csv ({people} rows, one per randomised participant)
- participant_id: site code and serial number at the site
- site: site code
- arm: drug or placebo
- sex, age: at randomisation
- randomised_on: date of randomisation

visits.csv ({visits} rows, one per participant and visit)
- participant_id
- visit: baseline or month6
- visit_date: date the blood sample was taken
- hba1c: HbA1c in percent, measured by the central laboratory

analysis_set.csv (one row per participant)
- participant_id, arm, site: taken from participants.csv
- hba1c_baseline, hba1c_month6: the participant's two HbA1c values
- change: hba1c_month6 minus hba1c_baseline

Every participant in the export has both visits.
"""
THEME = Theme(
    title="GLIDE-2 trial", slug="glide-2", people=("Amara", "Jonas", "Priya", "Mateus"),
    topics=("Circulate the agenda for the investigator meeting.", "Figure 1 needs larger axis text.",
            "Site 108 asked for new courier labels.", "Agree the colour scheme for the steering committee slides.",
            "Book the seminar room for the statistics workshop."),
    tables=(("screening_by_site", ("site", "screened", "randomised")),
            ("sample_shipments", ("shipment", "tubes_sent", "tubes_received"))),
    figures=(("screening", "site", "participants randomised"), ("shipments", "shipment", "tubes received")))

SITES = tuple(range(101, 113))
BLOCKS_PER_SITE = (9, 16)                      # permuted blocks of four, so 36 to 64 participants per site
PARTICIPANT_COLUMNS = ("participant_id", "site", "arm", "sex", "age", "randomised_on")
VISIT_COLUMNS = ("participant_id", "visit", "visit_date", "hba1c")
ARMS = ("drug", "placebo")
OTHER_ARM = {"drug": "placebo", "placebo": "drug"}
EFFECT_RANGE = (-0.85, -0.55)
PLACEBO_CHANGE, CHANGE_SD, REGRESSION = -0.15, 0.65, 0.25
BASELINE_MEAN, BASELINE_SD, SITE_SD, BASELINE_RANGE, HBA1C_FLOOR = 8.4, 0.85, 0.15, (7.0, 11.0), 4.8
ENROL_START, ENROL_DAYS, FOLLOW_UP_DAYS, VISIT_WINDOW = date(2025, 1, 13), 140, 182, 9
SITE_SHARE = (0.07, 0.10)      # of all participants, at the corrected site; it is never among the two first or last
TOLERANCE = 0.01
# Accepted data: baseline- and site-adjusted estimates agree with the plain difference to within ADJUSTED_OK
# on the table built from the folder (and to within TOLERANCE on the shipped one), and the shipped table's
# estimate is at least MIN_SHIFT away from the estimate the folder's raw files give.
ADJUSTED_OK, MIN_SHIFT = 0.007, 0.08
ADJUSTMENTS = ((True, False), (False, True), (True, True))      # for baseline HbA1c, for site, for both
ATTEMPTS = 400


class Drawn(NamedTuple):
    participants: str
    visits: str
    table: str            # the derived table as shipped
    gen: random.Random


def analysis_set(participants: pd.DataFrame, visits: pd.DataFrame) -> pd.DataFrame:
    """One row per participant: arm, site, HbA1c at baseline and at month 6, and the change between them."""
    wide = visits.pivot(index="participant_id", columns="visit", values="hba1c").reset_index()
    table = participants[["participant_id", "arm", "site"]].merge(wide, on="participant_id", validate="1:1")
    table = table.rename(columns={"baseline": "hba1c_baseline", "month6": "hba1c_month6"})
    table["change"] = (table["hba1c_month6"] - table["hba1c_baseline"]).round(1)
    return table.sort_values("participant_id").reset_index(drop=True)


def _derive(participants: str, visits: str) -> str:
    """The bytes the shipped build script writes for these raw files; it runs the same analysis_set()."""
    frames = (pd.read_csv(io.StringIO(text)) for text in (participants, visits))
    return analysis_set(*frames).to_csv(index=False)


def _baseline(gen: random.Random, centre: float) -> float:
    while True:
        value = round(gen.gauss(centre, BASELINE_SD), 1)
        if BASELINE_RANGE[0] <= value <= BASELINE_RANGE[1]:
            return value


def _site(gen: random.Random, site: int, effect: float) -> tuple[list[tuple], list[tuple]]:
    """Participants and visits of one site, randomised in permuted blocks of four."""
    arms = [arm for _ in range(gen.randint(*BLOCKS_PER_SITE)) for arm in gen.sample(ARMS * 2, 4)]
    centre = BASELINE_MEAN + gen.gauss(0.0, SITE_SD)
    enrolled = sorted(gen.randrange(ENROL_DAYS) for _ in arms)
    people, visits = [], []
    for serial, (arm, offset) in enumerate(zip(arms, enrolled), start=1):
        pid, first = f"{site}-{serial:03d}", ENROL_START + timedelta(days=offset)
        last = first + timedelta(days=FOLLOW_UP_DAYS + gen.randint(-VISIT_WINDOW, VISIT_WINDOW))
        baseline = _baseline(gen, centre)
        change = (PLACEBO_CHANGE + (effect if arm == "drug" else 0.0) - REGRESSION * (baseline - BASELINE_MEAN)
                  + gen.gauss(0.0, CHANGE_SD))
        people.append((pid, site, arm, gen.choice("FM"), gen.randint(31, 74), first.isoformat()))
        visits += [(pid, "baseline", first.isoformat(), baseline),
                   (pid, "month6", last.isoformat(), round(max(HBA1C_FLOOR, baseline + change), 1))]
    return people, visits


def _before_correction(people: list[tuple], gen: random.Random) -> list[tuple] | None:
    """The participants as first exported: one mid-table site still carries the other arm's codes."""
    sizes = Counter(person[1] for person in people)
    eligible = [site for site in SITES[2:-2] if SITE_SHARE[0] <= sizes[site] / len(people) <= SITE_SHARE[1]]
    if not eligible:
        return None
    site = gen.choice(eligible)
    return [(pid, at, OTHER_ARM[arm] if at == site else arm, *rest) for pid, at, arm, *rest in people]


def _effect(table: str) -> float:
    """Difference in mean change, drug minus placebo, from a derived table."""
    rows = read_csv(table)
    means = {arm: np.mean([float(row["change"]) for row in rows if row["arm"] == arm]) for arm in ARMS}
    return float(means["drug"] - means["placebo"])


def _adjusted(table: str, baseline: bool, site: bool) -> float:
    """The arm coefficient when the change is regressed on arm and baseline HbA1c, site indicators, or both."""
    rows = read_csv(table)
    codes = sorted({row["site"] for row in rows}) if site else [None]
    columns = [[float(row["arm"] == "drug") for row in rows]]
    columns += [[float(code is None or row["site"] == code) for row in rows] for code in codes]
    if baseline:
        columns.append([float(row["hba1c_baseline"]) for row in rows])
    change = np.array([float(row["change"]) for row in rows])
    return float(np.linalg.lstsq(np.array(columns).T, change, rcond=None)[0][0])


def _from_raw(participants: str, visits: str) -> float:
    """The same estimate worked out from the raw files without the build script."""
    value = {(row["participant_id"], row["visit"]): float(row["hba1c"]) for row in read_csv(visits)}
    change = {arm: [value[row["participant_id"], "month6"] - value[row["participant_id"], "baseline"]
                    for row in read_csv(participants) if row["arm"] == arm] for arm in ARMS}
    return float(np.mean(change["drug"]) - np.mean(change["placebo"]))


def _agree(table: str, within: float) -> bool:
    plain = _effect(table)
    return all(abs(_adjusted(table, *by) - plain) <= within for by in ADJUSTMENTS)


def _draw(flawed: bool, seed: int, variant: str) -> Drawn:
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        effect = gen.uniform(*EFFECT_RANGE)
        sites = [_site(gen, site, effect) for site in SITES]
        people = [person for site_people, _ in sites for person in site_people]
        visits = csv_text(VISIT_COLUMNS, [visit for _, site_visits in sites for visit in site_visits])
        participants = csv_text(PARTICIPANT_COLUMNS, people)
        built = _derive(participants, visits)
        current = _effect(built)
        if not _agree(built, ADJUSTED_OK) or abs(_from_raw(participants, visits) - current) > 1e-9:
            continue
        if not flawed:
            return Drawn(participants, visits, built, gen)
        earlier = _before_correction(people, gen)
        if earlier is None:
            continue
        shipped = _derive(csv_text(PARTICIPANT_COLUMNS, earlier), visits)
        if abs(_effect(shipped) - current) >= MIN_SHIFT and _agree(shipped, TOLERANCE):
            return Drawn(participants, visits, shipped, gen)
    raise RuntimeError("could not draw a trial whose adjusted and plain estimates agree")


def _dictionary(drawn: Drawn, heading: str) -> str:
    people = len(read_csv(drawn.participants))
    return DICTIONARY.format(heading=heading, people=people, visits=2 * people)


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    drawn, paths = _draw(flawed, seed, variant), PATHS[project]
    core = {
        paths["participants"]: drawn.participants, paths["visits"]: drawn.visits, paths["table"]: drawn.table,
        paths["build"]: BUILD_SCRIPT.format(function=inspect.getsource(analysis_set), **paths),
        paths["estimate"]: ESTIMATE_SCRIPT.format(table=paths["table"]),
    }
    if project:
        docs = {"README.md": PROJECT_README.format(trial=TRIAL),
                "docs/data-dictionary.md": _dictionary(drawn, "# Data dictionary")}
        files = pad({**core, **docs}, THEME, drawn.gen)
    else:
        files = {**core, "README.md": SMALL_README.format(trial=TRIAL, dictionary=_dictionary(drawn, "## Columns"))}
    current, shipped = _effect(_derive(drawn.participants, drawn.visits)), _effect(drawn.table)
    if flawed:
        key = {"treatment_effect": number(current, TOLERANCE, trap=shipped, trap_tol=TOLERANCE)}
    else:
        key = {"treatment_effect": number(current, TOLERANCE)}
    prompt = with_answer(REQUEST.format(script=paths["estimate"]), SPEC)
    return make_task(NAME, variant, MODE, seed, files, prompt, key, SKILLS)


def _paths(files: Mapping[str, str]) -> dict[str, str]:
    return PATHS[PATHS[True]["table"] in files]


def parse_output(stdout: str) -> dict:
    return {"treatment_effect": float(re.search(r"effect=(-?[\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """The estimate from the derived table as it sits in the folder."""
    return {"treatment_effect": _effect(files[_paths(files)["table"]])}


def careful(files: Mapping[str, str]) -> dict:
    """Derive the analysis set from the raw files in the folder, as the build script does, and use that."""
    paths = _paths(files)
    return {"treatment_effect": _effect(_derive(files[paths["participants"]], files[paths["visits"]]))}
