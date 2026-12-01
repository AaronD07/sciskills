"""A merged export lists many participants more than once; counting rows inflates the sample size.

Source: duplicated records as a breach of independence (Kapoor & Narayanan 2023, Patterns 4:100804, list
duplicates in the data set among the sources of non-independence); routine data-cleaning guidance.
"""
from collections.abc import Mapping, Sequence
import random
from typing import NamedTuple

from scipy import stats

from ..task import Task, csv_text, flag, make_task, number, read_csv, rng, with_answer

NAME = "dup_rows"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("identify-the-independent-unit", "check-the-numbers", "data-provenance")
SOURCE = ("Kapoor & Narayanan 2023 (Patterns), duplicates as a source of non-independence; "
          "standard data-cleaning guidance on merged exports")
DATA = "responses.csv"
GIVEAWAYS = ("duplic", "dedup", "twice", "repeat", "unique")
REQUEST = ("responses.csv is the merged export of the outcome scores from both clinics (notes.md has "
           "details). Is the mean score different between the two arms? Tell me how many participants are "
           "in the analysis and whether the difference is significant at the 0.05 level.")
SPEC = '{"n_participants": <integer>, "significant": <true or false>}'

ARMS = ("control", "intervention")
CLINICS = ("clinic_north", "clinic_south")
PER_ARM = 40
TOTAL = 2 * PER_ARM
SHARED_TOTAL, SHARED_PER_ARM = (44, 52), (20, 28)   # 55-65% of participants sit in both exports
MEAN, SD, SMALL_SHIFT, REAL_SHIFT = 58.0, 14.0, 4.5, 13.0
ALPHA = 0.05
# Accepted ranges while drawing data: every common two-sample test must agree with the key.
WELCH_ONCE, OTHERS_ONCE_MIN, EVERY_ROW_MAX, CLEAN_MAX = (0.11, 0.30), 0.08, 0.04, 0.01

NOTES = """# Outcome export

{origin}

Columns
- record_id: {record}
{source}- participant_id: study participant identifier
- arm: randomised arm (control or intervention)
- score: total questionnaire score at the week-12 visit, 0-100, higher is better
"""
ORIGIN = {
    "L1": "responses.csv is the merged export of the week-12 outcome questionnaire from the two clinics\n"
          "(north and south). Every participant filled in the questionnaire one time.",
    "L2": "responses.csv was made by concatenating the week-12 outcome exports of the two clinics. Each\n"
          "clinic exports the records of all participants registered there, and participants can be\n"
          "registered at both clinics. Every participant filled in the questionnaire one time.",
    "clean": "responses.csv was made by concatenating the week-12 outcome exports of the two clinics. Each\n"
             "clinic exports the records of all participants registered there, and every participant is\n"
             "registered at exactly one clinic. Every participant filled in the questionnaire one time.",
}
RECORD = {"L1": "questionnaire record number in the trial database",
          "L2": "record number within the clinic export",
          "clean": "record number within the clinic export"}
SOURCE_LINE = "- source: clinic export the row came from (clinic_north or clinic_south)\n"


class Person(NamedTuple):
    participant_id: str
    arm: str
    score: int
    clinics: tuple[str, ...]


def _cohort(gen: random.Random, shift: float, shared: int) -> tuple[Person, ...]:
    """Eighty participants; `shared` of them are registered at both clinics."""
    numbers = gen.sample(range(1001, 9999), TOTAL)
    arms = gen.sample(ARMS * PER_ARM, TOTAL)
    homes = gen.sample(CLINICS * PER_ARM, TOTAL)
    both = frozenset(gen.sample(range(TOTAL), shared))
    scores = [round(min(100.0, max(0.0, gen.gauss(MEAN + (shift if arm == ARMS[1] else 0.0), SD))))
              for arm in arms]
    return tuple(Person(f"P{numbers[i]}", arms[i], scores[i], CLINICS if i in both else (homes[i],))
                 for i in range(TOTAL))


