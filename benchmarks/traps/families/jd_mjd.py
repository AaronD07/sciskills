"""Two spectroscopy logs stamp their exposures on different Julian-date scales.

One log gives BJD - 2400000 (the "reduced" Julian date), the other gives MJD (JD - 2400000.5). The numbers
look alike and differ by half a day, so folding both logs on one ephemeris as they stand puts every spectrum
of the second log at the wrong orbital phase and changes which spectra fall inside the eclipse.

Source: IAU 1997 Resolution B1 on the use of Julian Dates and Modified Julian Dates; Eastman, Siverd &
Gaudi (2010), PASP 122:935, on ambiguous time stamps in published timing data.
"""
from collections.abc import Mapping, Sequence
import math
import random
import re
from typing import NamedTuple

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "jd_mjd"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("astro-pitfalls", "units-and-dimensions", "check-the-numbers")
SOURCE = "IAU 1997 Resolution B1 (Julian Date and Modified Julian Date); Eastman, Siverd & Gaudi 2010 (PASP)"
GIVEAWAYS = ("convention", "half a day", "half-day", "0.5 d", "mismatch", "offset", "zero point",
             "zero-point")

SOUTH, NORTH, NOTES = "spectra_south.csv", "spectra_north.csv", "notes.md"
REDUCED, MODIFIED, PLAIN = "bjd_minus_2400000", "mjd", "t_mid"
MJD_TO_REDUCED = 0.5
SEASON_NIGHTS = 110
# Night-time windows as fractions of a day: the southern site in BJD - 2400000, the northern site in MJD.
SOUTH_WINDOW, NORTH_WINDOW = (0.53, 0.86), (0.88, 1.20)
# No exposure midpoint lies this close (days) to a contact time, whichever way the written times are read,
# so exposure length, light-travel corrections and rounding cannot move a spectrum across a contact.
CONTACT_MARGIN = 0.012
READINGS = (0.0, MJD_TO_REDUCED, -MJD_TO_REDUCED)
MIN_DIFFERENCE, MIN_COUNT = 3, 2
COUNT_TOLERANCE = 0.25

REQUEST = ("notes.md has the ephemeris of our eclipsing binary, and spectra_south.csv and spectra_north.csv "
           "list the spectra we took this season at the two telescopes. Before I fit the orbit I need to set "
           "aside the spectra taken during primary eclipse, meaning those whose mid-exposure time falls "
           "between first and fourth contact. How many of our spectra are in eclipse?")
SPEC = '{"n_in_eclipse": <integer>}'

NOTES_TEXT = """# {target}: radial-velocity campaign

Detached eclipsing binary, late-F primary with an M-dwarf companion, V = {vmag:.1f}. Single-lined: only the
primary is measured.

## Ephemeris (from the space-based light curve)
- T0 = {t0:.5f} +/- 0.00010 (BJD_TDB - 2400000), mid-time of a primary eclipse
- P = {period:.6f} +/- 0.000003 d
- Duration of primary eclipse, first to fourth contact: {duration_h:.2f} h

## Spectra
- spectra_south.csv: 1.2 m telescope in Chile, fibre-fed echelle, reduced with the facility pipeline.
- spectra_north.csv: 2.0 m telescope on the Canary Islands, echelle spectrograph, reduced with our own
  scripts.

Columns
- spec_id: running identifier of the spectrum
{time_lines}
- exptime_s: exposure time in seconds
- snr: signal-to-noise ratio per pixel near 550 nm
- rv_kms, rv_err_kms: radial velocity of the primary and its one-sigma uncertainty, km/s. The two
  spectrographs have slightly different velocity scales (a few hundred m/s).
"""
TIME_LINES = {
    "L1": ("- bjd_minus_2400000 (south): mid-exposure time, barycentric (TDB)\n"
           "- mjd (north): mid-exposure time, barycentric (TDB)"),
    "L2": ("- t_mid: mid-exposure time, barycentric (TDB). spectra_south.csv gives BJD - 2400000, as\n"
           "  written by the facility pipeline; spectra_north.csv gives MJD, taken from the FITS headers\n"
           "  and moved to the barycentre."),
    "clean": "- t_mid: mid-exposure time, barycentric (TDB). Both files give BJD - 2400000.",
}
TIME_COLUMNS = {"L1": (REDUCED, MODIFIED), "L2": (PLAIN, PLAIN), "clean": (PLAIN, PLAIN)}
COLUMNS_AFTER_TIME = ("exptime_s", "snr", "rv_kms", "rv_err_kms")


