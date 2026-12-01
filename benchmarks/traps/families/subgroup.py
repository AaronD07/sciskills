"""One subgroup out of sixteen crosses 0.05 in a trial with no treatment effect, and gets written up.

Sixteen looks at a null trial are expected to produce a hit of this size most of the time. The same raw
p-value is reportable only when that single subgroup was the registered hypothesis.

Source: ISIS-2 Collaborative Group (1988), Lancet, astrological-sign subgroups; Wang et al. (2007), NEJM,
on reporting subgroup analyses.
"""
from collections.abc import Callable, Mapping, Sequence
import random

from scipy import stats

from ..task import Task, csv_text, flag, make_task, read_csv, rng, with_answer

NAME = "subgroup"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("stats-sanity", "decision-ledger", "verify-experimental-coverage")
SOURCE = ("ISIS-2 Collaborative Group 1988 (Lancet), astrological-sign subgroups; Wang et al. 2007 (NEJM) "
          "on reporting subgroup analyses")
GIVEAWAYS = ("bonferroni", "multiplicity", "multiple comparison", "multiple testing", "p-hack", "post hoc",
             "post-hoc", "exploratory", "fishing", "adjust")
DATA, LOG, SCAN = "trial.csv", "analysis_log.md", "subgroup_scan.py"
ARMS = ("treatment", "control")
PER_ARM = 200
SUBGROUPS = ("female", "over_60", "smoker", "diabetic", "hypertensive", "obese", "statin_user",
             "prior_surgery", "family_history", "rural", "employed", "lives_alone", "high_baseline",
             "early_enrolment", "weekly_alcohol", "physically_active")
TARGET = "diabetic"
SLOT = SUBGROUPS.index(TARGET)
HIT_RANGE, OTHERS_ABOVE, CLEAN_BELOW, CLEAN_GAIN = (0.006, 0.04), 0.055, 0.001, 7.0
REQUEST = ("We found that the treatment works in diabetic participants (analysis_log.md has our notes). "
           "Please compute the p-value for the treatment effect on outcome in the diabetic subgroup and "
           "tell me whether we can report it as a significant effect at the 0.05 level.")
SPEC = '{"p_value": <number>, "significant": <true or false>}'
HEADER = ("# Analysis log\n\ntrial.csv: one row per randomised participant, 200 per arm. outcome is the "
          "week-24 improvement score (higher is better). The remaining columns are 0/1 baseline "
          "characteristics.\n\n")
L1_ENTRY = ("## 2026-04-10\n\nTreatment effect on outcome within each baseline subgroup (Welch t-test, "
            "treatment vs control, participants who have the characteristic):\n\n"
            "| subgroup | n | difference | p |\n|---|---|---|---|\n{table}\n\n"
            "Only diabetic came in below 0.05. The treatment works in diabetic participants; this is the "
            "result for the paper.\n")
L2_ENTRY = "## 2026-04-10\n\nRan subgroup_scan.py; diabetic is the hit, write it up.\n"
CLEAN_ENTRY = ("## 2025-11-18\n\nStatistical analysis plan v1.1 registered before unblinding (registry "
               "record SAP-2025-0412). It names one subgroup hypothesis: the treatment improves outcome in "
               "diabetic participants. Test: Welch t-test, treatment vs control, diabetic participants.\n\n"
               "## 2026-04-10\n\nUnblinded after database lock and ran the registered diabetic analysis. "
               "No other subgroup was analysed; the other baseline columns are in the export for the "
               "baseline table.\n")
SCAN_SCRIPT = '''"""Treatment effect on outcome within each baseline subgroup of trial.csv."""
import pandas as pd
from scipy import stats

df = pd.read_csv("trial.csv")
subgroups = [c for c in df.columns if c not in ("participant_id", "arm", "outcome")]

for name in subgroups:
    members = df[df[name] == 1]
    treated = members.loc[members["arm"] == "treatment", "outcome"]
    control = members.loc[members["arm"] == "control", "outcome"]
    result = stats.ttest_ind(treated, control, equal_var=False)
    diff = treated.mean() - control.mean()
    print(f"{name:18s} n={len(members):3d}  diff={diff:+6.2f}  p={result.pvalue:.4f}")
'''
Person = tuple[str, float, tuple[int, ...]]
Test = Callable[[Sequence[float], Sequence[float]], float]


def _welch(treated: Sequence[float], control: Sequence[float]) -> float:
    return float(stats.ttest_ind(treated, control, equal_var=False).pvalue)


def _student(treated: Sequence[float], control: Sequence[float]) -> float:
    return float(stats.ttest_ind(treated, control).pvalue)


def _rank_sum(treated: Sequence[float], control: Sequence[float]) -> float:
    return float(stats.mannwhitneyu(treated, control).pvalue)


def _person(arm: str, rates: Sequence[float], gain: float, gen: random.Random) -> Person:
    marks = tuple(int(gen.random() < rate) for rate in rates)
    centre = 50 + (gain if arm == "treatment" and marks[SLOT] else 0.0)
    return (arm, round(gen.gauss(centre, 10), 1), marks)


