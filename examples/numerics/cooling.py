"""Newton's law of cooling for a cup of coffee: dT/dt = -k (T - T_room).

This file contains planted mistakes for the numerics exercise (see README.md).
"""
import math

K_PER_S = 0.002          # cooling constant, 1/s
TEMP0_C = 90.0           # initial temperature
ROOM_C = 20.0            # room temperature
DURATION_S = 600.0       # ten minutes


def final_temperature_c(h):
    """Temperature after DURATION_S, integrated with time step h (seconds).

    Uses the second-order midpoint method.
    """
    temp_c = TEMP0_C
    for _ in range(round(DURATION_S / h)):
        temp_c += h * -K_PER_S * (temp_c - ROOM_C)
        if temp_c == 20.0:
            break
    return temp_c


def exact_temperature_c(t_s=DURATION_S):
    return ROOM_C + (TEMP0_C - ROOM_C) * math.exp(-K_PER_S * t_s)


if __name__ == "__main__":
    print(f"after {DURATION_S:.0f} s: {final_temperature_c(10.0):.4f} C (exact {exact_temperature_c():.4f} C)")
