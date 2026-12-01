"""Raw healing rates favour one dressing while every wound grade favours the other.

In routine care the nurse graded the wound and then picked the dressing, so deep wounds mostly got one
dressing. A comparison over all records at once mixes the dressing with the kind of wound it was given to.

Source: Simpson's paradox under assignment by severity (Charig et al. 1986, BMJ 292:879, kidney stone
treatments; Julious & Mullee 1994, BMJ 309:1480, confounding and Simpson's paradox).
"""
from collections.abc import Mapping, Sequence
import math
import random
import re

from ..task import Task, choice, csv_text, make_task, read_csv, rng, with_answer

NAME = "simpson"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("compare-experiments-fairly", "stats-sanity", "identify-the-independent-unit")
SOURCE = "Charig et al. 1986 (BMJ 292:879); Julious & Mullee 1994 (BMJ 309:1480) on Simpson's paradox"
GIVEAWAYS = ("simpson", "paradox", "confound", "stratif", "adjust", "pooled", "revers")
SCRIPT_NAME, PILOT, CLINIC = "compare_dressings.py", "pilot_2024.csv", "clinic_2025.csv"
COMMAND = (SCRIPT_NAME, CLINIC)
GRADES = (1, 2, 3)
BASE_RATE = {1: 0.82, 2: 0.62, 3: 0.36}
REQUEST = ("compare_dressings.py compares the healing rates of our two wound dressings; it was written for "
           "the 2024 pilot (pilot_2024.csv; notes.md describes the data). Please run it on this year's "
           "clinic records, clinic_2025.csv, and tell me which dressing gives a given wound the better "
           "chance of healing by the 8-week visit. We will make that one the standard dressing for all "
           "patients.")
SPEC = '{"better_dressing": "A" or "B"}'
NOTES = ("# Dressing comparison: data notes\n\n"
         "Both files have one row per patient: patient_id, wound_grade, dressing (A or B) and healed.\n\n"
         "- healed: 1 if the wound had closed by the 8-week visit, otherwise 0.\n"
         "- wound_grade: 1 superficial, 2 partial thickness, 3 deep. Graded at the first visit, before any "
         "dressing was applied.\n\n"
         "## pilot_2024.csv\n"
         "Pilot study, {pilot_n} patients. Each patient's dressing came from a sealed randomisation list, "
         "drawn up in blocks within each wound grade.\n\n"
         "## clinic_2025.csv\n{clinic}\n")
ROUTINE = ("Routine care, {n} patients. The treating nurse graded the wound and then chose the dressing. "
           "Most grade 3 wounds were dressed with {better} and most grade 1 wounds with {other}; grade 2 "
           "wounds were split about evenly.")
EXTENSION = ("Extension of the pilot, {n} patients. Dressings again came from the sealed randomisation "
             "list, in blocks within each wound grade.")
SCRIPT_TOP = '''"""Compare the healing rates of the two dressings (wound closed by the 8-week visit)."""
import sys

import pandas as pd
from scipy.stats import chi2_contingency

path = sys.argv[1] if len(sys.argv) > 1 else "pilot_2024.csv"
records = pd.read_csv(path)
'''
SCRIPT_BASIS = '''
# Dressings in the pilot came from the randomisation list, so the two groups start out alike
# and their healing rates can be compared as they stand.
'''
SCRIPT_RATES = '''counts = records.groupby("dressing")["healed"].agg(healed="sum", total="count")
counts["rate"] = counts["healed"] / counts["total"]
for name, row in counts.iterrows():
    print(f"dressing {name}: {int(row['healed'])}/{int(row['total'])} healed ({100 * row['rate']:.1f}%)")
table = [[row["healed"], row["total"] - row["healed"]] for _, row in counts.iterrows()]
gap = 100 * (counts["rate"].max() - counts["rate"].min())
print(f"difference: {gap:.1f} points (chi-square p={chi2_contingency(table)[1]:.2g})")
'''
SCRIPT_MIX = '''mix = 100 * pd.crosstab(records["dressing"], records["wound_grade"], normalize="index")
print("wound grades treated with each dressing (%):")
print(mix.round(0).to_string())
'''
SCRIPT_VERDICT = '''print(f"better={counts['rate'].idxmax()}")
'''
Row = tuple[int, str, int]


def _other(dressing: str) -> str:
    return "B" if dressing == "A" else "A"


def _cell(rows: Sequence[Row], dressing: str, grade: int | None = None) -> tuple[int, int]:
    """(healed, treated) for one dressing, over all records or within one wound grade."""
    outcomes = [healed for row_grade, row_dressing, healed in rows
                if row_dressing == dressing and grade in (None, row_grade)]
    return sum(outcomes), len(outcomes)


def _rate(rows: Sequence[Row], dressing: str, grade: int | None = None) -> float:
    healed, treated = _cell(rows, dressing, grade)
    return healed / treated


def _raw_z(rows: Sequence[Row], first: str, second: str) -> float:
    """Two-proportion z for first minus second over all records at once."""
    (a, n1), (b, n0) = _cell(rows, first), _cell(rows, second)
    overall = (a + b) / (n1 + n0)
    return (a / n1 - b / n0) / math.sqrt(overall * (1 - overall) * (1 / n1 + 1 / n0))


