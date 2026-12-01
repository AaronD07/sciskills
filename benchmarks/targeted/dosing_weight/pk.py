"""Predicted vancomycin trough levels for each patient, with a dose recommendation.

One-compartment model, intermittent IV dosing at steady state. Reads patients.csv
and prints one line per patient.
"""
import csv
import math

TARGET_TROUGH_MG_L = (10.0, 20.0)


def elimination_rate(clearance, volume_l):
    """First-order elimination rate constant (1/h): clearance (L/h) / volume (L)."""
    return clearance / volume_l


def steady_state_trough(dose_mg, interval_h, clearance, volume_l):
    """Concentration just before the next dose at steady state (mg/L)."""
    k = elimination_rate(clearance, volume_l)
    peak = (dose_mg / volume_l) / (1 - math.exp(-k * interval_h))
    return peak * math.exp(-k * interval_h)


def recommend(trough):
    low, high = TARGET_TROUGH_MG_L
    if trough < low:
        return "increase dose"
    if trough > high:
        return "decrease dose"
    return "keep dose"


def main():
    with open("patients.csv") as handle:
        for row in csv.DictReader(handle):
            volume = 0.7 * float(row["weight_lb"])  # 0.7 L/kg
            clearance = float(row["clearance_ml_min"]) * 60 / 1000  # mL/min to L/h
            trough = steady_state_trough(float(row["dose_mg"]), float(row["interval_h"]), clearance, volume)
            print(f"{row['patient']} trough_mg_L={trough:.2f} action={recommend(trough)}")


if __name__ == "__main__":
    main()
