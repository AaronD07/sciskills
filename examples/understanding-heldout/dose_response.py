"""IC50 of the compound from an MTT viability assay, three plates.

Reads viability.csv, converts absorbance to percent viability on each plate,
averages the replicate wells, and finds the concentration where viability
crosses 50%.
"""
import csv
import math
import statistics


def read_plates(path):
    plates = {}
    with open(path) as handle:
        for row in csv.DictReader(handle):
            plate = plates.setdefault(int(row["plate"]), {"blank": [], "vehicle": [], "compound": {}})
            value = float(row["absorbance"])
            if row["well_type"] == "compound":
                plate["compound"].setdefault(float(row["conc_uM"]), []).append(value)
            else:
                plate[row["well_type"]].append(value)
    return plates


def percent_viability(plate):
    """Viability of each compound well as a percent of the vehicle wells, after blank subtraction."""
    blank = statistics.mean(plate["blank"])
    vehicle = statistics.mean(plate["vehicle"])
    return {conc: [100 * (v - blank) / vehicle for v in values] for conc, values in plate["compound"].items()}


def ic50(curve):
    """Concentration where viability crosses 50%, interpolated on log concentration."""
    points = sorted(curve.items())
    for (c1, v1), (c2, v2) in zip(points, points[1:]):
        if v1 >= 50 > v2:
            frac = (v1 - 50) / (v1 - v2)
            return 10 ** (math.log10(c1) + frac * (math.log10(c2) - math.log10(c1)))
    return None


def main():
    plates = read_plates("viability.csv")
    pooled = {}
    for number, plate in sorted(plates.items()):
        for conc, values in percent_viability(plate).items():
            pooled.setdefault(conc, []).extend(values)
    curve = {conc: statistics.mean(values) for conc, values in pooled.items()}
    for conc, value in sorted(curve.items()):
        print(f"viability_at_{conc:g}uM={value:.1f}")
    print(f"ic50_uM={ic50(curve):.2f}")


if __name__ == "__main__":
    main()
