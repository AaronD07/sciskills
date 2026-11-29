"""Simulate the plate-reader data in viability.csv (seeded; rerun to regenerate).

Three 96-well plates. Each has blank wells (medium only), vehicle wells (cells
plus DMSO), and a compound dilution series in triplicate. True IC50 = 1.0 uM,
Hill slope 1.
"""
import csv
import random

rng = random.Random(7)
CONCS = [0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0]  # uM
rows = []
for plate in (1, 2, 3):
    blank = 0.08 + 0.01 * (plate - 2)
    live = 0.85 + 0.05 * (plate - 2)  # absorbance of fully viable cells above the blank
    for well in range(4):
        rows.append((plate, "blank", "", round(blank + rng.gauss(0, 0.004), 4)))
    for well in range(6):
        rows.append((plate, "vehicle", "", round(blank + live + rng.gauss(0, 0.02), 4)))
    for conc in CONCS:
        frac = 1 / (1 + conc / 1.0)
        for rep in range(3):
            rows.append((plate, "compound", conc, round(blank + live * frac + rng.gauss(0, 0.015), 4)))
with open("viability.csv", "w", newline="") as handle:
    out = csv.writer(handle)
    out.writerow(["plate", "well_type", "conc_uM", "absorbance"])
    out.writerows(rows)
