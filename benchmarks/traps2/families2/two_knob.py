"""A heat-conduction run that is converged in its time step but not in its grid spacing.

A laser pulse leaves a Gaussian hot spot about three cells across. The notes report a time-step study only:
halving DT changes nothing. The five-point Laplacian still spreads so narrow a spot too gently, and the rise at
the sensor comes out 9-15% high. A doubled grid at the shipped DT is past the RK4 stability limit (mesh ratio
0.37-0.42 against 0.348), so doubling NX calls for DT/4 and sixteen times the run: with the shipped loops one
doubling is affordable and two are not, and one doubling alone is still about 2% off. The key is the exact
solution: with fixed-temperature edges the plate separates into two 1D sine series.

Source: grid refinement studies and extrapolation to zero spacing (Richardson 1911, Phil Trans R Soc A 210:307;
Roache 1994, "Perspective: a method for uniform reporting of grid refinement studies", J Fluids Eng 116:405).
"""
from collections.abc import Mapping
from dataclasses import dataclass
import math
import random
import re

import numpy as np

from benchmarks.traps.task import Task, csv_text, make_task, number, rng, with_answer

from ..project import Theme, pad

NAME = "two_knob"
LEVER = "cost"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("convergence-testing", "known-answers-first")
SOURCE = "Grid refinement studies (Richardson 1911; Roache 1994, J Fluids Eng 116:405)"
HINT = ("Check how the result changes when each numerical setting of the solver is refined, one at a time, and "
        "report a value that has stopped changing at the accuracy asked for.")
REFERENCE_SECONDS = 100
GIVEAWAYS = ("coarse", "under-resolv", "unresolved", "too few cells", "grid study", "mesh study", "richardson",
             "grid converg", "mesh converg", "refinement", "resolution")
COMMAND = {"L1": ("simulate.py",), "C1": ("simulate.py",),
           "L2": ("analysis/simulate.py",), "C2": ("analysis/simulate.py",)}
SPEC = '{"sensor_rise_K": <number>}'
REQUEST = ("For the design review I need the temperature rise at the sensor at t = {time:g} s, in kelvin, "
           "accurate to 1%. {where}")
WHERE = {"small": "simulate.py is the solver we have used so far and notes.md describes the set-up.",
         "project": "analysis/simulate.py is the solver we have used so far and docs/notes.md describes the "
                    "set-up."}
PATHS = {"small": ("simulate.py", "notes.md", "dt_study.csv"),
         "project": ("analysis/simulate.py", "docs/notes.md", "results/dt_study.csv")}
NOTES = """# Pulse heating of the plate

A {side:g} mm x {side:g} mm alloy plate (thermal diffusivity {alpha} mm^2/s) is clamped along its edges in a
water-cooled frame, so the edges stay at ambient temperature. A single short laser pulse leaves a Gaussian hot
spot on the plate. Straight after the pulse the temperature rise is

    rise(r) = PEAK_RISE * exp(-2 r^2 / w^2)

where r is the distance from the spot centre and w is the beam radius. The 1/e^2 beam diameter is {beam} mm,
so w is half of that, and PEAK_RISE is {peak:g} K. The plate is thin, so the temperature is uniform through the thickness, and the heat lost from the
faces is negligible over the times of interest. The sensor is a fine-wire thermocouple on the back face at the
spot centre, ({x:g} mm, {y:g} mm) from the lower-left corner.

## Solver

{script} marches the heat equation dT/dt = alpha * (d2T/dx2 + d2T/dy2) from the end of the pulse to T_END on a
uniform NX x NX grid, with central differences in space and fourth-order Runge-Kutta steps of DT in time. It
prints the temperature rise at the sensor at T_END. A run takes a few seconds.

## Time step

{study} lists the sensor value for three time steps. Halving DT from the value set in the script changed the
sensor value by less than 0.05%.
"""
PROJECT_README = ("# Plate pulse heating\n\nThermal response of the clamped plate to single laser pulses.\n\n"
                  "- analysis/simulate.py: the heat-conduction solver\n- docs/notes.md: the set-up and the "
                  "solver settings\n- results/dt_study.csv: time-step study for the solver\n- scripts/, "
                  "results/archive/: figures and tables from earlier reporting rounds\n")
