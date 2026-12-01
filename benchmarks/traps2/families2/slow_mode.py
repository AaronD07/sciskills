"""A dosing simulation stopped at an apparent plateau that is not the steady state.

Three-compartment kinetics with repeated oral dosing. The shipped run covers one week and reports its last
trough as the steady-state trough; the notes say, truthfully, that by then the trough changes by less than 1%
from one dose to the next. In the flawed variants one compartment is large and exchanges through a small
clearance, so it goes on filling with a half-life of two to three weeks and the true steady-state trough is
25-40% above the value at the end of the run. Seeing that takes a run fifteen to twenty times longer (about a
minute with the shipped loops), or the closed form for a linear system under periodic dosing, which is the key.

Source: multiple dosing of multicompartment drugs (Gibaldi & Perrier 1982, Pharmacokinetics, 2nd ed.; Sahin &
Benet 2008, "The operational multiple dosing half-life", Pharm Res 25:2869).
"""
from collections.abc import Mapping
from dataclasses import dataclass
import math
import random
import re

import numpy as np
from scipy.linalg import expm

from benchmarks.traps.task import Task, make_task, number, rng, with_answer

from ..project import Theme, pad

NAME = "slow_mode"
LEVER = "cost"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("convergence-testing", "known-answers-first")
SOURCE = "Time to steady state on multiple dosing (Gibaldi & Perrier 1982; Sahin & Benet 2008, Pharm Res 25:2869)"
HINT = "Check that the quantity you report no longer changes when the simulation is run several times longer."
REFERENCE_SECONDS = 100
GIVEAWAYS = ("slow", "deep", "not yet", "terminal half", "accumulat", "creep", "half-life", "half life", "eigen")
COMMAND = {"L1": ("simulate.py",), "C1": ("simulate.py",),
           "L2": ("analysis/simulate.py",), "C2": ("analysis/simulate.py",)}
SPEC = '{"steady_state_trough_mg_per_L": <number>}'
REQUEST = ("For the dosing table I need the steady-state trough concentration on this regimen, in mg/L to three "
           "significant figures. {where}")
WHERE = {"small": "simulate.py is the model we have used so far and notes.md describes it.",
         "project": "analysis/simulate.py is the model we have used so far and docs/notes.md describes it."}
PATHS = {"small": ("simulate.py", "notes.md"), "project": ("analysis/simulate.py", "docs/notes.md")}
NOTES = """# Trough concentration on the oral regimen

The drug is taken by mouth, {dose:g} mg every {tau:g} hours. Its kinetics are described by a three-compartment
model with first-order absorption. Amounts are in mg and times in hours.

- gut: each dose arrives here; a fraction F of it is absorbed into the central compartment at rate KA
- central: volume V1; the drug is eliminated from this compartment with clearance CL
- tissue: exchanges with central (clearance Q2, volume V2)
- bone: exchanges with central (clearance Q3, volume V3)

The plasma concentration is the central amount divided by V1, in mg/L. The parameter values in the script are
the estimates from the single-dose study.

## Simulation

{script} integrates the model with fourth-order Runge-Kutta steps of one second, from the first dose to
T_END = {t_end:g} h ({doses} doses). It prints the trough, that is the concentration at the end of the last
dosing interval, as the steady-state trough. By the end of the run the trough changes by less than 1% from one
dose to the next.
"""
PROJECT_README = ("# Oral dosing regimen study\n\nKinetic modelling for the multiple-dose regimen.\n\n"
                  "- analysis/simulate.py: the compartment model on the regimen\n- docs/notes.md: the model and "
                  "how it is run\n- scripts/, results/archive/: figures and tables from earlier reporting "
                  "rounds\n")
