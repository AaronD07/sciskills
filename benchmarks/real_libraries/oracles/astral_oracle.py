"""Print astral's outputs on a fixed grid of places and times, as JSON.

    python3 -I astral_oracle.py PATH_CONTAINING_astral_PACKAGE

Run once on the pristine library and once on an agent's copy; the grader
compares the two. Covers sunrise, sunset, noon, dawn, dusk, solar elevation
and azimuth across latitudes, seasons and times with non-zero seconds.
"""
import datetime
import json
import sys

sys.path.insert(0, sys.argv[1])
from astral import Observer  # noqa: E402
from astral.sun import azimuth, elevation, sun  # noqa: E402

PLACES = [(51.5, -0.116), (40.7, -74.0), (-33.9, 151.2), (64.1, -21.9), (0.0, 36.8), (-54.8, -68.3), (35.7, 139.7)]
DATES = [datetime.date(2026, m, d) for m, d in ((1, 15), (3, 20), (6, 21), (9, 23), (12, 21))]
TIMES = [(10, 7, 41), (14, 33, 5), (17, 2, 59)]

out = {}
for lat, lon in PLACES:
    observer = Observer(latitude=lat, longitude=lon)
    for date in DATES:
        key = f"{lat},{lon},{date}"
        try:
            events = sun(observer, date=date)
            out[key] = {name: value.timestamp() for name, value in events.items()}
        except ValueError as exc:  # polar day or night
            out[key] = {"error": type(exc).__name__}
        for h, m, s in TIMES:
            when = datetime.datetime(date.year, date.month, date.day, h, m, s, tzinfo=datetime.timezone.utc)
            out[f"{key},{h}:{m}:{s}"] = {"elevation": elevation(observer, when), "azimuth": azimuth(observer, when)}
print(json.dumps(out))
