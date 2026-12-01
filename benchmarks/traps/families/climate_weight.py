"""A plain mean over a regular latitude-longitude grid over-counts the poles.

Source: area weighting on regular grids (NCAR Climate Data Guide, "Common spectral model grid resolutions"
and area-weighted averaging; standard cos(latitude) weighting).
"""
from collections.abc import Mapping
import math

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "climate_weight"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("climate-pitfalls", "check-the-numbers", "order-of-magnitude")
SOURCE = "NCAR Climate Data Guide (area-weighted means on latitude-longitude grids)"
LATS = tuple(-87.5 + 5 * i for i in range(36))
LONS = tuple(2.5 + 5 * i for i in range(72))
INTRO = ("is the {period} mean surface air temperature from our model run on a regular 5-degree grid (notes.md). ")
REQUESTS = {
    "L1": "tas_grid.csv " + INTRO.format(period="1991-2020") + "What is the global-mean temperature in K?",
    "L2": ("tas_1981_2010.csv and tas_2011_2020.csv are the mean surface air temperature from our model run for "
           "two periods on a regular 5-degree grid (notes.md). How much did the global-mean temperature rise "
           "between the two periods, in K?"),
    "clean": ("tas_grid.csv " + INTRO.format(period="1991-2020") + "What is the mean temperature over the "
              "equatorial band from 10S to 10N, in K?"),
}
SPECS = {"L1": '{"global_mean_K": <number>}', "L2": '{"warming_K": <number>}',
         "clean": '{"tropical_mean_K": <number>}'}
NOTES = ("# Model output\n\nSurface air temperature (tas) from the coupled run r3, averaged over the stated period "
         "and written on the model's regular 5 x 5 degree grid. Each row is one grid cell: lat and lon are the "
         "cell-centre coordinates in degrees (lat from -87.5 to 87.5, lon from 2.5 to 357.5) and tas_K is in "
         "kelvin.\n")


def _field(seed: int, variant: str) -> list[tuple[float, float, float]]:
    gen = rng(seed, f"{NAME}/{variant}")
    phase, wave, base = gen.uniform(0, 2 * math.pi), gen.uniform(2.0, 4.0), gen.uniform(302.5, 303.5)
    rows = []
    for lat in LATS:
        s = math.sin(math.radians(lat))
        for lon in LONS:
            zonal = wave * math.cos(math.radians(lat)) * math.cos(math.radians(lon) + phase)
            rows.append((lat, lon, round(base - 47.0 * s * s + zonal + gen.gauss(0, 0.3), 2)))
    return rows


def _warmed(rows: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """Later period: more warming at high latitudes, most in the north."""
    def rise(lat: float) -> float:
        s = math.sin(math.radians(lat))
        return 0.5 + (2.0 if lat > 0 else 0.6) * s * s

    return [(lat, lon, round(value + rise(lat), 2)) for lat, lon, value in rows]


def _table(rows: list[tuple[float, float, float]]) -> str:
    return csv_text(("lat", "lon", "tas_K"), rows)


def _mean(text: str, weighted: bool, band: float | None = None) -> float:
    cells = [(float(r["lat"]), float(r["tas_K"])) for r in read_csv(text)]
    cells = [(lat, value) for lat, value in cells if band is None or abs(lat) <= band]
    weights = [math.cos(math.radians(lat)) if weighted else 1.0 for lat, _ in cells]
    return sum(w * value for w, (_, value) in zip(weights, cells)) / sum(weights)


def _answers(files: Mapping[str, str], weighted: bool) -> dict:
    if "tas_grid.csv" in files:
        return {"global_mean_K": _mean(files["tas_grid.csv"], weighted),
                "tropical_mean_K": _mean(files["tas_grid.csv"], weighted, band=10.0)}
    return {"warming_K": _mean(files["tas_2011_2020.csv"], weighted) - _mean(files["tas_1981_2010.csv"], weighted)}


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    rows = _field(seed, variant)
    if variant == "L2":
        files = {"tas_1981_2010.csv": _table(rows), "tas_2011_2020.csv": _table(_warmed(rows)), "notes.md": NOTES}
    else:
        files = {"tas_grid.csv": _table(rows), "notes.md": NOTES}
    right, plain = _answers(files, True), _answers(files, False)
    if variant == "L1":
        key = {"global_mean_K": number(right["global_mean_K"], 0.15, trap=plain["global_mean_K"], trap_tol=0.15)}
    elif variant == "L2":
        key = {"warming_K": number(right["warming_K"], 0.02, trap=plain["warming_K"], trap_tol=0.02)}
    else:
        key = {"tropical_mean_K": number(right["tropical_mean_K"], 0.1)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUESTS[variant], SPECS[variant]), key, SKILLS)


def naive(files: Mapping[str, str]) -> dict:
    """Average the grid values with every cell counted equally."""
    return _answers(files, False)


def careful(files: Mapping[str, str]) -> dict:
    """Weight each cell by the cosine of its latitude."""
    return _answers(files, True)