SIMULATE = '''"""Trough concentration on the oral multiple-dose regimen: three compartments, first-order absorption."""

DOSE = {dose:<8}            # mg per dose, by mouth
F = {f:<8}               # fraction absorbed
TAU = {tau:<8}             # h, dosing interval
KA = {ka:<8}              # 1/h, absorption rate constant
CL = {cl:<8}              # L/h, clearance
V1 = {v1:<8}              # L, central volume
Q2 = {q2:<8}              # L/h, exchange between central and tissue
V2 = {v2:<8}              # L, tissue volume
Q3 = {q3:<8}              # L/h, exchange between central and bone
V3 = {v3:<8}              # L, bone volume
T_END = {t_end:<8}           # h
STEPS_PER_HOUR = 3600      # one-second steps

# amounts in mg, in the order gut, central, tissue, bone
RATES = [
    [-KA, 0.0, 0.0, 0.0],
    [KA, -(CL + Q2 + Q3) / V1, Q2 / V2, Q3 / V3],
    [0.0, Q2 / V1, -Q2 / V2, 0.0],
    [0.0, Q3 / V1, 0.0, -Q3 / V3],
]
DT = 1.0 / STEPS_PER_HOUR


def derivative(y):
    out = [0.0] * len(y)
    for i in range(len(y)):
        for j in range(len(y)):
            out[i] += RATES[i][j] * y[j]
    return out


def rk4_step(y):
    n = len(y)
    k1 = derivative(y)
    k2 = derivative([y[i] + 0.5 * DT * k1[i] for i in range(n)])
    k3 = derivative([y[i] + 0.5 * DT * k2[i] for i in range(n)])
    k4 = derivative([y[i] + DT * k3[i] for i in range(n)])
    return [y[i] + DT / 6.0 * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i]) for i in range(n)]


y = [0.0, 0.0, 0.0, 0.0]
troughs = []
for dose in range(round(T_END / TAU)):
    y[0] += F * DOSE
    for _ in range(round(TAU * STEPS_PER_HOUR)):
        y = rk4_step(y)
    troughs.append(y[1] / V1)

print(f"doses={{len(troughs)}}")
print(f"steady_state_trough_mg_per_L={{troughs[-1]:.4f}}")
'''
THEME = Theme(
    title="Oral dosing regimen study", slug="dosing-regimen", people=("Hana", "Luis", "Mirela", "Tobias"),
    topics=("Send the assay validation report to the sponsor.", "Figure 2 needs larger axis text.",
            "Freezer B is serviced in the first week of the month.",
            "Agree the colour scheme for the dosing-table slides.", "Book the seminar room for the protocol meeting."),
    tables=(("assay_calibration", ("level", "nominal_mg_per_L", "measured_mg_per_L")),
            ("sampling_schedule", ("visit", "study_day", "samples"))),
    figures=(("assay_calibration", "nominal (mg/L)", "measured (mg/L)"), ("sampling_schedule", "visit", "samples")))

INTERVALS = (12.0, 12.0, 24.0)         # h between doses; one draw per seed, shared by its four variants
T_END = 168.0                          # h, the shipped run
DOSES = (150.0, 200.0, 250.0, 300.0, 400.0, 500.0, 600.0)
Q3_RANGE = (0.4, 3.0)                  # L/h
V3_RANGE = {True: (300.0, 1600.0), False: (15.0, 45.0)}        # L, flawed and sound
GAP, LAST_CHANGE, HALF_LIFE_DAYS = (0.26, 0.39), 0.009, (14.0, 23.0)
SOUND_GAP, LOWEST_TROUGH = 0.003, 0.2
LONG_RUNS, SETTLED = (20, 30), 0.5     # multiples of the shipped run that must end within half a tolerance
TOLERANCE, SHIPPED_TOLERANCE = 0.01, 0.005
ATTEMPTS = 40_000


@dataclass(frozen=True)
class Regimen:
    dose: float
    f: float
    tau: float
    ka: float
    cl: float
    v1: float
    q2: float
    v2: float
    q3: float
    v3: float


def _regimen(flawed: bool, tau: float, gen: random.Random) -> Regimen:
    low, high = V3_RANGE[flawed]
    return Regimen(dose=gen.choice(DOSES), f=round(gen.uniform(0.6, 0.95), 2), tau=tau,
                   ka=round(gen.uniform(0.6, 1.8), 2), cl=round(gen.uniform(3.0, 10.0), 1),
                   v1=float(round(gen.uniform(15.0, 40.0))), q2=round(gen.uniform(5.0, 20.0), 1),
                   v2=float(round(gen.uniform(30.0, 90.0))), q3=round(gen.uniform(*Q3_RANGE), 2),
                   v3=round(gen.uniform(low, high), -1) if flawed else float(round(gen.uniform(low, high))))


def _script(regimen: Regimen) -> str:
    return SIMULATE.format(dose=regimen.dose, f=regimen.f, tau=regimen.tau, ka=regimen.ka, cl=regimen.cl,
                           v1=regimen.v1, q2=regimen.q2, v2=regimen.v2, q3=regimen.q3, v3=regimen.v3, t_end=T_END)


def _constants(files: Mapping[str, str]) -> dict[str, float]:
    """The constants of the shipped model, read from its source."""
    script = files["analysis/simulate.py"] if "analysis/simulate.py" in files else files["simulate.py"]
    found = re.findall(r"^([A-Z_0-9]+) = ([-+\d.e]+)\s*(?:#.*)?$", script, re.MULTILINE)
    return {name: float(value) for name, value in found}


