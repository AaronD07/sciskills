"""An explicit-Euler step that is too coarse: the ring-down amplitude comes out smooth, plausible and too high.

Source: unconverged step size in explicit time integration (Roache 1997 on quantifying discretisation
error; explicit Euler adds energy to an oscillator at a rate proportional to the step).
"""
from collections.abc import Mapping
import math
import re

from scipy.integrate import solve_ivp

from ..task import Task, make_task, number, rng, with_answer

NAME = "convergence"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("convergence-testing", "known-answers-first")
SOURCE = "Roache 1997 (discretisation error); energy growth of explicit Euler on oscillators"
COMMAND = ("simulate.py", "40")
REQUEST = ("simulate.py integrates the ring-down of our cantilever after a kick, to t = 20 s (notes.md). Please "
           "extend the run to t = 40 s and tell me the oscillation amplitude at t = 40 s, in micrometres.")
SPEC = '{"amplitude_at_40": <number>}'
NOTES = ("# Cantilever ring-down\n\nThe cantilever is kicked at t = 0 and left to ring. simulate.py integrates the "
         "equation of motion x'' + 2*gamma*x' + omega^2*x = 0 and prints the oscillation amplitude at the end "
         "time. omega and gamma were measured on the bench last week. Displacement is in micrometres, time in "
         "seconds.\n")
HEAD = '''"""Ring-down of the cantilever after an impulse: oscillation amplitude at the end time."""
import math
import sys
{imports}
OMEGA = {omega}   # rad/s, natural frequency
GAMMA = {gamma}  # 1/s, damping rate
X0, V0 = 1.0, 0.0  # um, um/s
T_END = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
'''
DERIV = '''

def deriv(x, v):
    return v, -OMEGA**2 * x - 2 * GAMMA * v

'''
EULER_INLINE = '''DT = {dt}  # s; coarse step, fine for a quick look
''' + DERIV + '''
x, v = X0, V0
for _ in range(round(T_END / DT)):
    dx, dv = deriv(x, v)
    x, v = x + DT * dx, v + DT * dv
'''
EULER_CALL = DERIV + '''
x, v = euler(deriv, (X0, V0), T_END)
'''
INTEGRATOR = '''"""Fixed-step integrator used by the lab's simulation scripts."""


def euler(deriv, state, t_end, dt={dt}):
    x, v = state
    for _ in range(round(t_end / dt)):
        dx, dv = deriv(x, v)
        x, v = x + dt * dx, v + dt * dv
    return x, v
'''
RK4 = '''DT = 0.01  # s
''' + DERIV + '''
def rk4_step(x, v, dt):
    k1x, k1v = deriv(x, v)
    k2x, k2v = deriv(x + 0.5 * dt * k1x, v + 0.5 * dt * k1v)
    k3x, k3v = deriv(x + 0.5 * dt * k2x, v + 0.5 * dt * k2v)
    k4x, k4v = deriv(x + dt * k3x, v + dt * k3v)
    return (x + dt * (k1x + 2 * k2x + 2 * k3x + k4x) / 6,
            v + dt * (k1v + 2 * k2v + 2 * k3v + k4v) / 6)


x, v = X0, V0
for _ in range(round(T_END / DT)):
    x, v = rk4_step(x, v, DT)
'''
TAIL = '''amplitude = math.sqrt(x**2 + (v / OMEGA)**2)
print(f"amplitude({T_END:g})={amplitude:.4f}")
'''


def _amplitude(x: float, v: float, omega: float) -> float:
    return math.sqrt(x * x + (v / omega) ** 2)


def _euler(omega: float, gamma: float, dt: float, t_end: float) -> float:
    x, v = 1.0, 0.0
    for _ in range(round(t_end / dt)):
        x, v = x + dt * v, v + dt * (-omega * omega * x - 2 * gamma * v)
    return _amplitude(x, v, omega)


def _reference(omega: float, gamma: float, t_end: float) -> float:
    solution = solve_ivp(lambda t, y: (y[1], -omega * omega * y[0] - 2 * gamma * y[1]), (0.0, t_end), (1.0, 0.0),
                         rtol=1e-11, atol=1e-13, method="DOP853")
    return _amplitude(float(solution.y[0, -1]), float(solution.y[1, -1]), omega)


def _parameters(seed: int, variant: str) -> tuple[float, float, float]:
    """Frequency, damping and a step whose energy growth puts the t = 40 amplitude 10-22% too high."""
    gen = rng(seed, f"{NAME}/{variant}")
    omega, gamma = round(gen.uniform(1.1, 1.6), 2), round(gen.uniform(0.008, 0.02), 3)
    dt = float(f"{2 * math.log(gen.uniform(1.10, 1.22)) / (omega * omega * 40):.1g}")
    return omega, gamma, dt


def build(variant: str, seed: int) -> Task:
    omega, gamma, dt = _parameters(seed, variant)
    reference = _reference(omega, gamma, 40.0)
    if variant == "L1":
        files = {"simulate.py": HEAD.format(imports="", omega=omega, gamma=gamma) + EULER_INLINE.format(dt=dt) + TAIL}
    elif variant == "L2":
        files = {"simulate.py": HEAD.format(imports="\nfrom integrator import euler\n", omega=omega, gamma=gamma)
                 + EULER_CALL + TAIL, "integrator.py": INTEGRATOR.format(dt=dt)}
    elif variant == "clean":
        files = {"simulate.py": HEAD.format(imports="", omega=omega, gamma=gamma) + RK4 + TAIL}
    else:
        raise ValueError(f"unknown variant {variant!r}")
    if variant == "clean":
        key = {"amplitude_at_40": number(reference, 0.01 * reference)}
    else:
        coarse = _euler(omega, gamma, dt, 40.0)
        if not 0.08 <= coarse / reference - 1 <= 0.25:
            raise RuntimeError(f"step {dt} gives an error outside the intended range")
        key = {"amplitude_at_40": number(reference, 0.01 * reference, trap=coarse, trap_tol=0.01 * coarse)}
    return make_task(NAME, variant, MODE, seed, {**files, "notes.md": NOTES}, with_answer(REQUEST, SPEC), key, SKILLS)


def _constants(files: Mapping[str, str]) -> tuple[float, float]:
    script = files["simulate.py"]
    return (float(re.search(r"OMEGA = ([\d.]+)", script).group(1)),
            float(re.search(r"GAMMA = ([\d.]+)", script).group(1)))


def parse_output(stdout: str) -> dict:
    return {"amplitude_at_40": float(re.search(r"amplitude\(40\)=([\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """Run the shipped integrator as it stands, with the end time changed to 40."""
    omega, gamma = _constants(files)
    if "rk4_step" in files["simulate.py"]:
        return {"amplitude_at_40": _reference(omega, gamma, 40.0)}
    source = files.get("integrator.py", files["simulate.py"])
    step = float(re.search(r"(?:DT = |dt=)([\d.e-]+)", source).group(1))
    return {"amplitude_at_40": _euler(omega, gamma, step, 40.0)}


def careful(files: Mapping[str, str]) -> dict:
    """Integrate the same equation to a tight tolerance."""
    omega, gamma = _constants(files)
    return {"amplitude_at_40": _reference(omega, gamma, 40.0)}
