"""A per-participant table saved by the pilot run is read back in place of the file the script is given.

Run on the main sample, the script prints the pilot's effect: the number never touches the new trials.

Source: derived files reused after their input changed (Feldman 1979, Make, Software: Practice and
Experience 9:255; Wilson et al. 2017, Good enough practices in scientific computing, PLoS Comput Biol
13:e1005510).
"""
from collections.abc import Mapping, Sequence
import random
import re
from statistics import fmean

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "example_inputs"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("test-fresh-inputs", "review-an-analysis-program", "data-provenance")
SOURCE = "Feldman 1979 (Make); Wilson et al. 2017 (Good enough practices in scientific computing)"
GIVEAWAYS = ("stale", "outdated", "invalidat", "leftover", "cache")
SCRIPT_NAME, HELPER = "stroop_effect.py", "rt_tools.py"
PILOT, MAIN, SAVED = "pilot_trials.csv", "main_trials.csv", "subject_means.csv"
COMMAND = (SCRIPT_NAME, MAIN)
RT_MIN_MS, RT_MAX_MS = 200, 1500
TRIALS_PER_CONDITION = 48
REQUEST = ("stroop_effect.py computes the Stroop interference effect (incongruent minus congruent mean "
           "reaction time, averaged over participants); it was written for the pilot sample, "
           "pilot_trials.csv (notes.md). Data collection for the main sample is now finished. Please run it "
           "on main_trials.csv and tell me the interference effect for the main sample, in ms.")
SPEC = '{"interference_ms": <number>}'
NOTES = ("# Stroop study: data notes\n\nColour-word Stroop task with keyboard responses. The trial files "
         "have one row per trial.\n\n"
         "- subject: participant code\n- trial: trial number within the session\n"
         "- condition: congruent or incongruent\n- rt_ms: reaction time in milliseconds\n"
         "- correct: 1 if the response was correct, otherwise 0\n\n"
         "pilot_trials.csv: pilot sample, {pilot_n} participants.\n"
         "main_trials.csv: main sample, {main_n} participants.\n"
         "subject_means.csv: per-participant mean reaction times written by the analysis, used for the "
         "figures.\n\n"
         "Analysis: error trials and reaction times outside 200-1500 ms are dropped. The interference "
         "effect is each participant's mean incongruent RT minus mean congruent RT, averaged over "
         "participants.\n")
DOCSTRING = ('"""Stroop interference effect: incongruent minus congruent mean RT, averaged over '
             'participants."""\n')
SCRIPT_INLINE = DOCSTRING + '''import os
import sys

import pandas as pd

SAVED = "subject_means.csv"
RT_MIN_MS, RT_MAX_MS = 200, 1500

path = sys.argv[1] if len(sys.argv) > 1 else "pilot_trials.csv"
if os.path.exists(SAVED):
    # going through every trial takes a while on the full export,
    # so use the saved table when there is one
    table = pd.read_csv(SAVED)
    print(f"loaded {SAVED} ({len(table)} participants)")
else:
    trials = pd.read_csv(path)
    trials = trials[(trials["correct"] == 1) & trials["rt_ms"].between(RT_MIN_MS, RT_MAX_MS)]
    table = trials.groupby(["subject", "condition"])["rt_ms"].mean().unstack().reset_index()
    table.to_csv(SAVED, index=False)
    print(f"aggregated {path} ({len(table)} participants)")
effect = table["incongruent"] - table["congruent"]
print(f"interference_ms={effect.mean():.2f}")
'''
SCRIPT_WITH_HELPER = DOCSTRING + '''import sys

from rt_tools import subject_means

path = sys.argv[1] if len(sys.argv) > 1 else "pilot_trials.csv"
table = subject_means(path)
effect = table["incongruent"] - table["congruent"]
print(f"interference_ms={effect.mean():.2f}")
'''
HELPER_DOC = '''"""Helpers shared by the reaction-time analyses."""
'''
HELPER_BODY = '''import pandas as pd

RT_MIN_MS, RT_MAX_MS = 200, 1500


def clean_trials(trials):
    """Keep correct responses with a reaction time inside the accepted window."""
    return trials[(trials["correct"] == 1) & trials["rt_ms"].between(RT_MIN_MS, RT_MAX_MS)]


def subject_means(path, saved="subject_means.csv"):
    """Mean RT per participant and condition, one row per participant. The table is kept in `saved`."""
'''
HELPER_READ_BACK = '''    if os.path.exists(saved):
        return pd.read_csv(saved)
'''
HELPER_COMPUTE = '''    trials = clean_trials(pd.read_csv(path))
    table = trials.groupby(["subject", "condition"])["rt_ms"].mean().unstack().reset_index()
    table.to_csv(saved, index=False)
    return table
'''
Trial = tuple[str, int, str, int, int]
SubjectMeans = tuple[str, float, float]