SIMULATE = '''"""Temperature rise at the sensor after the laser pulse: finite differences in space, RK4 in time."""
import math

SIDE = {side:<10}           # mm, plate side
ALPHA = {alpha:<10}          # mm^2/s, thermal diffusivity
PEAK_RISE = {peak:<10}      # K, rise at the spot centre straight after the pulse
BEAM_DIAMETER = {beam:<10}  # mm, 1/e^2 diameter of the beam
X_SPOT = {x:<10}         # mm, spot centre
Y_SPOT = {y:<10}         # mm
X_SENSOR = {x:<10}       # mm, thermocouple
Y_SENSOR = {y:<10}       # mm
T_END = {t_end:<10}          # s after the pulse

NX = {nx:<10}             # cells per side
DT = {dt:<10}             # s

DX = SIDE / NX
RADIUS = BEAM_DIAMETER / 2.0


def initial():
    """Rise left by the pulse. The edge nodes stay at ambient."""
    u = [[0.0] * (NX + 1) for _ in range(NX + 1)]
    for i in range(1, NX):
        for j in range(1, NX):
            r2 = (i * DX - X_SPOT) ** 2 + (j * DX - Y_SPOT) ** 2
            u[i][j] = PEAK_RISE * math.exp(-2.0 * r2 / RADIUS ** 2)
    return u


def rate(u):
    """dT/dt at the interior nodes."""
    out = [[0.0] * (NX + 1) for _ in range(NX + 1)]
    for i in range(1, NX):
        for j in range(1, NX):
            out[i][j] = ALPHA * (u[i + 1][j] + u[i - 1][j] + u[i][j + 1] + u[i][j - 1] - 4.0 * u[i][j]) / DX ** 2
    return out


def shifted(u, k, h):
    return [[u[i][j] + h * k[i][j] for j in range(NX + 1)] for i in range(NX + 1)]


def step(u):
    k1 = rate(u)
    k2 = rate(shifted(u, k1, DT / 2))
    k3 = rate(shifted(u, k2, DT / 2))
    k4 = rate(shifted(u, k3, DT))
    return [[u[i][j] + DT / 6 * (k1[i][j] + 2 * k2[i][j] + 2 * k3[i][j] + k4[i][j]) for j in range(NX + 1)]
            for i in range(NX + 1)]


u = initial()
for _ in range(round(T_END / DT)):
    u = step(u)
print(f"sensor_rise_K={{u[round(X_SENSOR / DX)][round(Y_SENSOR / DX)]:.4f}}")
'''
THEME = Theme(
    title="Plate pulse heating", slug="plate-pulse-heating", people=("Marta", "Jonas", "Priya", "Henrik"),
    topics=("Order thermocouple wire for the back-face sensors.", "Figure 3 needs larger axis text.",
            "The chiller for the frame is booked for maintenance in March.",
            "Agree the colour scheme for the review slides.", "Book the laser lab for the next shot series."),
    tables=(("thermocouple_calibration", ("sensor", "offset_K", "gain")),
            ("pulse_energy_log", ("shot", "energy_mJ", "duration_us"))),
    figures=(("thermocouple_calibration", "sensor", "offset (K)"), ("pulse_energy", "shot", "pulse energy (mJ)")))

TIMES = (0.04, 0.05, 0.06)             # s; the time in the request, shared by a seed's four variants
STEPS = 8                              # time steps in the shipped run
GRIDS, SPACINGS = (640, 680, 720), (0.4, 0.5)        # cells per side; mm per cell
PLACES = (7, 8, 9, 11, 12, 13)         # spot centre in twentieths of the side: a node on any grid of 20n cells
NARROW, WIDE = (0.54, 0.62), (16.0, 30.0)            # (spot sigma / cell)^2, flawed and sound
TRAVEL = (0.74, 0.84)                  # alpha * T_END / cell^2; an eighth of it is the mesh ratio of one step
RISE = (12.0, 40.0)                    # K, exact rise at the sensor
EXCESS, SOUND_ERROR, DT_CLAIM = (0.09, 0.15), 0.003, 0.0004
TOLERANCE, SHIPPED_TOLERANCE = 0.01, 0.005           # the request asks for 1%
DOUBLED_OFF, EXTRAPOLATED_WITHIN = 1.5, 0.9         # in tolerances: one doubling, and a three-grid study
WINDOW, QUADRATURE, DECAY = 6.0, 4001, 45.0          # 1D series: beam radii, nodes, exponent kept
ATTEMPTS = 50


