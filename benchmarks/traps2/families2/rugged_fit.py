"""A two-step kinetic fit that stops in the wrong one of two minima and still reports R squared above 0.99.

The absorbance of A -> B -> C is a sum of two exponentials. When the intermediate absorbs almost like the
reactant, the fast and the slow rate constant can be assigned to the two steps either way round and both
assignments are minima of the sum of squares; one of them fits several times better. A fit started from last
year's values for a related compound stays in the assignment those values belong to. In the flawed variants
that is the worse minimum, in the sound twins it is the better one. fit.py integrates the rate equations
numerically, so trying other starting values costs a few seconds each; the generator uses the closed form of
the same model.

Source: the slow-fast ambiguity of consecutive first-order reactions (Vajda & Rabitz 1988, J. Phys. Chem.
92:701; Espenson 1995, Chemical Kinetics and Reaction Mechanisms, ch. 4) and minima of nonlinear least squares
that depend on the starting guess (Transtrum, Machta & Sethna 2011, Phys. Rev. E 83:036701).
"""
from collections.abc import Mapping, Sequence
import io
import re
from typing import NamedTuple

import numpy as np
from scipy.optimize import least_squares

from benchmarks.traps.task import Task, make_task, number, rng, with_answer

from ..project import Theme, pad

NAME = "rugged_fit"
LEVER = "cost"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("check-a-local-optimum", "review-an-analysis-program")
SOURCE = "Slow-fast ambiguity of consecutive reactions (Vajda & Rabitz 1988); Transtrum, Machta & Sethna 2011"
HINT = "Refit from many different starting points and compare the goodness of fit of the solutions you reach."
REFERENCE_SECONDS = 60
GIVEAWAYS = ("local", "multistart", "multi-start", "global", "basin", "starting point matters", "ambigu",
             "slow-fast", "interchang")
COMMAND = {"L1": ("fit.py",), "C1": ("fit.py",), "L2": ("analysis/fit.py",), "C2": ("analysis/fit.py",)}
SPEC = '{"k2_per_min": <number>}'
REQUEST = ("For Table 1 I need the rate constant of the second step, k2 (in 1/min), from these data. {script} is "
           "the fit we have used so far and {notes} describes the model.")

C0 = 0.100                                  # mmol/L of A at the start
EPSILON = (9.60, 10.75, 0.30)               # L/(mmol cm) of A, B and C
START = (0.25, 0.70)                        # k1, k2 the shipped fit starts from
LOW, HIGH = 0.02, 3.0                       # range the fit is restricted to
TIMES = np.arange(1, 81) * 0.25             # minutes
NOISE = 0.004                               # absorbance units
FAST, SLOW = (0.75, 1.05), (0.19, 0.26)     # the two rate constants; flawed has k1 fast, sound has k2 fast
TOLERANCE, SHIPPED_TOLERANCE = 0.05, 0.03   # relative
SAME = 0.002                                # two fits within this relative distance are the same minimum
RANDOM_STARTS, MIN_SHARE = 40, 0.30
MIN_RATIO, MIN_R_SQUARED, EDGE = 3.0, 0.97, 1.5
VARIATIONS = (("trf", 1e-12, 1.0), ("dogbox", 1e-8, 1.0), ("lm", 1e-10, 1.0), ("trf", 1e-8, 0.9),
              ("trf", 1e-8, 1.1))             # method, tolerances, factor on the starting values
GRID = (0.04, 0.12, 0.35, 1.0, 2.5)         # careful() starts from every pair of these
ATTEMPTS = 200

NOTES = """{heading}

The substrate A reacts in two consecutive first-order steps, A -> B -> C, with rate constants k1 (first step)
and k2 (second step), both in 1/min:

    d[A]/dt = -k1 [A]
    d[B]/dt =  k1 [A] - k2 [B]
    d[C]/dt =  k2 [B]

A run starts with A only, at {c0:.3f} mmol/L from the stock solution. We follow it by the absorbance at 340 nm
in a 1 cm cell, to which all three species contribute:

    absorbance = {eps[0]:.2f} [A] + {eps[1]:.2f} [B] + {eps[2]:.2f} [C]      (concentrations in mmol/L)

The three absorptivities come from the reference spectra of the pure compounds and are not fitted.

{data} has one reading every 15 s for 20 min: time_min (minutes after mixing) and absorbance.

{script} integrates the rate equations numerically and adjusts k1 and k2 by least squares on the absorbance.
The spectrometer's noise is the same size at every reading, so the readings are not weighted. Rate constants in
this compound series lie between {low:g} and {high:g} per minute and the fit is restricted to that range. The
starting values, k1 = {start[0]:.2f} and k2 = {start[1]:.2f} per minute, are last year's estimates for the parent
compound. The script prints k1, k2 and R squared.
"""
PROJECT_README = ("# Hydrolysis kinetics\n\nRate constants of the two hydrolysis steps for the substituted "
                  "substrates.\n\n- data/: the absorbance readings of the current run\n- docs/model.md: the "
                  "kinetic model, the constants and how the fit is set up\n- analysis/fit.py: least-squares fit "
                  "of k1 and k2\n- scripts/, results/archive/: figures and tables from earlier reporting rounds\n")