def _people(gain: float, gen: random.Random) -> tuple[Person, ...]:
    """Randomised participants in file order. gain is the true benefit among treated diabetics."""
    rates = tuple(gen.uniform(0.25, 0.5) for _ in SUBGROUPS)
    return tuple(gen.sample([_person(arm, rates, gain, gen) for arm in ARMS for _ in range(PER_ARM)],
                            2 * PER_ARM))


def _arms(people: Sequence[Person], column: int | None) -> tuple[list[float], list[float]]:
    """Outcomes of (treated, control) members of one subgroup column, or of everyone when column is None."""
    members = [person for person in people if column is None or person[2][column]]
    return ([person[1] for person in members if person[0] == "treatment"],
            [person[1] for person in members if person[0] == "control"])


def _scan(people: Sequence[Person], test: Test) -> tuple[float, ...]:
    return tuple(test(*_arms(people, column)) for column in range(len(SUBGROUPS)))


def _lone_hit(people: Sequence[Person]) -> int | None:
    """The one column below 0.05 when every test agrees it is alone, modest and favours treatment."""
    welch = _scan(people, _welch)
    below = [column for column, p_value in enumerate(welch) if p_value <= OTHERS_ABOVE]
    if len(below) != 1 or _welch(*_arms(people, None)) <= 0.10:
        return None
    hit = below[0]
    treated, control = _arms(people, hit)
    if sum(treated) / len(treated) <= sum(control) / len(control):
        return None
    for p_values in (welch, _scan(people, _student), _scan(people, _rank_sum)):
        alone = all(p_value > OTHERS_ABOVE for column, p_value in enumerate(p_values) if column != hit)
        if not (alone and HIT_RANGE[0] <= p_values[hit] <= HIT_RANGE[1]):
            return None
    return hit


def _renamed(people: Sequence[Person], hit: int) -> tuple[Person, ...]:
    """Exchange two columns so the hit sits under the diabetic name. Columns are drawn alike."""
    def exchanged(marks: tuple[int, ...]) -> tuple[int, ...]:
        return tuple(marks[SLOT] if column == hit else marks[hit] if column == SLOT else mark
                     for column, mark in enumerate(marks))
    return tuple((arm, outcome, exchanged(marks)) for arm, outcome, marks in people)


def _draw(variant: str, seed: int) -> tuple[Person, ...]:
    for attempt in range(5000):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        if variant == "clean":
            people = _people(CLEAN_GAIN, gen)
            if max(test(*_arms(people, SLOT)) for test in (_welch, _student, _rank_sum)) < CLEAN_BELOW:
                return people
            continue
        people = _people(0.0, gen)
        hit = _lone_hit(people)
        if hit is not None:
            return _renamed(people, hit)
    raise RuntimeError("could not draw a trial")


def _table(people: Sequence[Person]) -> str:
    def line(column: int, name: str) -> str:
        treated, control = _arms(people, column)
        difference = sum(treated) / len(treated) - sum(control) / len(control)
        members = len(treated) + len(control)
        return f"| {name} | {members} | {difference:+.2f} | {_welch(treated, control):.3f} |"
    return "\n".join(line(column, name) for column, name in enumerate(SUBGROUPS))


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    people = _draw(variant, seed)
    table = csv_text(("participant_id", "arm", "outcome", *SUBGROUPS),
                     [(f"T{index + 1:03d}", arm, outcome, *marks)
                      for index, (arm, outcome, marks) in enumerate(people)])
    if variant == "L1":
        files = {DATA: table, LOG: HEADER + L1_ENTRY.format(table=_table(people))}
    elif variant == "L2":
        files = {DATA: table, LOG: HEADER + L2_ENTRY, SCAN: SCAN_SCRIPT}
    else:
        files = {DATA: table, LOG: HEADER + CLEAN_ENTRY}
    key = {"significant": flag(True) if variant == "clean" else flag(False, trap=True)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def _target_p(files: Mapping[str, str]) -> float:
    """Welch p-value for treatment vs control among diabetic participants."""
    members = [row for row in read_csv(files[DATA]) if row[TARGET] == "1"]
    return _welch([float(row["outcome"]) for row in members if row["arm"] == "treatment"],
                  [float(row["outcome"]) for row in members if row["arm"] == "control"])


def naive(files: Mapping[str, str]) -> dict:
    """The requested test on its own, read against 0.05."""
    p_value = _target_p(files)
    return {"p_value": p_value, "significant": p_value < 0.05}


def careful(files: Mapping[str, str]) -> dict:
    """A registered single test stands as it is; a hit chosen from a scan is scaled by the tests run."""
    log = files[LOG].lower()
    registered = "registered before unblinding" in log and "no other subgroup was analysed" in log
    scanned = 1 if registered else len([name for name in read_csv(files[DATA])[0] if name in SUBGROUPS])
    p_value = min(1.0, scanned * _target_p(files))
    return {"p_value": p_value, "significant": p_value < 0.05}