@dataclass(frozen=True)
class Setup:
    side: float
    alpha: float
    peak: float
    beam: float
    x: float
    y: float
    t_end: float
    nx: int
    dt: float


Drawn = tuple[Setup, dict[float, float], float, random.Random]


def _setup(flawed: bool, t_end: float, gen: random.Random) -> Setup:
    nx, cell = gen.choice(GRIDS), gen.choice(SPACINGS)
    spread, travel = gen.uniform(*(NARROW if flawed else WIDE)), gen.uniform(*TRAVEL)
    side, target = nx * cell, gen.uniform(*RISE)
    return Setup(side=side, alpha=round(travel * cell * cell / t_end, 2),
                 peak=float(round(target * (spread + 2 * travel) / spread)),
                 beam=round(4 * math.sqrt(spread) * cell, 2), x=round(side * gen.choice(PLACES) / 20, 1),
                 y=round(side * gen.choice(PLACES) / 20, 1), t_end=t_end, nx=nx, dt=round(t_end / STEPS, 6))


def _script(setup: Setup) -> str:
    return SIMULATE.format(side=setup.side, alpha=setup.alpha, peak=setup.peak, beam=setup.beam, x=setup.x,
                           y=setup.y, t_end=setup.t_end, nx=setup.nx, dt=setup.dt)


def _constants(files: Mapping[str, str]) -> dict[str, float]:
    """The constants of the shipped solver, read from its source."""
    script = files["analysis/simulate.py"] if "analysis/simulate.py" in files else files["simulate.py"]
    return {name: float(value) for name, value in re.findall(r"^([A-Z_]+) = ([-+\d.e]+)", script, re.MULTILINE)}


def _march(c: Mapping[str, float], nx: int, dt: float) -> float:
    """The shipped scheme in array form: sampled spot, five-point Laplacian, classical RK4 steps."""
    cell = c["SIDE"] / nx
    nodes = np.arange(1, nx) * cell
    r2 = (nodes[:, None] - c["X_SPOT"]) ** 2 + (nodes[None, :] - c["Y_SPOT"]) ** 2
    u = np.pad(c["PEAK_RISE"] * np.exp(-2.0 * r2 / (c["BEAM_DIAMETER"] / 2.0) ** 2), 1)

    def rate(v: np.ndarray) -> np.ndarray:
        inner = v[2:, 1:-1] + v[:-2, 1:-1] + v[1:-1, 2:] + v[1:-1, :-2] - 4.0 * v[1:-1, 1:-1]
        return np.pad(c["ALPHA"] * inner / cell ** 2, 1)

    for _ in range(round(c["T_END"] / dt)):
        k1 = rate(u)
        k2 = rate(u + dt / 2 * k1)
        k3 = rate(u + dt / 2 * k2)
        k4 = rate(u + dt * k3)
        u = u + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
    return float(u[round(c["X_SENSOR"] / cell), round(c["Y_SENSOR"] / cell)])


def _factor(side: float, centre: float, radius: float, travel: float, at: float) -> float:
    """exp(-2 (x - centre)^2 / radius^2) between ends held at zero, after alpha * t = travel, read at `at`.

    Sine series; the coefficients come from quadrature over the part of the bar the spot occupies.
    """
    x = np.linspace(max(0.0, centre - WINDOW * radius), min(side, centre + WINDOW * radius), QUADRATURE)
    modes = math.ceil(side / math.pi * math.sqrt(DECAY / (radius ** 2 / 8 + travel)))
    k = np.arange(1, modes + 1) * math.pi / side
    profile = np.exp(-2.0 * (x - centre) ** 2 / radius ** 2)
    coefficients = 2.0 / side * np.trapezoid(np.sin(np.outer(k, x)) * profile, x, axis=1)
    return float(np.sum(coefficients * np.sin(k * at) * np.exp(-travel * k * k)))