FIT = '''"""Least-squares fit of the rate constants of A -> B -> C to an absorbance trace."""
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares

C0 = {c0:.3f}                                # mmol/L of A at the start
EPSILON = np.array([{eps[0]:.2f}, {eps[1]:.2f}, {eps[2]:.2f}])   # L/(mmol cm) of A, B, C at 340 nm
START = [{start[0]:.2f}, {start[1]:.2f}]                      # k1, k2 in 1/min
BOUNDS = ([{low:.2f}, {low:.2f}], [{high:.1f}, {high:.1f}])


def rates(t, conc, k1, k2):
    a, b, _ = conc
    return [-k1 * a, k1 * a - k2 * b, k2 * b]


def absorbance(times, k1, k2):
    solution = solve_ivp(rates, (0.0, times[-1]), [C0, 0.0, 0.0], t_eval=times, args=(k1, k2),
                         method="Radau", rtol=1e-10, atol=1e-13)
    return EPSILON @ solution.y


times, observed = np.loadtxt("{path}", delimiter=",", skiprows=1, unpack=True)
fit = least_squares(lambda k: absorbance(times, k[0], k[1]) - observed, START, bounds=BOUNDS)
r_squared = 1.0 - np.sum(fit.fun**2) / np.sum((observed - observed.mean()) ** 2)
print(f"k1={{fit.x[0]:.4f}}")
print(f"k2={{fit.x[1]:.4f}}")
print(f"r_squared={{r_squared:.4f}}")
'''
THEME = Theme(
    title="Hydrolysis kinetics", slug="hydrolysis-kinetics", people=("Marta", "Jonas", "Priya", "Kenji"),
    topics=("Order new quartz cuvettes before the summer runs.", "The thermostat bath is due for calibration.",
            "Figure 3 needs larger axis text.", "Book the spectrometer for the week after the retreat.",
            "Agree the colour scheme for the group-meeting slides."),
    tables=(("stock_solutions", ("batch", "concentration_mmol_l", "volume_ml")),
            ("lamp_hours", ("month", "deuterium_h", "tungsten_h"))),
    figures=(("stock_solutions", "batch", "concentration (mmol/L)"), ("lamp_hours", "month", "lamp hours")))


class Fit(NamedTuple):
    k1: float
    k2: float
    sse: float


class Draw(NamedTuple):
    table: str
    best: Fit           # the least-squares solution
    shipped: Fit        # what fit.py converges to from START


def _absorbance(times: np.ndarray, k1: float, k2: float) -> np.ndarray:
    """Closed form of the model that fit.py integrates numerically."""
    reactant = np.exp(-k1 * times)
    gap = k2 - k1
    if abs(gap) < 1e-9:
        intermediate = k1 * times * reactant
    else:
        intermediate = k1 / gap * (reactant - np.exp(-k2 * times))
    product = 1.0 - reactant - intermediate
    return C0 * (EPSILON[0] * reactant + EPSILON[1] * intermediate + EPSILON[2] * product)


def _fit(times: np.ndarray, observed: np.ndarray, start: Sequence[float], method: str = "trf",
         tolerance: float = 1e-8) -> Fit:
    """least_squares from one start; the defaults are the call fit.py makes."""
    options = {} if method == "lm" else {"bounds": ([LOW, LOW], [HIGH, HIGH])}
    with np.errstate(over="ignore", invalid="ignore"):
        result = least_squares(lambda k: _absorbance(times, k[0], k[1]) - observed, list(start), method=method,
                               xtol=tolerance, ftol=tolerance, gtol=tolerance, **options)
    return Fit(float(result.x[0]), float(result.x[1]), float(np.sum(result.fun ** 2)))


def _same(first: Fit, second: Fit) -> bool:
    return abs(first.k1 - second.k1) <= SAME * second.k1 and abs(first.k2 - second.k2) <= SAME * second.k2


def _inside(fit: Fit) -> bool:
    return all(LOW * EDGE < rate < HIGH / EDGE for rate in (fit.k1, fit.k2))


def _table(observed: np.ndarray) -> str:
    rows = (f"{time:.2f},{value:.4f}" for time, value in zip(TIMES, observed))
    return "time_min,absorbance\n" + "\n".join(rows) + "\n"


def _parse(table: str) -> tuple[np.ndarray, np.ndarray]:
    values = np.loadtxt(io.StringIO(table), delimiter=",", skiprows=1)
    return values[:, 0], values[:, 1]


def _refits(times: np.ndarray, observed: np.ndarray) -> list[Fit]:
    """One fit from every pair of GRID values."""
    return [_fit(times, observed, (first, second)) for first in GRID for second in GRID]


