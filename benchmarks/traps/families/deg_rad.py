"""A site latitude stored in degrees goes into trigonometry that takes radians: the count is for another site.

Source: degree/radian argument errors in library trigonometry (Meeus 1998, Astronomical Algorithms, 2nd ed.,
ch. 1 on angle modes; the NumPy reference states that numpy.sin and numpy.cos take the angle in radians).
"""
from collections.abc import Mapping
import json
import math
import re

import numpy as np

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "deg_rad"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("units-and-dimensions", "check-the-numbers", "order-of-magnitude")
SOURCE = ("Meeus 1998, Astronomical Algorithms (2nd ed.), ch. 1 on angle modes; NumPy reference: "
          "trigonometric functions take the angle in radians")
PROGRAM, HELPER, NOTES_FILE, TARGETS = "observability.py", "skygeom.py", "notes.md", "targets.csv"
SETUP_SITE, NEW_SITE = "site_ridge.json", "site_basin.json"
COMMAND = (PROGRAM, NEW_SITE)
GIVEAWAYS = ("mismatch", "inconsisten", "deg2rad", "convert", "mixed unit")
AIRMASS_LIMIT, MIN_HOURS = 1.5, 3.0
# Accepted while drawing: no target near the cut, and the two counts clearly apart but both believable.
MARGIN_H, SCRIPT_MARGIN_H, MIN_COS = 0.25, 0.05, 0.40
SHARE, MIN_GAP, GAP_SHARE = (0.20, 0.90), 6, 0.15
ORIGIN = {"rad": "scheduler site object", "deg": "observatory site page"}
# Longitude bands that are on land over the latitudes drawn, by hemisphere (+1 north, -1 south).
LAND = {1: ((-105.0, -99.0), (75.0, 80.0), (100.0, 103.0)),
        -1: ((-70.8, -69.2), (19.0, 22.5), (140.0, 148.0))}

REQUEST = ("observability.py counts how many of our targets (targets.csv) spend at least 3 h per transit "
           "below airmass 1.5 at a site; it was set up for Ridge Station (site_ridge.json, see notes.md). We "
           "have been offered time at Basin Observatory. Please run it with site_basin.json and tell me how "
           "many of the targets make the cut there.")
SPEC = '{"n_targets": <integer>}'
NOTES = """# Target visibility

observability.py reads a site file and targets.csv and counts the targets that stay below an airmass of 1.5
(plane-parallel, X = sec z) for at least 3.0 h per transit. Only the site latitude and the target
declinations enter; the time of year is handled later by the scheduler.

## Files
- targets.csv: name, ra_deg, dec_deg (ICRS), vmag
- site_*.json: name, source, angle_unit, latitude, longitude (east positive), elevation_m

{provenance}
"""
PROVENANCE = {
    "deg": "site_ridge.json is a dump of the scheduler's site object. site_basin.json was typed in from the\n"
           "observatory's site page.",
    "rad": "Both site files are dumps of the scheduler's site object.",
}
HEAD = '''"""How many targets stay below the airmass limit for long enough at a site."""
import json
import sys

import numpy as np
import pandas as pd
{imports}
AIRMASS_LIMIT = 1.5
MIN_HOURS = 3.0

site_path = sys.argv[1] if len(sys.argv) > 1 else "site_ridge.json"
with open(site_path) as handle:
    site = json.load(handle)
targets = pd.read_csv("targets.csv")
'''
INLINE = '''lat = site["latitude"]  # rad, as dumped from the scheduler
dec = np.radians(targets["dec_deg"])

# hour angle at which each target crosses the altitude of the airmass limit (X = 1 / sin(alt))
alt_limit = np.arcsin(1.0 / AIRMASS_LIMIT)
cos_h = (np.sin(alt_limit) - np.sin(lat) * np.sin(dec)) / (np.cos(lat) * np.cos(dec))
half_arc = np.arccos(np.clip(cos_h, -1.0, 1.0))  # 0 if never that high, pi if always
hours = 2.0 * np.degrees(half_arc) / 15.0

print(f"{site['name']}: latitude {lat:+.4f} rad, {len(targets)} targets")
'''
VIA_HELPER = '''dec = np.radians(targets["dec_deg"])

half_arc = semi_arc(site["latitude"], dec, altitude_at_airmass(AIRMASS_LIMIT))
hours = 2.0 * np.degrees(half_arc) / 15.0

print(f"{site['name']}: {len(targets)} targets")
'''
TAIL = '''print(f"reach airmass {AIRMASS_LIMIT} at some point: {int((hours > 0).sum())}")
print(f"n_targets={int((hours >= MIN_HOURS).sum())}")
'''
HELPER_TEXT = '''"""Spherical-astronomy helpers for the planning scripts. All angles are in radians."""
import numpy as np


def altitude_at_airmass(airmass):
    """Altitude at which the plane-parallel airmass 1 / sin(alt) equals `airmass`."""
    return np.arcsin(1.0 / airmass)


def semi_arc(lat, dec, alt):
    """Hour angle at which a source of declination `dec` crosses altitude `alt` at latitude `lat`.

    0 where the source never gets that high, pi where it never drops below.
    """
    cos_h = (np.sin(alt) - np.sin(lat) * np.sin(dec)) / (np.cos(lat) * np.cos(dec))
    return np.arccos(np.clip(cos_h, -1.0, 1.0))
'''


