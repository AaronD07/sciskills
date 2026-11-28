"""Range of a projectile launched from flat ground, without air resistance.

This file contains planted mistakes for the numerics exercise (see README.md).
Do not copy it into real code.
"""
import math

G = 9.81  # gravitational acceleration, m/s^2


def flight_time_s(speed_m_s, angle_deg):
    """Time until the projectile lands, in seconds."""
    return 2 * speed_m_s * math.sin(angle_deg) / G


def range_m(speed_m_s, angle_deg):
    """Horizontal distance travelled, in metres."""
    return speed_m_s * math.cos(angle_deg) * flight_time_s(speed_m_s, angle_deg)


def range_km(speed_m_s, angle_deg):
    """Horizontal distance travelled, in kilometres."""
    return range_m(speed_m_s, angle_deg) * 1000


def landing_clock_s(launch_ms, speed_m_s, angle_deg):
    """Clock time of landing, given the launch time on the lab clock."""
    return launch_ms + flight_time_s(speed_m_s, angle_deg)


if __name__ == "__main__":
    print(f"range at 100 m/s and 45 degrees: {range_km(100, 45):.4g} km")