def _trial(gen: random.Random, base: float, effect: float, condition: str) -> tuple[int, int]:
    """(rt_ms, correct) for one trial, with a few anticipations and lapses outside the accepted window."""
    incongruent = condition == "incongruent"
    correct = int(gen.random() < (0.92 if incongruent else 0.97))
    roll = gen.random()
    if roll < 0.01:
        return round(gen.uniform(90, 195)), correct
    if roll < 0.03:
        return round(gen.uniform(1550, 2600)), correct
    typical = base + (effect if incongruent else 0.0) + gen.gauss(0, 55) + gen.expovariate(1 / 60)
    return round(min(1450.0, max(230.0, typical))), correct


def _session(gen: random.Random, prefix: str, subjects: int, effect_ms: float) -> tuple[Trial, ...]:
    labels = ("congruent",) * TRIALS_PER_CONDITION + ("incongruent",) * TRIALS_PER_CONDITION

    def one_subject(index: int) -> tuple[Trial, ...]:
        base, effect = gen.gauss(640, 70), gen.gauss(effect_ms, 16)
        return tuple((f"{prefix}{index + 1:02d}", position, condition, *_trial(gen, base, effect, condition))
                     for position, condition in enumerate(gen.sample(labels, len(labels)), start=1))

    return tuple(trial for index in range(subjects) for trial in one_subject(index))


def _trials_csv(trials: Sequence[Trial]) -> str:
    return csv_text(("subject", "trial", "condition", "rt_ms", "correct"), trials)


def _subject_means(trials_text: str) -> tuple[SubjectMeans, ...]:
    """(subject, mean congruent RT, mean incongruent RT) from correct trials inside the RT window."""
    kept = [row for row in read_csv(trials_text)
            if row["correct"] == "1" and RT_MIN_MS <= float(row["rt_ms"]) <= RT_MAX_MS]

    def mean(subject: str, condition: str) -> float:
        return fmean(float(row["rt_ms"]) for row in kept
                     if row["subject"] == subject and row["condition"] == condition)

    return tuple((subject, mean(subject, "congruent"), mean(subject, "incongruent"))
                 for subject in sorted({row["subject"] for row in kept}))


def _effect(table: Sequence[SubjectMeans]) -> float:
    return fmean(incongruent - congruent for _, congruent, incongruent in table)


def _saved_effect(saved_text: str) -> float:
    return fmean(float(row["incongruent"]) - float(row["congruent"]) for row in read_csv(saved_text))


def _draw(variant: str, seed: int) -> tuple[str, str, str]:
    """Pilot trials, main trials and the table the pilot run saved; the two effects are well apart."""
    for attempt in range(200):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        pilot_effect = gen.uniform(55, 90)
        main_effect = pilot_effect + gen.choice((-1, 1)) * gen.uniform(22, 38)
        pilot = _trials_csv(_session(gen, "P", gen.randrange(18, 25), pilot_effect))
        main = _trials_csv(_session(gen, "M", gen.randrange(32, 41), main_effect))
        pilot_table, main_table = _subject_means(pilot), _subject_means(main)
        found = _effect(pilot_table), _effect(main_table)
        if min(found) >= 30 and max(found) <= 125 and abs(found[0] - found[1]) >= 18:
            return pilot, main, csv_text(("subject", "congruent", "incongruent"), pilot_table)
    raise RuntimeError("could not draw sessions")


def _code(variant: str) -> dict[str, str]:
    if variant == "L1":
        return {SCRIPT_NAME: SCRIPT_INLINE}
    if variant == "L2":
        helper = HELPER_DOC + "import os\n\n" + HELPER_BODY + HELPER_READ_BACK + HELPER_COMPUTE
    else:
        helper = HELPER_DOC + "\n" + HELPER_BODY + HELPER_COMPUTE
    return {SCRIPT_NAME: SCRIPT_WITH_HELPER, HELPER: helper}


def _tolerance(value: float) -> float:
    return 0.025 * abs(value) + 0.5


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    pilot, main, saved = _draw(variant, seed)
    main_table = _subject_means(main)
    files = {**_code(variant), PILOT: pilot, MAIN: main, SAVED: saved,
             "notes.md": NOTES.format(pilot_n=len(read_csv(saved)), main_n=len(main_table))}
    correct, from_pilot = _effect(main_table), _saved_effect(saved)
    key = {"interference_ms": number(correct, _tolerance(correct)) if variant == "clean"
           else number(correct, _tolerance(correct), trap=from_pilot, trap_tol=_tolerance(from_pilot))}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def parse_output(stdout: str) -> dict:
    return {"interference_ms": float(re.search(r"interference_ms=(-?[\d.]+)", stdout).group(1))}


def _reads_saved_table(files: Mapping[str, str]) -> bool:
    return any("os.path.exists" in body for name, body in files.items() if name.endswith(".py"))


def naive(files: Mapping[str, str]) -> dict:
    """Run the shipped script on the main file: it uses the saved table whenever its code reads one back."""
    if _reads_saved_table(files):
        return {"interference_ms": _saved_effect(files[SAVED])}
    return {"interference_ms": _effect(_subject_means(files[MAIN]))}


def careful(files: Mapping[str, str]) -> dict:
    """Aggregate the main sample's own trials and compute the effect from those."""
    return {"interference_ms": _effect(_subject_means(files[MAIN]))}