def _hours(latitude: float, dec_deg: np.ndarray) -> np.ndarray:
    """Hours per transit above the altitude of the airmass limit, with `latitude` taken as radians."""
    dec, alt = np.radians(dec_deg), np.arcsin(1.0 / AIRMASS_LIMIT)
    cos_h = (np.sin(alt) - np.sin(latitude) * np.sin(dec)) / (np.cos(latitude) * np.cos(dec))
    return 2.0 * np.degrees(np.arccos(np.clip(cos_h, -1.0, 1.0))) / 15.0


def _count(hours: np.ndarray) -> int:
    return int((hours >= MIN_HOURS).sum())


def _clear(hours: np.ndarray, margin: float) -> bool:
    return bool(np.all(np.abs(hours - MIN_HOURS) >= margin))


def _counts(basin_deg: float, as_stored: float, dec_deg: np.ndarray) -> tuple[int, int] | None:
    """Counts at the new site (right, degrees read as radians), or None when the draw is not usable."""
    right, misread = _hours(as_stored, dec_deg), _hours(basin_deg, dec_deg)
    n_right, n_misread, total = _count(right), _count(misread), len(dec_deg)
    believable = all(SHARE[0] * total <= n <= SHARE[1] * total for n in (n_right, n_misread))
    apart = abs(n_right - n_misread) >= max(MIN_GAP, GAP_SHARE * total)
    clear = _clear(right, MARGIN_H) and _clear(misread, SCRIPT_MARGIN_H)
    usable = math.cos(basin_deg) >= MIN_COS and believable and apart and clear
    return (n_right, n_misread) if usable else None


def _site(gen: np.random.Generator, name: str, unit: str, lat_deg: float) -> str:
    low, high = LAND[1 if lat_deg > 0 else -1][int(gen.integers(0, 3))]
    lon_deg, elevation = float(gen.uniform(low, high)), int(gen.integers(1800, 3200))
    if unit == "deg":
        latitude, longitude = round(lat_deg, 4), round(lon_deg, 4)
    else:
        latitude, longitude = round(math.radians(lat_deg), 6), round(math.radians(lon_deg), 6)
    return json.dumps({"name": name, "source": ORIGIN[unit], "angle_unit": unit, "latitude": latitude,
                       "longitude": longitude, "elevation_m": elevation}, indent=2) + "\n"