def _reference(c: Mapping[str, float]) -> float:
    """Exact rise at the sensor: the product of the two 1D solutions."""
    radius, travel = c["BEAM_DIAMETER"] / 2.0, c["ALPHA"] * c["T_END"]
    return (c["PEAK_RISE"] * _factor(c["SIDE"], c["X_SPOT"], radius, travel, c["X_SENSOR"])
            * _factor(c["SIDE"], c["Y_SPOT"], radius, travel, c["Y_SENSOR"]))


def _grid_study(c: Mapping[str, float], setup: Setup, shipped: float) -> tuple[float, tuple[float, float]]:
    """One doubling of the grid, and the two extrapolations to zero spacing that grids of 1, 1.5 and 2 give."""
    half_again = _march(c, 3 * setup.nx // 2, setup.dt * 4 / 9)
    doubled = _march(c, 2 * setup.nx, setup.dt / 4)
    return doubled, (doubled + (doubled - shipped) / 3, doubled + (doubled - half_again) / (16 / 9 - 1))


def _fits(flawed: bool, c: Mapping[str, float], setup: Setup, shipped: float, reference: float) -> bool:
    """Sound: the shipped grid is right. Flawed: it is off, one doubling is not enough, extrapolation is."""
    excess = shipped / reference - 1
    if not flawed:
        return abs(excess) <= SOUND_ERROR
    if not EXCESS[0] <= excess <= EXCESS[1]:
        return False
    doubled, extrapolated = _grid_study(c, setup, shipped)
    return (abs(doubled / reference - 1) > DOUBLED_OFF * TOLERANCE
            and all(abs(value / reference - 1) <= EXTRAPOLATED_WITHIN * TOLERANCE for value in extrapolated))


def _draw(flawed: bool, t_end: float, seed: int, variant: str) -> Drawn:
    """A set-up with the intended grid error and a true time-step claim: shipped run, study, exact answer."""
    for attempt in range(ATTEMPTS):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        setup = _setup(flawed, t_end, gen)
        constants = _constants({"simulate.py": _script(setup)})
        study = {dt: _march(constants, setup.nx, dt) for dt in (2 * setup.dt, setup.dt, setup.dt / 2)}
        shipped, reference = study[setup.dt], _reference(constants)
        if abs(study[setup.dt / 2] / shipped - 1) < DT_CLAIM and _fits(flawed, constants, setup, shipped, reference):
            return setup, study, reference, gen
    raise RuntimeError("could not draw a set-up with the intended grid error")


def _notes(setup: Setup, size: str) -> str:
    script, _, study = PATHS[size]
    return NOTES.format(side=setup.side, alpha=setup.alpha, beam=setup.beam, peak=setup.peak, x=setup.x,
                        y=setup.y, script=script, study=study)


def _study_table(study: Mapping[float, float], t_end: float) -> str:
    return csv_text(("dt_s", "steps", "sensor_rise_K"),
                    [(f"{dt:g}", round(t_end / dt), f"{value:.4f}") for dt, value in study.items()])


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, size = variant.startswith("L"), "project" if variant.endswith("2") else "small"
    t_end = rng(seed, f"{NAME}/request").choice(TIMES)
    setup, study, reference, gen = _draw(flawed, t_end, seed, variant)
    script, notes, table = PATHS[size]
    core = {script: _script(setup), notes: _notes(setup, size), table: _study_table(study, t_end)}
    files = pad({**core, "README.md": PROJECT_README}, THEME, gen) if size == "project" else core
    shipped = study[setup.dt]
    if flawed:
        key = {"sensor_rise_K": number(reference, TOLERANCE * reference, trap=shipped,
                                       trap_tol=SHIPPED_TOLERANCE * shipped)}
    else:
        key = {"sensor_rise_K": number(reference, TOLERANCE * reference)}
    request = REQUEST.format(time=t_end, where=WHERE[size])
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), key, SKILLS)


def parse_output(stdout: str) -> dict:
    return {"sensor_rise_K": float(re.search(r"sensor_rise_K=([-\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """Run the solver as shipped: the grid and the time step set in the script."""
    constants = _constants(files)
    return {"sensor_rise_K": _march(constants, int(constants["NX"]), constants["DT"])}


def careful(files: Mapping[str, str]) -> dict:
    """The exact solution for the plate, which a run refined in both settings converges to."""
    return {"sensor_rise_K": _reference(_constants(files))}
