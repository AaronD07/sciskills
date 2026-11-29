"""Plan night-time observing windows for our field stations.

For each station and night, prints when it is fully dark (sun more than 18
degrees below the horizon) and the sun's position at our scheduled
calibration times.
"""
import datetime

from astral import Observer
from astral.sun import azimuth, dawn, dusk, elevation

STATIONS = {
    "Mauna Kea": Observer(latitude=19.82, longitude=-155.47, elevation=4205),
    "La Silla": Observer(latitude=-29.26, longitude=-70.73, elevation=2400),
    "Calar Alto": Observer(latitude=37.22, longitude=-2.55, elevation=2168),
}
ASTRONOMICAL = 18.0
CALIBRATION_TIMES_UTC = [datetime.time(16, 45, 30), datetime.time(23, 10, 45)]


def observing_window(observer, date):
    start = dusk(observer, date=date, depression=ASTRONOMICAL)
    end = dawn(observer, date=date + datetime.timedelta(days=1), depression=ASTRONOMICAL)
    return start, end


def calibration_positions(observer, date):
    positions = []
    for t in CALIBRATION_TIMES_UTC:
        when = datetime.datetime.combine(date, t, tzinfo=datetime.timezone.utc)
        positions.append((t, elevation(observer, when), azimuth(observer, when)))
    return positions


if __name__ == "__main__":
    night = datetime.date(2026, 12, 3)
    for name, observer in STATIONS.items():
        start, end = observing_window(observer, night)
        print(f"{name}: dark from {start:%H:%M} to {end:%H:%M} UTC ({(end - start).total_seconds() / 3600:.1f} h)")
        for t, el, az in calibration_positions(observer, night):
            print(f"    sun at {t}: elevation {el:6.2f} deg, azimuth {az:6.2f} deg")