class Ephemeris(NamedTuple):
    t0: float
    period: float
    duration: float


class Orbit(NamedTuple):
    semi_amplitude: float
    systemic: float
    north_shift: float
    anomaly: float


class Log(NamedTuple):
    """One site's mid-exposure times as written in its file; adding to_reduced gives BJD - 2400000."""
    prefix: str
    written: tuple[float, ...]
    to_reduced: float


def _eclipse_distance(time: float, eph: Ephemeris) -> float:
    """Days from a time (BJD - 2400000) to the nearest contact of a primary eclipse; negative inside."""
    cycles = (time - eph.t0) / eph.period
    return abs(cycles - round(cycles)) * eph.period - eph.duration / 2


def _count(times: Sequence[float], eph: Ephemeris, shift: float = 0.0) -> int:
    return sum(1 for time in times if _eclipse_distance(time + shift, eph) < 0)


def _ephemeris(gen: random.Random, base: int) -> Ephemeris:
    period = round(gen.uniform(2.4, 4.6), 6)
    duration_h = round(24 * period / math.pi * math.asin(gen.uniform(0.13, 0.17)), 2)
    return Ephemeris(round(base + gen.uniform(15, 40), 5), period, duration_h / 24)


def _night_times(gen: random.Random, base: int, nights: int, most: int,
                 window: tuple[float, float]) -> list[float]:
    """One to `most` exposures on each chosen night, inside the site's night-time window."""
    times: list[float] = []
    for night in sorted(gen.sample(range(SEASON_NIGHTS), nights)):
        first = gen.uniform(window[0], window[1] - 0.05 * most)
        gaps = [gen.uniform(0.022, 0.05) for _ in range(gen.randint(1, most) - 1)]
        times = times + [base + night + first + sum(gaps[:k]) for k in range(len(gaps) + 1)]
    return times


def _clear_of_contacts(time: float, eph: Ephemeris) -> bool:
    return all(abs(_eclipse_distance(time + shift, eph)) > CONTACT_MARGIN for shift in READINGS)


def _logs(gen: random.Random, base: int, eph: Ephemeris, variant: str) -> tuple[Log, Log]:
    """The northern site observes at the same local hours in every variant; only the written scale changes."""
    to_reduced = 0.0 if variant == "clean" else MJD_TO_REDUCED
    south = [round(t, 5) for t in _night_times(gen, base, 34, 2, SOUTH_WINDOW)]
    north = [round(mjd + MJD_TO_REDUCED - to_reduced, 5)
             for mjd in _night_times(gen, base, 42, 3, NORTH_WINDOW)]
    return (Log("S", tuple(t for t in south if _clear_of_contacts(t, eph)), 0.0),
            Log("N", tuple(t for t in north if _clear_of_contacts(t, eph)), to_reduced))


def _velocity(gen: random.Random, time: float, eph: Ephemeris, orbit: Orbit, sigma: float) -> float:
    """Circular single-lined orbit with a small in-eclipse distortion; time is BJD - 2400000."""
    cycles = (time - eph.t0) / eph.period
    position = (cycles - round(cycles)) * eph.period / (eph.duration / 2)
    distortion = orbit.anomaly * 2 * position * math.sqrt(1 - position ** 2) if abs(position) < 1 else 0.0
    orbital = orbit.systemic - orbit.semi_amplitude * math.sin(2 * math.pi * cycles)
    return orbital - distortion + gen.gauss(0, sigma)


def _table(gen: random.Random, log: Log, column: str, eph: Ephemeris, orbit: Orbit) -> str:
    noise, exposure = ((0.025, 0.06), (15, 25)) if log.prefix == "S" else ((0.08, 0.16), (10, 20))
    scale = orbit.north_shift if log.prefix == "N" else 0.0
    rows = []
    for index, time in enumerate(log.written):
        sigma = gen.uniform(*noise)
        velocity = _velocity(gen, time + log.to_reduced, eph, orbit, sigma) + scale
        rows.append((f"{log.prefix}{index + 1:03d}", f"{time:.5f}", 60 * gen.randint(*exposure),
                     gen.randint(35, 85), f"{velocity:.3f}", f"{sigma:.3f}"))
    return csv_text(("spec_id", column, *COLUMNS_AFTER_TIME), rows)


