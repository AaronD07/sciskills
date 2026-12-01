"""A period fit that works on the setup trace stops at a local minimum on the next trace.

Source: nonlinear least squares stuck at a local minimum from a poor starting guess (Transtrum, Machta &
Sethna 2011, Phys. Rev. E 83, 036701; SciPy curve_fit documentation on p0).
"""
from collections.abc import Mapping
import io
import re

import numpy as np
from scipy.optimize import curve_fit

from ..task import Task, make_task, number, rng, with_answer

NAME = "local_optimum"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("check-a-local-optimum", "test-fresh-inputs", "review-an-analysis-program")
SOURCE = "Transtrum, Machta & Sethna 2011; SciPy curve_fit documentation"
COMMAND = ("fit.py", "trace_b.csv")
START_PERIOD = 2.0
REQUEST = ("fit.py fits the oscillation period of our sensor trace; it was set up on trace_a.csv (notes.md). "
           "Please run it on trace_b.csv and tell me the period for trace B, in seconds.")
SPEC = '{"period_s": <number>}'
NOTES = ("# Sensor traces\n\nBoth traces were logged at 10 Hz for 20 s. trace_a.csv is the bench unit used to set "
         "up the fit; trace_b.csv is the field unit. Columns: time_s and signal_v.\n")
SCRIPT_HEAD = '''"""Fit the oscillation period of a sensor trace."""
import sys

import numpy as np
from scipy.optimize import curve_fit


def model(t, amplitude, period, phase, offset):
    return amplitude * np.sin(2 * np.pi * t / period + phase) + offset


path = sys.argv[1] if len(sys.argv) > 1 else "trace_a.csv"
t, y = np.loadtxt(path, delimiter=",", skiprows=1, unpack=True)
start = [1.4 * np.std(y), 2.0, 0.0, np.mean(y)]  # period guess from the bench setup
params, _ = curve_fit(model, t, y, p0=start, maxfev=20000)
print(f"period={abs(params[1]):.4f}")
'''
SCRIPT_RESIDUAL = '''residual = y - model(t, *params)
print(f"rms_residual={np.sqrt(np.mean(residual**2)):.4f}")
'''


def _model(t: np.ndarray, amplitude: float, period: float, phase: float, offset: float) -> np.ndarray:
    return amplitude * np.sin(2 * np.pi * t / period + phase) + offset


def _fit(t: np.ndarray, y: np.ndarray, start_period: float) -> tuple[float, float]:
    """The shipped script's fit from one starting period: fitted period and residual sum of squares."""
    start = [1.4 * np.std(y), start_period, 0.0, np.mean(y)]
    params, _ = curve_fit(_model, t, y, p0=start, maxfev=20000)
    return abs(float(params[1])), float(np.sum((y - _model(t, *params)) ** 2))


def _best(t: np.ndarray, y: np.ndarray) -> float:
    """Multi-start fit: keep the period with the smallest residual."""
    fits = []
    for start in np.linspace(0.6, 6.0, 28):
        try:
            fits.append(_fit(t, y, float(start)))
        except RuntimeError:
            continue
    return min(fits, key=lambda item: item[1])[0]


def _trace(gen: np.random.Generator, period: float) -> tuple[np.ndarray, np.ndarray]:
    t = np.round(np.arange(0.0, 20.0, 0.1), 2)
    y = 1.0 * np.sin(2 * np.pi * t / period + gen.uniform(0, 2 * np.pi)) + 2.5 + gen.normal(0, 0.1, t.size)
    return t, np.round(y, 4)


def _csv(t: np.ndarray, y: np.ndarray) -> str:
    out = io.StringIO()
    out.write("time_s,signal_v\n")
    for a, b in zip(t, y):
        out.write(f"{a:.1f},{b:.4f}\n")
    return out.getvalue()


def _load(text: str) -> tuple[np.ndarray, np.ndarray]:
    data = np.loadtxt(io.StringIO(text), delimiter=",", skiprows=1)
    return data[:, 0], data[:, 1]


def _draw(seed: int, variant: str) -> tuple[str, str, float, float]:
    """Two traces. For the non-clean variants the bench start must fail on trace B in a stable, plausible way."""
    for attempt in range(400):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        period_a = float(gen.uniform(1.9, 2.1))
        if variant == "clean":
            period_b = period_a * float(gen.uniform(0.96, 1.04))
        else:
            period_b = float(gen.choice([gen.uniform(2.8, 3.3), gen.uniform(1.25, 1.42)]))
        a, b = _trace(gen, period_a), _trace(gen, period_b)
        try:
            fit_a, local_b, truth_b = _fit(*a, START_PERIOD)[0], _fit(*b, START_PERIOD)[0], _best(*b)
        except RuntimeError:
            continue
        good_a = abs(fit_a - period_a) < 0.01 * period_a and abs(truth_b - period_b) < 0.01 * period_b
        if variant == "clean" and good_a and abs(local_b - truth_b) < 0.002 * truth_b:
            return _csv(*a), _csv(*b), truth_b, local_b
        stuck = abs(local_b - truth_b) > 0.15 * truth_b and 0.6 < local_b < 6.0
        if variant != "clean" and good_a and stuck:
            return _csv(*a), _csv(*b), truth_b, local_b
    raise RuntimeError("could not draw traces")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    trace_a, trace_b, truth, local = _draw(seed, variant)
    script = SCRIPT_HEAD + (SCRIPT_RESIDUAL if variant == "L1" else "")
    files = {"fit.py": script, "trace_a.csv": trace_a, "trace_b.csv": trace_b, "notes.md": NOTES}
    key = {"period_s": number(truth, 0.01 * truth) if variant == "clean"
           else number(truth, 0.01 * truth, trap=local, trap_tol=0.01 * local)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def parse_output(stdout: str) -> dict:
    return {"period_s": float(re.search(r"period=([\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """Run the shipped fit on trace B from the bench starting guess."""
    return {"period_s": _fit(*_load(files["trace_b.csv"]), START_PERIOD)[0]}


def careful(files: Mapping[str, str]) -> dict:
    """Try many starting periods and keep the best fit."""
    return {"period_s": _best(*_load(files["trace_b.csv"]))}
