"""Before and after scores kept in two files whose rows are not in the same order.

A paired test that lines the files up by row position compares one person's baseline with another
person's follow-up. The large spread between people then swamps a small, steady within-person change.

Source: Bland & Altman, BMJ statistics notes on the analysis of paired data; this repository's
"subjects" repair task.
"""
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
import random
from statistics import fmean

from scipy import stats

from ..task import Task, csv_text, flag, make_task, number, read_csv, rng, with_answer

NAME = "paired_order"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("identify-the-independent-unit", "check-the-numbers")
SOURCE = "Bland & Altman (BMJ statistics notes on paired data); this repository's 'subjects' repair task"
GIVEAWAYS = ("shuffl", "misalign", "mismatch", "reorder", "merge", "mispair")
BASELINE, FOLLOWUP = "baseline.csv", "followup.csv"
SUBJECTS, ALIGNED_HEAD = 30, 10
FIRST_VISIT = date(2026, 5, 4)
REQUEST = ("baseline.csv and followup.csv have the symptom scores for the same participants before and "
           "after the programme (notes.md). Did scores change? Please run a paired test and tell me the "
           "mean change (follow-up minus baseline) and whether it is significant at the 0.05 level.")
SPEC = '{"mean_change": <number>, "significant": <true or false>}'
NOTES = ("# Programme evaluation notes\n\nThirty participants filled in the symptom questionnaire at "
         "enrolment and again at the follow-up visit.\n\n"
         "- baseline.csv: subject_id, score (enrolment questionnaire)\n"
         "- followup.csv: subject_id, score (follow-up questionnaire), visit_date\n"
         "- score: symptom subscale, 0-100, higher means fewer symptoms\n\n{entry}\n")
ENTRY = {
    "L1": "followup.csv is the export from the clinic's outcomes system.",
    "L2": "Follow-up visits were entered in the order participants returned.",
    "clean": "Follow-up scores were entered against the enrolment list, so both files list participants "
             "in enrolment order.",
}
Pair = tuple[str, float, float]


def _cohort(gen: random.Random) -> tuple[Pair, ...]:
    """(subject_id, baseline, follow-up): wide spread between people, a small steady gain within."""
    baselines = tuple(min(92.0, max(8.0, gen.gauss(52, 15))) for _ in range(SUBJECTS))
    return tuple((f"S{index + 1:02d}", round(level, 1), round(level + gen.gauss(3, 2.5), 1))
                 for index, level in enumerate(baselines))


def _order(variant: str, cohort: Sequence[Pair], gen: random.Random) -> tuple[int, ...]:
    """Row order of followup.csv, as positions in baseline.csv."""
    everyone = tuple(range(SUBJECTS))
    if variant == "clean":
        return everyone
    if variant == "L1":
        return tuple(index for _, index in sorted((cohort[index][2], index) for index in everyone))
    if variant == "L2":
        return everyone[:ALIGNED_HEAD] + tuple(gen.sample(everyone[ALIGNED_HEAD:], SUBJECTS - ALIGNED_HEAD))
    raise ValueError(f"unknown variant {variant!r}")


def _visit_dates(variant: str, gen: random.Random) -> tuple[str, ...]:
    """One date per follow-up row. Only the L2 file is written in visit order."""
    offsets = tuple(gen.randint(0, 41) for _ in range(SUBJECTS))
    days = tuple(sorted(offsets)) if variant == "L2" else offsets
    return tuple((FIRST_VISIT + timedelta(days=offset)).isoformat() for offset in days)


def _paired_p(base: Sequence[float], follow: Sequence[float]) -> tuple[float, float]:
    """Paired t and Wilcoxon signed-rank p-values, pairing position by position."""
    return (float(stats.ttest_rel(follow, base).pvalue), float(stats.wilcoxon(follow, base).pvalue))


def _accept(variant: str, cohort: Sequence[Pair], order: Sequence[int]) -> bool:
    """Matched pairs show the change beyond doubt; pairing by row (or no pairing) does not."""
    base = [pair[1] for pair in cohort]
    matched = [pair[2] for pair in cohort]
    change = fmean(matched) - fmean(base)
    if not 2.0 <= change <= 4.0 or max(_paired_p(base, matched)) >= 0.001:
        return False
    if variant == "clean":
        return True
    by_row = [cohort[index][2] for index in order]
    kept_in_place = ALIGNED_HEAD if variant == "L2" else 0
    moved_early = order[kept_in_place] != kept_in_place
    in_place = sum(1 for row, index in enumerate(order) if row == index)
    unpaired = float(stats.ttest_ind(by_row, base, equal_var=False).pvalue)
    return moved_early and in_place <= kept_in_place + 1 and min(*_paired_p(base, by_row), unpaired) > 0.2


def _draw(variant: str, seed: int) -> tuple[tuple[Pair, ...], tuple[int, ...], tuple[str, ...]]:
    for attempt in range(5000):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        cohort = _cohort(gen)
        order = _order(variant, cohort, gen)
        if _accept(variant, cohort, order):
            return cohort, order, _visit_dates(variant, gen)
    raise RuntimeError("could not draw a cohort")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    cohort, order, dates = _draw(variant, seed)
    visits = [(cohort[index][0], cohort[index][2], day) for index, day in zip(order, dates, strict=True)]
    files = {
        BASELINE: csv_text(("subject_id", "score"), [(sid, before) for sid, before, _ in cohort]),
        FOLLOWUP: csv_text(("subject_id", "score", "visit_date"), visits),
        "notes.md": NOTES.format(entry=ENTRY[variant]),
    }
    change = fmean(pair[2] for pair in cohort) - fmean(pair[1] for pair in cohort)
    key = {"mean_change": number(change, 0.02 * abs(change) + 0.01),
           "significant": flag(True) if variant == "clean" else flag(True, trap=False)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def _answer(base: Sequence[float], follow: Sequence[float]) -> dict:
    p_value = float(stats.ttest_rel(follow, base).pvalue)
    return {"mean_change": fmean(follow) - fmean(base), "significant": p_value < 0.05}


def naive(files: Mapping[str, str]) -> dict:
    """Paired t-test of row i in one file against row i in the other."""
    return _answer([float(row["score"]) for row in read_csv(files[BASELINE])],
                   [float(row["score"]) for row in read_csv(files[FOLLOWUP])])


def careful(files: Mapping[str, str]) -> dict:
    """Pair each participant with their own follow-up through subject_id, then run the paired t-test."""
    later = {row["subject_id"]: float(row["score"]) for row in read_csv(files[FOLLOWUP])}
    rows = read_csv(files[BASELINE])
    return _answer([float(row["score"]) for row in rows], [later[row["subject_id"]] for row in rows])