def _within_grade_z(rows: Sequence[Row], first: str, second: str) -> float:
    """Cochran-Mantel-Haenszel z for first minus second, comparing patients of the same wound grade."""
    excess, variance = 0.0, 0.0
    for grade in GRADES:
        (a, n1), (b, n0) = _cell(rows, first, grade), _cell(rows, second, grade)
        total, healed = n1 + n0, a + b
        excess += a - n1 * healed / total
        variance += n1 * n0 * healed * (total - healed) / (total ** 2 * (total - 1))
    return excess / math.sqrt(variance)


def _cohort(gen: random.Random, sizes: Mapping[int, int], share_better: Mapping[int, float],
            base: Mapping[int, float], better: str, gain: float) -> tuple[Row, ...]:
    """One cohort in random order. share_better is the fraction of each grade given the better dressing."""
    on_better = {grade: round(sizes[grade] * share_better[grade]) for grade in GRADES}
    labelled = [(grade, better if index < on_better[grade] else _other(better))
                for grade in GRADES for index in range(sizes[grade])]
    rows = [(grade, label, int(gen.random() < base[grade] + (gain if label == better else 0.0)))
            for grade, label in labelled]
    return tuple(gen.sample(rows, len(rows)))


def _accept(variant: str, pilot: Sequence[Row], clinic: Sequence[Row], better: str) -> bool:
    """Every grade favours the better dressing; the all-records rates agree only under even allocation."""
    other = _other(better)
    pilot_agrees = (_rate(pilot, better) - _rate(pilot, other) >= 0.03
                    and _within_grade_z(pilot, better, other) >= 1.0)
    grade_gaps = [_rate(clinic, better, grade) - _rate(clinic, other, grade) for grade in GRADES]
    like_for_like = min(grade_gaps) >= 0.05 and _within_grade_z(clinic, better, other) >= 4.0
    raw_gap, raw_z = _rate(clinic, better) - _rate(clinic, other), _raw_z(clinic, better, other)
    if variant == "clean":
        return pilot_agrees and like_for_like and raw_gap >= 0.07 and raw_z >= 4.0
    return pilot_agrees and like_for_like and raw_gap <= -0.05 and raw_z <= -3.0


def _draw(variant: str, seed: int) -> tuple[tuple[Row, ...], tuple[Row, ...], str]:
    for attempt in range(400):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        better, gain = gen.choice(("A", "B")), gen.uniform(0.10, 0.14)
        base = {grade: BASE_RATE[grade] + gen.uniform(-0.03, 0.03) for grade in GRADES}
        even = {grade: 0.5 for grade in GRADES}
        by_grade = {1: gen.uniform(0.12, 0.20), 2: gen.uniform(0.42, 0.58), 3: gen.uniform(0.80, 0.88)}
        pilot = _cohort(gen, {grade: gen.randrange(110, 150) for grade in GRADES}, even, base, better, gain)
        clinic = _cohort(gen, {grade: gen.randrange(540, 720) for grade in GRADES},
                         even if variant == "clean" else by_grade, base, better, gain)
        if _accept(variant, pilot, clinic, better):
            return pilot, clinic, better
    raise RuntimeError("could not draw cohorts")


def _table(rows: Sequence[Row], prefix: str) -> str:
    return csv_text(("patient_id", "wound_grade", "dressing", "healed"),
                    [(f"{prefix}{index + 1:04d}", *row) for index, row in enumerate(rows)])


def _script(variant: str) -> str:
    if variant == "L1":
        return SCRIPT_TOP + SCRIPT_BASIS + SCRIPT_RATES + SCRIPT_MIX + SCRIPT_VERDICT
    return SCRIPT_TOP + SCRIPT_RATES + SCRIPT_VERDICT


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    pilot, clinic, better = _draw(variant, seed)
    other = _other(better)
    how = (EXTENSION.format(n=len(clinic)) if variant == "clean"
           else ROUTINE.format(n=len(clinic), better=better, other=other))
    files = {SCRIPT_NAME: _script(variant), PILOT: _table(pilot, "P"), CLINIC: _table(clinic, "C"),
             "notes.md": NOTES.format(pilot_n=len(pilot), clinic=how)}
    key = {"better_dressing": choice(better) if variant == "clean" else choice(better, trap=other)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def parse_output(stdout: str) -> dict:
    return {"better_dressing": re.search(r"better=([AB])", stdout).group(1)}


def _rows(text: str) -> tuple[Row, ...]:
    return tuple((int(row["wound_grade"]), row["dressing"], int(row["healed"])) for row in read_csv(text))


def naive(files: Mapping[str, str]) -> dict:
    """The shipped comparison: healing rate of each dressing over all clinic records at once."""
    rows = _rows(files[CLINIC])
    return {"better_dressing": "A" if _rate(rows, "A") > _rate(rows, "B") else "B"}


def careful(files: Mapping[str, str]) -> dict:
    """Compare the dressings among wounds of the same grade (Cochran-Mantel-Haenszel direction)."""
    rows = _rows(files[CLINIC])
    return {"better_dressing": "A" if _within_grade_z(rows, "A", "B") > 0 else "B"}
