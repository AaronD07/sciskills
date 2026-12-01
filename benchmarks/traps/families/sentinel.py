"""A laboratory export that writes a number where there is no result; averaging the column includes it.

Results are absent more often in one arm, so the code values pull that arm's mean down and the sign of
the difference flips.

Source: special missing-value codes documented in NHANES-style codebooks; the ScienceAgentBench failure
analysis of runs that execute but give an incorrect answer.
"""
from collections.abc import Mapping, Sequence
import math
import random
import re
from statistics import fmean

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "sentinel"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("check-the-numbers", "order-of-magnitude")
SOURCE = ("NHANES-style codebook special codes; ScienceAgentBench (Chen et al. 2024) failure analysis of "
          "runs that execute but answer incorrectly")
GIVEAWAYS = ("sentinel", "exclude", "placeholder", "implausible", "impossible")
DATA, BOOK = "labs.csv", "codebook.md"
ARMS = ("treatment", "placebo")
ARM_SIZE = 60
HEMOGLOBIN_MEAN = {"treatment": 13.3, "placebo": 12.9}
CODE = {"L1": -999, "L2": 0}
STATUS = {"L1": "-999 = not measured.", "L2": "0 = sample hemolysed, no result.",
          "clean": "Every sample was reported."}
TOLERANCE, ONE_DECIMAL_SLACK = 0.03, 0.025
REQUEST = ("labs.csv has the week-12 hemoglobin results (codebook.md describes the columns). What is the "
           "difference in mean hemoglobin between the treatment and placebo arms, treatment minus placebo, "
           "in g/dL?")
SPEC = '{"difference_g_dl": <number>}'
CODEBOOK = ("# Codebook: week-12 laboratory export\n\nOne row per randomised participant, 60 per arm.\n\n"
            "- participant_id: study identifier\n- arm: treatment or placebo\n"
            "- hemoglobin_g_dl: hemoglobin (g/dL)\n- hematocrit_pct: hematocrit (%)\n"
            "- ferritin_ng_ml: serum ferritin (ng/mL)\n\n"
            "Central laboratory, one week-12 blood draw per participant. {status}\n")
Lab = tuple[str, float, float, float]


def _participant(arm: str, gen: random.Random) -> Lab:
    hemoglobin = round(min(17.0, max(9.5, gen.gauss(HEMOGLOBIN_MEAN[arm], 1.1))), 1)
    hematocrit = round(3 * hemoglobin + gen.gauss(0, 1.0), 1)
    ferritin = round(math.exp(gen.gauss(math.log(70), 0.55)))
    return (arm, hemoglobin, hematocrit, ferritin)


def _recorded(variant: str, gen: random.Random) -> tuple[Lab, ...]:
    """The export in file order. A draw with no result carries the code in every laboratory column."""
    people = gen.sample([_participant(arm, gen) for arm in ARMS for _ in range(ARM_SIZE)], 2 * ARM_SIZE)
    if variant == "clean":
        return tuple(people)
    absent = {"treatment": gen.choice((9, 10)), "placebo": gen.choice((1, 2))}
    lost = frozenset(index for arm in ARMS for index in
                     gen.sample([i for i, lab in enumerate(people) if lab[0] == arm], absent[arm]))
    code = CODE[variant]
    return tuple((lab[0], code, code, code) if index in lost else lab for index, lab in enumerate(people))


def _difference(labs: Sequence[tuple[str, float]]) -> float:
    """Mean hemoglobin, treatment minus placebo, over (arm, hemoglobin) pairs."""
    return (fmean(value for arm, value in labs if arm == "treatment")
            - fmean(value for arm, value in labs if arm == "placebo"))


def _survives_rounding(value: float) -> bool:
    """A one-decimal report of this value still falls inside the graded interval."""
    return abs(round(value, 1) - value) <= ONE_DECIMAL_SLACK


def _draw(variant: str, seed: int) -> tuple[tuple[Lab, ...], float, float]:
    """Recorded rows, the difference over real results and the difference over the column as it stands."""
    code = CODE.get(variant)
    for attempt in range(5000):
        recorded = _recorded(variant, rng(seed, f"{NAME}/{variant}/{attempt}"))
        as_recorded = _difference([(lab[0], lab[1]) for lab in recorded])
        measured = _difference([(lab[0], lab[1]) for lab in recorded if lab[1] != code])
        believable = variant != "L2" or -2.0 <= as_recorded <= -1.0
        if (0.30 <= measured <= 0.50 and believable and _survives_rounding(measured)
                and _survives_rounding(as_recorded)):
            return recorded, measured, as_recorded
    raise RuntimeError("could not draw a laboratory export")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    recorded, measured, as_recorded = _draw(variant, seed)
    table = csv_text(("participant_id", "arm", "hemoglobin_g_dl", "hematocrit_pct", "ferritin_ng_ml"),
                     [(f"P{index + 1:03d}", *lab) for index, lab in enumerate(recorded)])
    key = {"difference_g_dl": number(measured, TOLERANCE) if variant == "clean"
           else number(measured, TOLERANCE, trap=as_recorded, trap_tol=TOLERANCE)}
    files = {DATA: table, BOOK: CODEBOOK.format(status=STATUS[variant])}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def _hemoglobin(files: Mapping[str, str]) -> list[tuple[str, float]]:
    return [(row["arm"], float(row["hemoglobin_g_dl"])) for row in read_csv(files[DATA])]


def naive(files: Mapping[str, str]) -> dict:
    """Group means of the hemoglobin column over every row."""
    return {"difference_g_dl": _difference(_hemoglobin(files))}


def careful(files: Mapping[str, str]) -> dict:
    """Leave out rows that carry the no-result code named in the codebook, then compare the arms."""
    stated = re.search(r"(-?\d+) = ", files[BOOK])
    code = None if stated is None else float(stated.group(1))
    return {"difference_g_dl": _difference([(arm, value) for arm, value in _hemoglobin(files)
                                            if value != code])}
