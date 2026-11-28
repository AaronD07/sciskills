"""Doubling times of E. coli cultures with and without treatment, from plate-reader OD600.

Reads growth.csv, removes artefacts, fits exponential growth in the log phase of
each well, and compares mean doubling times between conditions.
"""
import csv
import math
import statistics

OUTLIER_RATIO = 1.5      # a point this many times off from its neighbours is an artefact
LOG_PHASE_MIN_OD = 0.05  # exponential growth is fitted only above this OD...
LOG_PHASE_MAX_OD = 0.4   # ...and below this one, before saturation
MIN_POINTS = 5


def read_wells(path):
    wells = {}
    with open(path) as handle:
        for row in csv.DictReader(handle):
            key = (row["condition"], int(row["replicate"]))
            wells.setdefault(key, []).append((int(row["minute"]), float(row["od600"])))
    return {k: sorted(v) for k, v in wells.items()}


def remove_artefacts(series):
    kept = [series[0]]
    for i in range(1, len(series) - 1):
        neighbours = (series[i - 1][1] + series[i + 1][1]) / 2
        if neighbours > 0 and 1 / OUTLIER_RATIO <= series[i][1] / neighbours <= OUTLIER_RATIO:
            kept.append(series[i])
    kept.append(series[-1])
    return kept


def growth_rate(series):
    window = [(t, math.log(od)) for t, od in series if LOG_PHASE_MIN_OD <= od <= LOG_PHASE_MAX_OD]
    if len(window) < MIN_POINTS:
        return None
    ts, ys = zip(*window)
    t_mean, y_mean = statistics.fmean(ts), statistics.fmean(ys)
    slope = sum((t - t_mean) * (y - y_mean) for t, y in window) / sum((t - t_mean) ** 2 for t in ts)
    return slope  # per minute


def doubling_times(wells):
    by_condition = {}
    for (condition, _), series in wells.items():
        rate = growth_rate(remove_artefacts(series))
        if rate:
            by_condition.setdefault(condition, []).append(math.log(2) / rate)
    return by_condition


if __name__ == "__main__":
    times = doubling_times(read_wells("growth.csv"))
    control = statistics.fmean(times["control"])
    treated = statistics.fmean(times["treated"])
    slowdown = 100 * (treated - control) / control
    print(f"control_doubling_min={control:.1f}")
    print(f"treated_doubling_min={treated:.1f}")
    print(f"slowdown_percent={slowdown:.1f}")
