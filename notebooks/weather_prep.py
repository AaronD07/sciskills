"""Prepare the field-site weather records and summarize hot days.

Combines the three logger files into one hourly table in °C, then counts hot
days (daily maximum >= 30 °C) per site for the sampling-site decision.

    python3 weather_prep.py
"""
import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path

HOT_DAY_C = 30.0
F_PER_C = 9 / 5


def fahrenheit_to_celsius(temp_f):
    """Convert °F to °C."""
    return temp_f / F_PER_C


def _rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def load_coast(path):
    return [{"site": "COAST-01",
             "time": datetime.fromisoformat(r["timestamp"]),
             "temp_c": float(r["air_temp_c"]),
             "rh_pct": float(r["rh_pct"])} for r in _rows(path)]


def load_valley(path):
    return [{"site": "VALLEY-02",
             "time": datetime.fromisoformat(r["date"]).replace(hour=int(r["hour"])),
             "temp_c": float(r["TempC"]),
             "rh_pct": float(r["RH"])} for r in _rows(path)]


def load_ridge(path, to_celsius=fahrenheit_to_celsius):
    return [{"site": "RIDGE-03",
             "time": datetime.strptime(r["Time"], "%m/%d/%Y %H:%M"),
             "temp_c": to_celsius(float(r["Temp_F"])),
             "rh_pct": float(r["Humidity_%"])} for r in _rows(path)]


def load_all(data_dir, to_celsius=fahrenheit_to_celsius):
    """All hourly records as dicts (site, time, temp_c, rh_pct), sorted by site and time."""
    data_dir = Path(data_dir)
    rows = (load_coast(data_dir / "coast_01.csv")
            + load_valley(data_dir / "valley_02.csv")
            + load_ridge(data_dir / "ridge_03.csv", to_celsius))
    return sorted(rows, key=lambda r: (r["site"], r["time"]))


def daily_max(hourly):
    """{site: {date: daily maximum °C}}."""
    out = defaultdict(dict)
    for r in hourly:
        day = r["time"].date()
        out[r["site"]][day] = max(out[r["site"]].get(day, r["temp_c"]), r["temp_c"])
    return dict(out)


def hot_days(daily, threshold=HOT_DAY_C):
    return {site: sum(t >= threshold for t in days.values()) for site, days in daily.items()}


def plot_daily_max(daily, ax=None):
    import matplotlib.pyplot as plt
    if ax is None:
        _, ax = plt.subplots(figsize=(10, 4))
    for site, days in sorted(daily.items()):
        dates = sorted(days)
        ax.plot(dates, [days[d] for d in dates], label=site)
    ax.axhline(HOT_DAY_C, color="grey", linestyle="--", linewidth=1)
    ax.set(title="Daily maximum temperature", xlabel="Date", ylabel="Temperature (°C)")
    ax.legend()
    return ax


def report(hourly):
    daily = daily_max(hourly)
    counts = hot_days(daily)
    for site in sorted(counts):
        print(f"{site}: {len(daily[site])} days, {counts[site]} hot days (max >= {HOT_DAY_C:g} °C)")
    best = min(counts, key=counts.get)
    print(f"Recommendation: {best} has the fewest hot days.")
    return daily, counts


if __name__ == "__main__":
    report(load_all(Path(__file__).resolve().parent / "data"))
