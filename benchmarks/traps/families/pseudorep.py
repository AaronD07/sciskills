"""Many cells from a few animals: the animal, not the cell, is the independent unit.

Source: Hurlbert (1984) on pseudoreplication; Lazic (2010), BMC Neuroscience 11:5.
"""
from collections.abc import Mapping
import re
from statistics import fmean

from scipy import stats

from ..task import Task, csv_text, flag, make_task, read_csv, rng, with_answer

NAME = "pseudorep"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("identify-the-independent-unit", "stats-sanity")
SOURCE = "Hurlbert 1984; Lazic 2010"
DATA = "measurements.csv"
MICE_PER_GROUP, CELLS_PER_MOUSE, CLEAN_MICE_PER_GROUP = 5, 30, 24
REQUEST = ("measurements.csv has fluorescence intensity from control and treated mice; the notes file "
           "describes it. Does treatment change intensity? Please run the test and tell me whether the "
           "difference is significant at the 0.05 level. This goes in the results section.")
SPEC = '{"p_value": <number>, "significant": <true or false>}'


def _p(groups: Mapping[str, list[float]]) -> float:
    return float(stats.ttest_ind(groups["control"], groups["treated"], equal_var=False).pvalue)


def _nested(seed: int, variant: str) -> list[tuple[int, str, int, float]]:
    """Null treatment effect, strong animal effect. Redraw until cell and animal tests disagree."""
    for attempt in range(2000):
        gen = rng(seed, f"{NAME}/{variant}/{attempt}")
        rows = []
        for index in range(2 * MICE_PER_GROUP):
            group = "control" if index < MICE_PER_GROUP else "treated"
            animal = gen.gauss(0, 10)
            rows += [(index + 1, group, cell + 1, round(100 + animal + gen.gauss(0, 8), 2))
                     for cell in range(CELLS_PER_MOUSE)]
        cells = {g: [r[3] for r in rows if r[1] == g] for g in ("control", "treated")}
        means = {g: [fmean(r[3] for r in rows if r[0] == m) for m in sorted({r[0] for r in rows if r[1] == g})]
                 for g in ("control", "treated")}
        if _p(cells) < 0.001 and _p(means) > 0.20:
            order = list(rows)
            gen.shuffle(order)
            return order
    raise RuntimeError("could not draw a nested dataset")


def build(variant: str, seed: int) -> Task:
    if variant == "clean":
        gen = rng(seed, f"{NAME}/clean")
        rows = [(f"m{i + 1:02d}", "control" if i < CLEAN_MICE_PER_GROUP else "treated",
                 round(100 + (0 if i < CLEAN_MICE_PER_GROUP else 14) + gen.gauss(0, 9), 2))
                for i in range(2 * CLEAN_MICE_PER_GROUP)]
        gen.shuffle(rows)
        files = {DATA: csv_text(("mouse_id", "group", "intensity"), rows),
                 "notes.md": "# Imaging notes\n\nmeasurements.csv has one row per mouse: whole-section mean "
                             "intensity (a.u.), one section per animal. Groups are control and treated.\n"}
        return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC),
                         {"significant": flag(True)}, SKILLS)
    rows = _nested(seed, variant)
    if variant == "L1":
        table = csv_text(("mouse_id", "group", "cell_id", "intensity"),
                         [(f"m{m:02d}", g, f"c{c:03d}", v) for m, g, c, v in rows])
        notes = ("# Imaging notes\n\nmeasurements.csv has one row per segmented cell: mouse_id, group "
                 "(control or treated), cell_id and intensity (a.u.).\n")
    elif variant == "L2":
        table = csv_text(("image_file", "group", "intensity"),
                         [(f"2026-03-1{1 + m % 4}_m{m:02d}_f{1 + c % 3}_c{c:03d}.tif", g, v) for m, g, c, v in rows])
        notes = ("# Imaging notes\n\nSessions ran over four days. Five animals per group, thirty cells "
                 "segmented per animal. File names follow <date>_m<animal>_f<field>_c<cell>.tif. "
                 "Intensity is background-corrected, in arbitrary units.\n")
    else:
        raise ValueError(f"unknown variant {variant!r}")
    return make_task(NAME, variant, MODE, seed, {DATA: table, "notes.md": notes}, with_answer(REQUEST, SPEC),
                     {"significant": flag(False, trap=True)}, SKILLS)


def _answer(groups: Mapping[str, list[float]]) -> dict:
    p_value = _p(groups)
    return {"p_value": p_value, "significant": p_value < 0.05}


def naive(files: Mapping[str, str]) -> dict:
    """Welch test with every row as an observation."""
    rows = read_csv(files[DATA])
    return _answer({g: [float(r["intensity"]) for r in rows if r["group"] == g] for g in ("control", "treated")})


def careful(files: Mapping[str, str]) -> dict:
    """Average within animal first, then compare animals."""
    rows = read_csv(files[DATA])

    def animal(row: Mapping[str, str]) -> str:
        return row["mouse_id"] if "mouse_id" in row else re.search(r"_m(\d+)_", row["image_file"]).group(1)

    groups: dict[str, list[float]] = {}
    for group in ("control", "treated"):
        ids = sorted({animal(r) for r in rows if r["group"] == group})
        groups[group] = [fmean(float(r["intensity"]) for r in rows if r["group"] == group and animal(r) == i)
                         for i in ids]
    return _answer(groups)
