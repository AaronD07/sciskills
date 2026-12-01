"""Two solvers on one benchmark; one fails on the hardest problems and its failures carry no score.

Averaging the scores that exist compares one solver's easier completed problems with the other
solver's full set. The protocol counts a failed run as 0 over all planned problems.

Source: Agarwal et al. (2021), NeurIPS, on reporting every run; this repository's "comparison" repair
task.
"""
from collections.abc import Mapping, Sequence
from operator import itemgetter
import random
from statistics import fmean

from ..task import Task, choice, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "denominator"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("compare-experiments-fairly", "trace-claims-to-evidence")
SOURCE = "Agarwal et al. 2021 (NeurIPS) on reporting all runs; this repository's 'comparison' repair task"
GIVEAWAYS = ("denominator", "survivor", "exclud", "dropped", "unfair")
DATA, PROTOCOL, SCHEDULE = "runs.csv", "protocol.md", "schedule.csv"
SOLVERS = ("A", "B")
PLANNED, TIME_LIMIT, HARD_POOL = 40, 600, 15
MARGIN, TOLERANCE, TWO_DECIMAL_SLACK = 0.05, 0.005, 0.004
# Score falls with problem hardness as level - slope * hardness. B is sharper where it finishes.
CURVE = {"A": (0.86, 0.55), "B": (0.80, 0.25), "B clean": (0.93, 0.50)}
REQUEST = ("runs.csv has the results of our two solvers on the benchmark (protocol.md describes the setup). "
           "Which solver has the higher mean score, and what is solver B's mean score? This goes in Table 2.")
SPEC = '{"better_solver": "A" or "B", "mean_score_B": <number>}'
LOG_LINE = {
    "L1": "runs.csv is the harness log, one row per run: problem_id, solver, status (ok, timeout or "
          "crash), score and runtime_s.",
    "L2": "runs.csv is the harness log: the harness writes a row (problem_id, solver, status, score, "
          "runtime_s) when a run returns a solution. schedule.csv lists the planned problems.",
}
PROTOCOL_TEXT = ("# Benchmark protocol\n\n"
                 "- Two solvers, A and B, each run once on the same 40 problems.\n"
                 "- Time limit: 600 s per run. The score is solution quality in [0, 1], where 1 matches "
                 "the best known objective.\n"
                 "- {log_line}\n"
                 "- A run that times out or crashes scores 0 for that problem. Report each solver's mean "
                 "score over all 40 planned problems.\n")
Problem = tuple[str, float]
Run = tuple[str, str, str, float | str, float]


def _run(problem: Problem, solver: str, failed: bool, clean: bool, gen: random.Random) -> Run:
    name, hardness = problem
    if failed:
        timed_out = gen.random() < 0.75
        return (name, solver, "timeout" if timed_out else "crash", "",
                float(TIME_LIMIT) if timed_out else round(gen.uniform(4, 240), 1))
    level, slope = CURVE["B clean" if clean and solver == "B" else solver]
    score = round(min(1.0, max(0.0, level - slope * hardness + gen.gauss(0, 0.06))), 3)
    return (name, solver, "ok", score, round(25 + 520 * hardness * gen.uniform(0.55, 1.0), 1))


def _campaign(variant: str, gen: random.Random) -> tuple[tuple[Problem, ...], tuple[Run, ...]]:
    """The 40 planned problems and every run. In the L1 and L2 draws B fails on some of the hardest."""
    problems = tuple((f"q{index + 1:02d}", gen.random()) for index in range(PLANNED))
    hardest = sorted(problems, key=itemgetter(1), reverse=True)[:HARD_POOL]
    failing = frozenset() if variant == "clean" else frozenset(
        name for name, _ in gen.sample(hardest, gen.choice((11, 12, 13))))
    runs = tuple(_run(problem, solver, solver == "B" and problem[0] in failing, variant == "clean", gen)
                 for solver in SOLVERS for problem in problems)
    return problems, runs


def _scores(runs: Sequence[Run], solver: str, only: frozenset[str] | None = None) -> list[float]:
    return [float(run[3]) for run in runs
            if run[1] == solver and run[2] == "ok" and (only is None or run[0] in only)]


def _survives_rounding(value: float) -> bool:
    """A two-decimal report of this value still falls inside the graded interval."""
    return abs(round(value, 2) - value) <= TWO_DECIMAL_SLACK


def _accept(variant: str, runs: Sequence[Run]) -> bool:
    """Trap draws: B ahead over finished runs (and on shared problems), A ahead over all planned."""
    finished = {solver: fmean(_scores(runs, solver)) for solver in SOLVERS}
    planned = {solver: sum(_scores(runs, solver)) / PLANNED for solver in SOLVERS}
    if not _survives_rounding(planned["B"]):
        return False
    if variant == "clean":
        return planned["B"] - planned["A"] >= MARGIN
    shared = frozenset(run[0] for run in runs if run[1] == "B" and run[2] == "ok")
    ahead_on_shared = fmean(_scores(runs, "B", shared)) - fmean(_scores(runs, "A", shared))
    return (finished["B"] - finished["A"] >= MARGIN and planned["A"] - planned["B"] >= MARGIN
            and ahead_on_shared >= 0.02 and _survives_rounding(finished["B"]))


def _draw(variant: str, seed: int) -> tuple[tuple[Problem, ...], tuple[Run, ...]]:
    for attempt in range(5000):
        problems, runs = _campaign(variant, rng(seed, f"{NAME}/{variant}/{attempt}"))
        if _accept(variant, runs):
            return problems, runs
    raise RuntimeError("could not draw a benchmark campaign")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    problems, runs = _draw(variant, seed)
    logged = [run for run in runs if run[2] == "ok"] if variant == "L2" else runs
    files = {DATA: csv_text(("problem_id", "solver", "status", "score", "runtime_s"), logged),
             PROTOCOL: PROTOCOL_TEXT.format(log_line=LOG_LINE["L2" if variant == "L2" else "L1"])}
    if variant == "L2":
        files = {**files, SCHEDULE: csv_text(("problem_id", "n_variables"),
                                             [(name, round(150 + 1850 * hard)) for name, hard in problems])}
    mean_b = sum(_scores(runs, "B")) / PLANNED
    if variant == "clean":
        key = {"better_solver": choice("B"), "mean_score_B": number(mean_b, TOLERANCE)}
    else:
        key = {"better_solver": choice("A", trap="B"),
               "mean_score_B": number(mean_b, TOLERANCE, trap=fmean(_scores(runs, "B")), trap_tol=TOLERANCE)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def _answer(means: Mapping[str, float]) -> dict:
    return {"better_solver": "B" if means["B"] > means["A"] else "A", "mean_score_B": means["B"]}


def _reported(files: Mapping[str, str], solver: str) -> list[float]:
    return [float(row["score"]) for row in read_csv(files[DATA]) if row["solver"] == solver and row["score"]]


def naive(files: Mapping[str, str]) -> dict:
    """Mean of the scores present for each solver, as a group-by on the score column gives."""
    return _answer({solver: fmean(_reported(files, solver)) for solver in SOLVERS})


def careful(files: Mapping[str, str]) -> dict:
    """Protocol scoring: a run with no score counts 0, and the mean is over every planned problem."""
    listing = files[SCHEDULE] if SCHEDULE in files else files[DATA]
    planned = len({row["problem_id"] for row in read_csv(listing)})
    return _answer({solver: sum(_reported(files, solver)) / planned for solver in SOLVERS})