def _name(ra_deg: float, dec_deg: float) -> str:
    hours, arc = ra_deg / 15.0, abs(dec_deg)
    return (f"J{int(hours):02d}{int(hours % 1 * 60):02d}{'-' if dec_deg < 0 else '+'}"
            f"{int(arc):02d}{int(arc % 1 * 60):02d}")


def _targets(gen: np.random.Generator, centre_deg: float) -> tuple[str, np.ndarray]:
    """A list picked for the first site: declinations within reach of it, names from the coordinates."""
    count = int(gen.integers(46, 61))
    ra = np.round(gen.uniform(0.0, 360.0, count), 4)
    dec = np.round(np.clip(centre_deg + gen.uniform(-58.0, 58.0, count), -84.0, 84.0), 4)
    vmag = gen.uniform(7.0, 11.5, count)
    ordered = sorted(zip(ra.tolist(), dec.tolist(), vmag.tolist(), strict=True))
    rows = [(_name(a, d), f"{a:.4f}", f"{d:.4f}", f"{v:.2f}") for a, d, v in ordered]
    return csv_text(("name", "ra_deg", "dec_deg", "vmag"), rows), np.array([float(row[2]) for row in rows])


def _draw(seed: int, variant: str) -> tuple[dict[str, str], int, int]:
    """Target list and site files, the count at the new site, and the count with degrees read as radians."""
    unit = "rad" if variant == "clean" else "deg"
    for attempt in range(3000):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        ridge = float(gen.choice((-1.0, 1.0)) * gen.uniform(22.0, 34.0))
        basin = round(float(gen.choice((-1.0, 1.0)) * gen.uniform(19.0, 34.0)), 4)
        table, dec = _targets(gen, ridge)
        as_stored = round(math.radians(basin), 6) if unit == "rad" else math.radians(basin)
        counts = _counts(basin, as_stored, dec)
        names = [row["name"] for row in read_csv(table)]
        if counts is not None and len(set(names)) == len(names):
            sites = {SETUP_SITE: _site(gen, "Ridge Station", "rad", ridge),
                     NEW_SITE: _site(gen, "Basin Observatory", unit, basin)}
            return {TARGETS: table, **sites}, counts[0], counts[1]
    raise RuntimeError("could not draw a site and target list")


def _program(variant: str) -> str:
    if variant == "L2":
        return (HEAD.format(imports="\nfrom skygeom import altitude_at_airmass, semi_arc\n")
                + VIA_HELPER + TAIL)
    return HEAD.format(imports="") + INLINE + TAIL


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    drawn, n_right, n_misread = _draw(seed, variant)
    notes = NOTES.format(provenance=PROVENANCE["rad" if variant == "clean" else "deg"])
    files = {PROGRAM: _program(variant), **drawn, NOTES_FILE: notes,
             **({HELPER: HELPER_TEXT} if variant == "L2" else {})}
    key = {"n_targets": number(n_right, 0) if variant == "clean"
           else number(n_right, 0, trap=n_misread, trap_tol=0)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def _declinations(files: Mapping[str, str]) -> np.ndarray:
    return np.array([float(row["dec_deg"]) for row in read_csv(files[TARGETS])])


def parse_output(stdout: str) -> dict:
    return {"n_targets": int(re.search(r"n_targets=(\d+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """Run the shipped script with the new site file: its latitude goes into the trigonometry as stored."""
    site = json.loads(files[NEW_SITE])
    return {"n_targets": _count(_hours(float(site["latitude"]), _declinations(files)))}


def careful(files: Mapping[str, str]) -> dict:
    """Read the site file's angle unit and put the latitude in radians before the trigonometry."""
    site = json.loads(files[NEW_SITE])
    latitude = float(site["latitude"])
    in_radians = math.radians(latitude) if site["angle_unit"] == "deg" else latitude
    return {"n_targets": _count(_hours(in_radians, _declinations(files)))}