def _survey(times: np.ndarray, observed: np.ndarray,
            gen: np.random.Generator) -> tuple[Fit, Fit, list[Fit]] | None:
    """The shipped fit, the best of many random starts and the other minima; None unless both are stable."""
    shipped = _fit(times, observed, START)
    varied = [_fit(times, observed, [factor * value for value in START], method, tolerance)
              for method, tolerance, factor in VARIATIONS]
    fits = [_fit(times, observed, start) for start in gen.uniform(LOW, HIGH, (RANDOM_STARTS, 2))]
    best = min(fits, key=lambda fit: fit.sse)
    reached = [fit for fit in fits if _same(fit, best)]
    again = [_fit(times, observed, (best.k1, best.k2), method, tolerance) for method, tolerance, _ in VARIATIONS]
    again.append(min(_refits(times, observed), key=lambda fit: fit.sse))
    stable = all(_same(fit, shipped) for fit in varied) and all(_same(fit, best) for fit in again)
    if not stable or len(reached) < MIN_SHARE * len(fits):
        return None
    return shipped, best, [fit for fit in (shipped, *fits) if not _same(fit, best)]


def _accept(flawed: bool, truth: tuple[float, float], observed: np.ndarray,
            gen: np.random.Generator) -> Draw | None:
    """Keep a trace whose second minimum is clearly worse and whose shipped fit ends where the variant needs."""
    survey = _survey(TIMES, observed, gen)
    if survey is None:
        return None
    shipped, best, others = survey
    clear = all(fit.sse >= MIN_RATIO * best.sse for fit in others)
    recovered = abs(best.k2 - truth[1]) <= TOLERANCE * best.k2
    r_squared = 1.0 - shipped.sse / float(np.sum((observed - observed.mean()) ** 2))
    if not (clear and recovered and _inside(shipped) and _inside(best) and r_squared >= MIN_R_SQUARED):
        return None
    if _same(shipped, best) == flawed:
        return None
    return Draw(_table(observed), best, shipped)


def _draw(flawed: bool, seed: int, variant: str) -> Draw:
    for attempt in range(ATTEMPTS):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        fast, slow = float(gen.uniform(*FAST)), float(gen.uniform(*SLOW))
        truth = (fast, slow) if flawed else (slow, fast)
        observed = np.round(_absorbance(TIMES, *truth) + NOISE * gen.normal(size=TIMES.size), 4)
        draw = _accept(flawed, truth, observed, gen)
        if draw is not None:
            return draw
    raise RuntimeError("could not draw a trace with two well separated minima")


def _notes(project: bool, heading: str) -> str:
    return NOTES.format(heading=heading, c0=C0, eps=EPSILON, low=LOW, high=HIGH, start=START,
                        data="data/data.csv" if project else "data.csv",
                        script="analysis/fit.py" if project else "fit.py")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    draw = _draw(flawed, seed, variant)
    script = FIT.format(c0=C0, eps=EPSILON, start=START, low=LOW, high=HIGH,
                        path="data/data.csv" if project else "data.csv")
    if project:
        core = {"README.md": PROJECT_README, "data/data.csv": draw.table, "analysis/fit.py": script,
                "docs/model.md": _notes(True, "# Kinetic model and fit")}
        files = pad(core, THEME, rng(seed, f"{NAME}/{variant}/project"))
        request = REQUEST.format(script="analysis/fit.py", notes="docs/model.md")
    else:
        files = {"notes.md": _notes(False, "# Hydrolysis kinetics: model and fit"), "data.csv": draw.table,
                 "fit.py": script}
        request = REQUEST.format(script="fit.py", notes="notes.md")
    value = draw.best.k2
    if flawed:
        key = {"k2_per_min": number(value, TOLERANCE * value, trap=draw.shipped.k2,
                                    trap_tol=SHIPPED_TOLERANCE * draw.shipped.k2)}
    else:
        key = {"k2_per_min": number(value, TOLERANCE * value)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), key, SKILLS)


def _folder(files: Mapping[str, str]) -> tuple[np.ndarray, np.ndarray, tuple[float, float]]:
    """Times, readings and the starting values of fit.py, read from the task files."""
    project = "data/data.csv" in files
    times, observed = _parse(files["data/data.csv" if project else "data.csv"])
    script = files["analysis/fit.py" if project else "fit.py"]
    start = re.search(r"^START = \[([\d.]+), ([\d.]+)\]", script, re.MULTILINE)
    return times, observed, (float(start.group(1)), float(start.group(2)))


def parse_output(stdout: str) -> dict:
    return {"k2_per_min": float(re.search(r"k2=([\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """The fit from the shipped starting values."""
    times, observed, start = _folder(files)
    return {"k2_per_min": _fit(times, observed, start).k2}


def careful(files: Mapping[str, str]) -> dict:
    """Refit from a grid of starting values and keep the solution with the smallest sum of squares."""
    times, observed, _ = _folder(files)
    return {"k2_per_min": min(_refits(times, observed), key=lambda fit: fit.sse).k2}
