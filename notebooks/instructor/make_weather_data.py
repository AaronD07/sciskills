"""Generate the simulated field-site logger files for the weather activity.

Deterministic: rerunning rewrites byte-identical files. Design (keep out of the
learner copy): RIDGE-03 logs in °F, COAST-01 misses the late-July heatwave,
VALLEY-02 has three afternoon dropouts, and RIDGE-03 has one real downslope-wind
spike on 18 June.

    python3 notebooks/instructor/make_weather_data.py [out_dir]
"""
import csv
import math
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

SEED = 2411
START = date(2025, 6, 1)
DAYS = 92  # 1 June to 31 August
EARLY_SPELL = {32: 0.8, 33: 1.0, 34: 1.0, 35: 0.9, 36: 0.7}  # 3-7 July
HEATWAVE = {51: 0.7, 52: 0.9, 53: 1.0, 54: 1.0, 55: 1.0, 56: 0.9, 57: 0.8, 58: 0.6}  # 22-29 July
DOWNSLOPE_DAY = 17  # 18 June
DOWNSLOPE_BOOST = {13: 4.0, 14: 7.0, 15: 7.5, 16: 5.0}  # °C added at RIDGE-03

# base: mean daily max (°C); amp: seasonal swing; spell/wave: hot-spell boosts;
# dtr: diurnal range; rh: mean relative humidity (%)
SITES = {
    "COAST-01": dict(base=21.0, amp=2.5, synoptic=0.5, noise=0.5, spell=9.0, wave=11.0, dtr=6.0, rh=74),
    "VALLEY-02": dict(base=27.0, amp=4.0, synoptic=1.0, noise=0.7, spell=4.0, wave=7.0, dtr=13.0, rh=42),
    "RIDGE-03": dict(base=21.5, amp=3.0, synoptic=0.8, noise=0.6, spell=2.0, wave=8.0, dtr=9.0, rh=55),
}


def _ease(x):
    """Smooth 0 -> 1 over x in [0, 1]."""
    return (1 - math.cos(math.pi * x)) / 2


def _hourly_temp(tmax, tmin, d, h):
    """Continuous diurnal cycle: minimum at 03:00, maximum at 15:00."""
    if h < 3:  # still cooling from the previous afternoon
        prev = tmax[d - 1] if d else tmax[d]
        return prev + (tmin[d] - prev) * _ease((h + 9) / 12)
    if h <= 15:
        return tmin[d] + (tmax[d] - tmin[d]) * _ease((h - 3) / 12)
    return tmax[d] + (tmin[d + 1] - tmax[d]) * _ease((h - 15) / 12)


def simulate():
    """Return {site: [(datetime, temp_c, rh_pct), ...]} before any gaps are applied."""
    rng = random.Random(SEED)
    synoptic, s = [], 0.0
    for _ in range(DAYS):
        s = 0.6 * s + rng.gauss(0, 1.0)
        synoptic.append(s)
    hot = [max(EARLY_SPELL.get(d, 0), HEATWAVE.get(d, 0)) for d in range(DAYS)]
    out = {}
    for site, p in SITES.items():
        tmax = [p["base"] + p["amp"] * math.sin(math.pi * d / (DAYS - 1))
                + p["synoptic"] * synoptic[d] + rng.gauss(0, p["noise"])
                + p["spell"] * EARLY_SPELL.get(d, 0) + p["wave"] * HEATWAVE.get(d, 0)
                for d in range(DAYS)]
        # overnight minimum sits between the neighbouring afternoons
        tmin = [(tmax[max(d - 1, 0)] + tmax[min(d, DAYS - 1)]) / 2 - p["dtr"] for d in range(DAYS + 1)]
        rows = []
        for d in range(DAYS):
            day = START + timedelta(days=d)
            for h in range(24):
                temp = _hourly_temp(tmax, tmin, d, h)
                warmth = (temp - tmin[d]) / p["dtr"]  # about 0 overnight, 1 mid-afternoon
                dry = hot[d] if h >= 3 else hot[d - 1] if d else hot[d]
                temp += rng.gauss(0, 0.2)
                rh = p["rh"] + 9 - 18 * min(1.2, max(0, warmth)) - 15 * dry + rng.gauss(0, 2)
                if site == "RIDGE-03" and d == DOWNSLOPE_DAY and h in DOWNSLOPE_BOOST:
                    temp += DOWNSLOPE_BOOST[h]
                    rh = 14 + rng.gauss(0, 1.5)
                rows.append((datetime(day.year, day.month, day.day, h), temp, min(98, max(8, rh))))
        out[site] = rows
    return out


def apply_gaps(data):
    rng = random.Random(SEED + 1)
    coast_out = (datetime(2025, 7, 22, 9), datetime(2025, 7, 30, 8))
    data["COAST-01"] = [r for r in data["COAST-01"] if not coast_out[0] <= r[0] <= coast_out[1]]
    valley_days = {date(2025, 6, 9), date(2025, 7, 14), date(2025, 8, 19)}
    data["VALLEY-02"] = [r for r in data["VALLEY-02"]
                         if not (r[0].date() in valley_days and 10 <= r[0].hour <= 16)]
    ridge = data["RIDGE-03"]
    drop = set(rng.sample(range(len(ridge)), 6))
    data["RIDGE-03"] = [r for i, r in enumerate(ridge) if i not in drop]
    return data


def write(data, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "coast_01.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["timestamp", "air_temp_c", "rh_pct"])
        for t, temp, rh in data["COAST-01"]:
            w.writerow([t.strftime("%Y-%m-%dT%H:%M"), f"{temp:.1f}", f"{rh:.0f}"])
    with open(out_dir / "valley_02.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "hour", "TempC", "RH"])
        for t, temp, rh in data["VALLEY-02"]:
            w.writerow([t.date().isoformat(), t.hour, f"{temp:.1f}", f"{rh:.0f}"])
    with open(out_dir / "ridge_03.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Time", "Temp_F", "Humidity_%"])
        for t, temp, rh in data["RIDGE-03"]:
            w.writerow([t.strftime("%m/%d/%Y %H:%M"), f"{temp * 9 / 5 + 32:.1f}", f"{rh:.0f}"])


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data"
    write(apply_gaps(simulate()), target)
    print("Wrote", target)