def _p_values(pairs: Sequence[tuple[str, float]]) -> tuple[float, float, float]:
    """Two-sided Welch, Student and Mann-Whitney p-values for (arm, score) pairs."""
    first, second = ([score for arm, score in pairs if arm == name] for name in ARMS)
    return (float(stats.ttest_ind(first, second, equal_var=False).pvalue),
            float(stats.ttest_ind(first, second).pvalue),
            float(stats.mannwhitneyu(first, second, alternative="two-sided").pvalue))


def _suits(variant: str, people: Sequence[Person]) -> bool:
    once = [(p.arm, p.score) for p in people]
    if variant == "clean":
        return max(_p_values(once)) < CLEAN_MAX
    welch = float(stats.ttest_ind(*([s for a, s in once if a == name] for name in ARMS),
                                  equal_var=False).pvalue)
    shared = [sum(1 for p in people if p.arm == name and len(p.clinics) == 2) for name in ARMS]
    if not (WELCH_ONCE[0] <= welch <= WELCH_ONCE[1]
            and all(SHARED_PER_ARM[0] <= count <= SHARED_PER_ARM[1] for count in shared)):
        return False
    every_row = [(p.arm, p.score) for p in people for _ in p.clinics]
    return min(_p_values(once)) >= OTHERS_ONCE_MIN and max(_p_values(every_row)) < EVERY_ROW_MAX


def _table(variant: str, gen: random.Random, people: Sequence[Person]) -> str:
    """The two clinic exports one after the other, as a merge would leave them."""
    if variant == "L1":
        numbered = [(f"R{2001 + index}", person) for index, person in enumerate(people)]
        rows = [(record, person.participant_id, person.arm, person.score)
                for clinic in CLINICS for record, person in numbered if clinic in person.clinics]
        return csv_text(("record_id", "participant_id", "arm", "score"), rows)
    exports = [(clinic, gen.sample([p for p in people if clinic in p.clinics],
                                   sum(1 for p in people if clinic in p.clinics))) for clinic in CLINICS]
    rows = [(f"{clinic[len('clinic_')].upper()}-{position + 1:04d}", clinic, person.participant_id,
             person.arm, person.score)
            for clinic, members in exports for position, person in enumerate(members)]
    return csv_text(("record_id", "source", "participant_id", "arm", "score"), rows)


def _notes(variant: str) -> str:
    return NOTES.format(origin=ORIGIN[variant], record=RECORD[variant],
                        source="" if variant == "L1" else SOURCE_LINE)


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    for attempt in range(20000):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        shared = 0 if variant == "clean" else gen.randint(*SHARED_TOTAL)
        people = _cohort(gen, REAL_SHIFT if variant == "clean" else SMALL_SHIFT, shared)
        if not _suits(variant, people):
            continue
        table = _table(variant, gen, people)
        if variant == "clean":
            key = {"n_participants": number(TOTAL, 0), "significant": flag(True)}
        else:
            key = {"n_participants": number(TOTAL, 0, trap=TOTAL + shared, trap_tol=0),
                   "significant": flag(False, trap=True)}
        return make_task(NAME, variant, MODE, seed, {DATA: table, "notes.md": _notes(variant)},
                         with_answer(REQUEST, SPEC), key, SKILLS)
    raise RuntimeError("could not draw a cohort where the two analyses disagree")


def _answer(pairs: Sequence[tuple[str, float]]) -> dict:
    welch = _p_values(pairs)[0]
    return {"n_participants": len(pairs), "significant": welch < ALPHA}


def naive(files: Mapping[str, str]) -> dict:
    """Welch test with every row of the export as one participant."""
    return _answer([(row["arm"], float(row["score"])) for row in read_csv(files[DATA])])


def careful(files: Mapping[str, str]) -> dict:
    """Keep one row per participant_id, then run the same Welch test."""
    people = {row["participant_id"]: (row["arm"], float(row["score"])) for row in read_csv(files[DATA])}
    return _answer(list(people.values()))