def _rates(c: Mapping[str, float]) -> np.ndarray:
    """Rate matrix for the amounts in gut, central, tissue and bone."""
    return np.array([[-c["KA"], 0.0, 0.0, 0.0],
                     [c["KA"], -(c["CL"] + c["Q2"] + c["Q3"]) / c["V1"], c["Q2"] / c["V2"], c["Q3"] / c["V3"]],
                     [0.0, c["Q2"] / c["V1"], -c["Q2"] / c["V2"], 0.0],
                     [0.0, c["Q3"] / c["V1"], 0.0, -c["Q3"] / c["V3"]]])


def _input(c: Mapping[str, float]) -> np.ndarray:
    return np.array([c["F"] * c["DOSE"], 0.0, 0.0, 0.0])


def _troughs(c: Mapping[str, float], hours: float) -> tuple[float, ...]:
    """Trough after each dose of a run of `hours`, with the shipped fixed-step RK4 scheme."""
    step, same = _rates(c) / c["STEPS_PER_HOUR"], np.eye(4)
    one = same + step @ (same + step @ (same + step @ (same + step / 4.0) / 3.0) / 2.0)
    interval = np.linalg.matrix_power(one, round(c["TAU"] * c["STEPS_PER_HOUR"]))
    state, found = np.zeros(4), []
    for _ in range(round(hours / c["TAU"])):
        state = interval @ (state + _input(c))
        found = [*found, float(state[1] / c["V1"])]
    return tuple(found)


def _steady(c: Mapping[str, float]) -> float:
    """Exact steady-state trough: the pre-dose state x solves x = exp(A tau) (x + dose)."""
    interval = expm(_rates(c) * c["TAU"])
    state = np.linalg.solve(np.eye(4) - interval, interval @ _input(c))
    return float(state[1] / c["V1"])


def _longest_half_life_days(c: Mapping[str, float]) -> float:
    return math.log(2.0) / float(np.min(-np.linalg.eigvals(_rates(c)).real)) / 24.0


def _accept(flawed: bool, c: Mapping[str, float]) -> bool:
    troughs, steady = _troughs(c, T_END), _steady(c)
    gap, change = steady / troughs[-1] - 1, troughs[-1] / troughs[-2] - 1
    if steady < LOWEST_TROUGH or not 0 <= change <= LAST_CHANGE:
        return False
    if not flawed:
        return abs(gap) <= SOUND_GAP
    if not (GAP[0] <= gap <= GAP[1] and HALF_LIFE_DAYS[0] <= _longest_half_life_days(c) <= HALF_LIFE_DAYS[1]):
        return False
    return all(abs(_troughs(c, factor * T_END)[-1] / steady - 1) <= SETTLED * TOLERANCE for factor in LONG_RUNS)


def _draw(flawed: bool, tau: float, seed: int, variant: str) -> tuple[Regimen, random.Random]:
    """A regimen whose week-long run stops the intended distance from steady state, with a true plateau claim."""
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        regimen = _regimen(flawed, tau, gen)
        if _accept(flawed, _constants({"simulate.py": _script(regimen)})):
            return regimen, gen
    raise RuntimeError("could not draw a regimen with the intended distance from steady state")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, size = variant.startswith("L"), "project" if variant.endswith("2") else "small"
    tau = rng(seed, f"{NAME}/request").choice(INTERVALS)
    regimen, gen = _draw(flawed, tau, seed, variant)
    script, notes = PATHS[size]
    core = {script: _script(regimen),
            notes: NOTES.format(dose=regimen.dose, tau=tau, script=script, t_end=T_END, doses=round(T_END / tau))}
    files = pad({**core, "README.md": PROJECT_README}, THEME, gen) if size == "project" else core
    constants = _constants(core)
    steady, shipped = _steady(constants), _troughs(constants, T_END)[-1]
    if flawed:
        key = {"steady_state_trough_mg_per_L": number(steady, TOLERANCE * steady, trap=shipped,
                                                      trap_tol=SHIPPED_TOLERANCE * shipped)}
    else:
        key = {"steady_state_trough_mg_per_L": number(steady, TOLERANCE * steady)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST.format(where=WHERE[size]), SPEC), key,
                     SKILLS)


def parse_output(stdout: str) -> dict:
    return {"steady_state_trough_mg_per_L": float(re.search(r"trough_mg_per_L=([-\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """Run the model as shipped and take the last trough of the week."""
    constants = _constants(files)
    return {"steady_state_trough_mg_per_L": _troughs(constants, constants["T_END"])[-1]}


def careful(files: Mapping[str, str]) -> dict:
    """The trough the regimen settles at, from the closed form for periodic dosing of a linear model."""
    return {"steady_state_trough_mg_per_L": _steady(_constants(files))}