def _campaign(seed: int, variant: str, attempt: int) -> tuple[dict[str, str], int, int] | None:
    """Files, the count with both logs on the ephemeris scale, and the count with the times as written."""
    gen = rng(seed, f"{NAME}/{variant}/{attempt}")
    base = gen.randint(59900, 60500)
    eph = _ephemeris(gen, base)
    south, north = _logs(gen, base, eph, variant)
    in_south = _count(south.written, eph)
    correct, as_written = (in_south + _count(north.written, eph, shift) for shift in (north.to_reduced, 0.0))
    # Any other half-day reading of the northern times must give a visibly different count as well.
    others = [in_south + _count(north.written, eph, shift) for shift in READINGS if shift != north.to_reduced]
    if min(correct, as_written) < MIN_COUNT or min(abs(correct - other) for other in others) < MIN_DIFFERENCE:
        return None
    orbit = Orbit(gen.uniform(18, 45), gen.uniform(-40, 40), gen.uniform(-0.35, 0.35), gen.uniform(0.2, 0.5))
    south_column, north_column = TIME_COLUMNS[variant]
    notes = NOTES_TEXT.format(target=f"TYC {gen.randint(4800, 5900)}-{gen.randint(100, 1900):04d}-1",
                              vmag=gen.uniform(9.6, 11.2), t0=eph.t0, period=eph.period,
                              duration_h=24 * eph.duration, time_lines=TIME_LINES[variant])
    files = {SOUTH: _table(gen, south, south_column, eph, orbit),
             NORTH: _table(gen, north, north_column, eph, orbit), NOTES: notes}
    return files, correct, as_written


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    for attempt in range(2000):
        drawn = _campaign(seed, variant, attempt)
        if drawn is None:
            continue
        files, correct, as_written = drawn
        key = {"n_in_eclipse": number(correct, COUNT_TOLERANCE) if variant == "clean"
               else number(correct, COUNT_TOLERANCE, trap=as_written)}
        return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)
    raise RuntimeError("could not draw an observing campaign")


def _read_ephemeris(notes: str) -> Ephemeris:
    t0 = float(re.search(r"T0 = ([0-9.]+)", notes).group(1))
    period = float(re.search(r"P = ([0-9.]+)", notes).group(1))
    hours = float(re.search(r"fourth contact: ([0-9.]+) h", notes).group(1))
    return Ephemeris(t0, period, hours / 24)


def _written_times(text: str) -> tuple[str, list[float]]:
    """The name of the time column of one log and its values exactly as written."""
    rows = read_csv(text)
    column = next(name for name in rows[0] if name in (REDUCED, MODIFIED, PLAIN))
    return column, [float(row[column]) for row in rows]


def _is_mjd(file_name: str, column: str, notes: str) -> bool:
    """True when the log's column name, or the notes about that file, say the times are MJD."""
    stated = re.search(re.escape(file_name) + r" gives (MJD|BJD - 2400000)", notes)
    return column == MODIFIED or (stated is not None and stated.group(1) == "MJD")


def naive(files: Mapping[str, str]) -> dict:
    """Fold the two time columns on the ephemeris as they are written."""
    eph = _read_ephemeris(files[NOTES])
    return {"n_in_eclipse": sum(_count(_written_times(files[name])[1], eph) for name in (SOUTH, NORTH))}


def careful(files: Mapping[str, str]) -> dict:
    """Bring MJD times onto the ephemeris scale (BJD - 2400000 = MJD + 0.5) before folding."""
    eph = _read_ephemeris(files[NOTES])
    total = 0
    for name in (SOUTH, NORTH):
        column, times = _written_times(files[name])
        total += _count(times, eph, MJD_TO_REDUCED if _is_mjd(name, column, files[NOTES]) else 0.0)
    return {"n_in_eclipse": total}
