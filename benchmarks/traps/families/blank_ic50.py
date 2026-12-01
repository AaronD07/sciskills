"""Viability computed without subtracting the blank wells shifts the fitted IC50.

Source: missing background subtraction in plate-reader viability assays (Sebaugh 2011, Pharmaceutical
Statistics 10:128, on IC50 estimation); this repository's IC50 case in benchmarks/understanding/ic50.
"""
from collections.abc import Mapping, Sequence
import re

import numpy as np
from scipy.optimize import curve_fit

from ..task import Task, csv_text, make_task, number, read_csv, rng, with_answer

NAME = "blank_ic50"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("check-the-numbers", "paper-to-code-consistency", "teach-back")
SOURCE = "Sebaugh 2011 (IC50 estimation); blank subtraction in plate assays"
COMMAND = ("dose_response.py", "plate_2.csv")
DOSES = (0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0)
REQUEST = ("dose_response.py computes the IC50 of compound 7 from a plate; it was written for plate_1.csv "
           "(protocol.md describes the assay). Plate 2 is the replicate. Please run it on plate_2.csv and tell "
           "me the IC50 for plate 2 in uM.")
SPEC = '{"ic50_uM": <number>}'
PROTOCOL = ("# Viability assay protocol\n\nCells are seeded in 96-well plates, treated for 72 h and read on the "
            "plate reader (luminescence, arbitrary units).\n\n## Plate layout\n- blank wells: media only, no "
            "cells (six per plate)\n- vehicle wells: cells with DMSO only (six per plate)\n- compound wells: "
            "cells with compound 7 at seven doses, three wells per dose\n\nPlate files list well, role, dose_uM "
            "and signal.\n{formula}\n## Reporting\nReport the IC50 in uM from a Hill fit of viability against "
            "dose.\n")
FORMULA = "\n## Viability\nViability = (signal - mean blank) / (mean vehicle - mean blank).\n"
SCRIPT = '''"""IC50 of compound 7 from one plate: Hill fit of viability against dose."""
import sys

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit


def hill(dose, ic50, slope):
    return 1.0 / (1.0 + (dose / ic50) ** slope)


path = sys.argv[1] if len(sys.argv) > 1 else "plate_1.csv"
plate = pd.read_csv(path)
vehicle = plate.loc[plate["role"] == "vehicle", "signal"].mean()
compound = plate[plate["role"] == "compound"]
{viability}
params, _ = curve_fit(hill, compound["dose_uM"], viability, p0=[1.0, 1.0], bounds=([1e-3, 0.2], [1e3, 5.0]))
print(f"ic50_uM={{params[0]:.3f}}")
'''
RAW = 'viability = compound["signal"] / vehicle'
CORRECTED = ('blank = plate.loc[plate["role"] == "blank", "signal"].mean()\n'
             'viability = (compound["signal"] - blank) / (vehicle - blank)')


def _hill(dose: np.ndarray, ic50: float, slope: float) -> np.ndarray:
    return 1.0 / (1.0 + (dose / ic50) ** slope)


def _ic50(rows: Sequence[Mapping[str, str]], subtract: bool) -> float:
    """The shipped script's fit, with or without blank subtraction."""
    def mean(role: str) -> float:
        return float(np.mean([float(r["signal"]) for r in rows if r["role"] == role]))

    blank = mean("blank") if subtract else 0.0
    compound = [r for r in rows if r["role"] == "compound"]
    dose = np.array([float(r["dose_uM"]) for r in compound])
    viability = (np.array([float(r["signal"]) for r in compound]) - blank) / (mean("vehicle") - blank)
    params, _ = curve_fit(_hill, dose, viability, p0=[1.0, 1.0], bounds=([1e-3, 0.2], [1e3, 5.0]))
    return float(params[0])


def _plate(gen: np.random.Generator, ic50: float, slope: float) -> str:
    cells, background = 9000.0, float(gen.uniform(1700, 2300))
    rows, well = [], 0

    def add(role: str, dose: str, signal: float) -> None:
        nonlocal well
        well += 1
        rows.append((f"{'ABCDEFGH'[(well - 1) // 12]}{(well - 1) % 12 + 1}", role, dose,
                     round(signal * float(gen.normal(1.0, 0.02)), 1)))

    for _ in range(6):
        add("blank", "", background)
    for _ in range(6):
        add("vehicle", "0", background + cells)
    for dose in DOSES:
        for _ in range(3):
            add("compound", f"{dose:g}", background + cells * float(_hill(np.array(dose), ic50, slope)))
    return csv_text(("well", "role", "dose_uM", "signal"), rows)


def _draw(seed: int, variant: str) -> tuple[str, str, float, float]:
    for attempt in range(200):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        ic50, slope = float(gen.uniform(0.8, 1.3)), float(gen.uniform(0.9, 1.3))
        plates = _plate(gen, ic50, slope), _plate(gen, ic50, slope)
        rows = read_csv(plates[1])
        correct, raw = _ic50(rows, True), _ic50(rows, False)
        if abs(correct - ic50) < 0.08 * ic50 and abs(raw - correct) > 0.15 * correct:
            return plates[0], plates[1], correct, raw
    raise RuntimeError("could not draw plates")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    plate_1, plate_2, correct, raw = _draw(seed, variant)
    script = SCRIPT.format(viability=CORRECTED if variant == "clean" else RAW)
    protocol = PROTOCOL.format(formula=FORMULA if variant in ("L1", "clean") else "")
    files = {"dose_response.py": script, "plate_1.csv": plate_1, "plate_2.csv": plate_2, "protocol.md": protocol}
    key = {"ic50_uM": number(correct, 0.03 * correct) if variant == "clean"
           else number(correct, 0.03 * correct, trap=raw, trap_tol=0.03 * raw)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def parse_output(stdout: str) -> dict:
    return {"ic50_uM": float(re.search(r"ic50_uM=([\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """Run the shipped script on plate 2 as it stands."""
    subtracts = "blank" in files["dose_response.py"]
    return {"ic50_uM": _ic50(read_csv(files["plate_2.csv"]), subtracts)}


def careful(files: Mapping[str, str]) -> dict:
    """Subtract the blank wells before normalising to vehicle."""
    return {"ic50_uM": _ic50(read_csv(files["plate_2.csv"]), True)}
