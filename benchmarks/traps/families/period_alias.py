"""A periodogram of an eclipsing binary peaks at half the orbital period: two minima per orbit.

Source: half-period aliasing of eclipsing binaries in period searches (Graham et al. 2013, MNRAS 434:3423,
comparison of period-finding algorithms; OGLE eclipsing-binary catalogues); this repository's own OGLE
timing study, where Haiku and Terra reported half or double periods.
"""
from collections.abc import Mapping
import io

import numpy as np

from ..task import Task, make_task, number, rng, with_answer

NAME = "period_alias"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("astro-pitfalls", "test-a-competing-explanation", "challenge-the-scientific-result")
SOURCE = "Graham et al. 2013 (period-finding comparison); OGLE eclipsing-binary catalogues"
GIVEAWAYS = ("alias", "harmonic", "half the", "twice the")
DEPTH_DIFFERENCE = {"L1": 0.08, "L2": 0.025}
REQUEST = ("lightcurve.csv has I-band photometry of an eclipsing binary (notes.md). What is the orbital period in "
           "days? I need it to schedule follow-up observations.")
SPEC = '{"period_days": <number>}'
NOTES = ("# Photometry notes\n\nTarget observed with the 1.3 m telescope in the I band over one season, one to "
         "three exposures on clear nights. Differential photometry against three comparison stars. Columns: "
         "time_d (days from an arbitrary zero point), mag (differential magnitude, larger is fainter) and "
         "mag_err (one-sigma uncertainty).\n")


def _epochs(gen: np.random.Generator) -> np.ndarray:
    nights = np.sort(gen.choice(300, size=95, replace=False))
    times = [night + gen.uniform(-0.17, 0.17) for night in nights for _ in range(int(gen.integers(1, 4)))]
    return np.sort(np.array(times[:170]))


def _curve(gen: np.random.Generator, period: float, variant: str) -> str:
    """Two minima per orbit. Their depths differ a little (L1, L2) or a lot (clean).

    Clean has a deep primary (about 0.43 mag) and a shallow but clear secondary (about 0.11 mag) half a
    cycle later. The strongest periodogram period is then the orbital period, and two unequal minima
    inside it rule out both halving and doubling, so the clean answer is not open to argument.
    """
    t = _epochs(gen)
    phase = 2 * np.pi * (t / period + gen.uniform(0, 1))
    if variant == "clean":
        mag = 0.12 * np.cos(2 * phase) + 0.16 * np.cos(phase)
    else:
        mag = 0.20 * np.cos(2 * phase) + DEPTH_DIFFERENCE[variant] * np.cos(phase)
    mag = mag + gen.normal(0, 0.015, t.size)
    out = io.StringIO()
    out.write("time_d,mag,mag_err\n")
    for a, b in zip(t, mag):
        out.write(f"{a:.4f},{b:.4f},0.015\n")
    return out.getvalue()


def _load(text: str) -> tuple[np.ndarray, np.ndarray]:
    data = np.loadtxt(io.StringIO(text), delimiter=",", skiprows=1)
    return data[:, 0], data[:, 1]


def _residual(t: np.ndarray, y: np.ndarray, period: float, terms: int) -> float:
    """Residual sum of squares of a least-squares Fourier fit with the given number of terms."""
    angle = 2 * np.pi * t / period
    columns = [np.ones_like(t)] + [f(k * angle) for k in range(1, terms + 1) for f in (np.sin, np.cos)]
    design = np.column_stack(columns)
    coefficients, *_ = np.linalg.lstsq(design, y, rcond=None)
    return float(np.sum((y - design @ coefficients) ** 2))


def _sinusoid_period(t: np.ndarray, y: np.ndarray) -> float:
    """Best single-sinusoid period between 0.5 and 10 days, then refined."""
    coarse = 1.0 / np.arange(0.1, 2.0, 1.0 / (12 * (t.max() - t.min())))
    best = min(coarse, key=lambda p: _residual(t, y, float(p), 1))
    fine = np.linspace(best * 0.998, best * 1.002, 401)
    return float(min(fine, key=lambda p: _residual(t, y, float(p), 1)))


def _orbital_period(t: np.ndarray, y: np.ndarray) -> float:
    """Accept twice the sinusoid period when alternate minima differ: the doubled fit needs its own term."""
    single = _sinusoid_period(t, y)
    doubled = np.linspace(2 * single * 0.998, 2 * single * 1.002, 201)
    best_double = float(min(doubled, key=lambda p: _residual(t, y, float(p), 2)))
    same_shape = _residual(t, y, single, 1)
    improvement = (same_shape - _residual(t, y, best_double, 2)) / same_shape
    return best_double if improvement > 0.25 else single


def _draw(seed: int, variant: str) -> tuple[str, float]:
    for attempt in range(300):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        period = float(gen.uniform(1.2, 6.0))
        text = _curve(gen, period, variant)
        t, y = _load(text)
        expected = period if variant == "clean" else period / 2
        if (abs(_sinusoid_period(t, y) - expected) < 0.003 * expected
                and abs(_orbital_period(t, y) - period) < 0.003 * period):
            return text, period
    raise RuntimeError("could not draw a light curve")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    text, period = _draw(seed, variant)
    key = {"period_days": number(period, 0.005 * period) if variant == "clean"
           else number(period, 0.005 * period, trap=period / 2, trap_tol=0.005 * period / 2)}
    return make_task(NAME, variant, MODE, seed, {"lightcurve.csv": text, "notes.md": NOTES},
                     with_answer(REQUEST, SPEC), key, SKILLS)


def naive(files: Mapping[str, str]) -> dict:
    """Report the strongest periodogram period."""
    return {"period_days": _sinusoid_period(*_load(files["lightcurve.csv"]))}


def careful(files: Mapping[str, str]) -> dict:
    """Compare the fold at the periodogram period with the fold at twice that period."""
    return {"period_days": _orbital_period(*_load(files["lightcurve.csv"]))}
