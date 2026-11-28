# Numerics exercise

Two short scripts with planted mistakes, one for each tool in the numerics pack.
Standard library only.

| File | Planted mistakes |
| --- | --- |
| `projectile.py` | degrees passed to `sin` and `cos`; metres multiplied by 1000 to get kilometres; a launch time in milliseconds added to a flight time in seconds |
| `cooling.py` | an integrator documented as second-order midpoint that is really forward Euler; an exact float comparison |

Run from the repository root.

## 1. Order of magnitude: is the answer even plausible?

Before reading the code, estimate the range. Without air resistance the maximum
range is v²/g = 100² / 9.8 ≈ 1,020 m, about 1 km at 45 degrees.

```bash
python3 examples/numerics/projectile.py
python3 packs/numerics/skills/order-of-magnitude/scripts/oom_check.py --expected 1.02 --actual 9.113e5
```

The code says 911,000 km, which is about 900,000 times too large. No single
factor explains the ratio, which suggests more than one mistake.

## 2. Units: find the mistakes the names give away

```bash
python3 packs/numerics/skills/units-and-dimensions/scripts/unit_scan.py examples/numerics
```

```
projectile.py:13 [trig-degrees] sin(angle_deg): trig functions take radians; ...
projectile.py:18 [trig-degrees] cos(angle_deg): trig functions take radians; ...
projectile.py:23 [magic-factor] bare factor 1000 (milli/kilo prefix ...)
projectile.py:28 [mixed-units] adds launch_ms (ms) and flight_time_s (s): same quantity, different units
```

Fix the trig calls with `math.radians(angle_deg)`, then rerun the estimate check
on the new output, 1.019e6:

```bash
python3 packs/numerics/skills/order-of-magnitude/scripts/oom_check.py --expected 1.02 --actual 1.019e6
```

```
INCONSISTENT: off by a factor of 9.99e+05 (+6.00 orders of magnitude)
Factors of that size:
  x1e+06  10^6: ... or multiplying by 1000 where dividing was meant
```

That points at line 23: `* 1000` should be `/ 1000`. After both fixes the code
gives 1.019 km, consistent with the estimate.

## 3. Convergence: is the integrator the order it claims?

`cooling.py` says it uses the second-order midpoint method. The exact answer is
known, T(t) = 20 + 70 e^(-kt), which gives 41.0836 °C after 600 s.

```bash
python3 packs/numerics/skills/convergence-testing/scripts/convergence.py \
  examples/numerics/cooling.py:final_temperature_c --h 20 --levels 5 --expected-order 2 --exact 41.08359483
```

```
UNEXPECTED: observed order 1.00, expected 2.0 (settled at a different order)
```

The observed order settles at 1: the loop is forward Euler. Replacing the update
with a real midpoint step,
`temp_c += h * -K_PER_S * (temp_c + 0.5 * h * -K_PER_S * (temp_c - ROOM_C) - ROOM_C)`,
gives an observed order of 2.

## 4. Floating point

```bash
python3 packs/numerics/skills/floating-point-hygiene/scripts/fp_scan.py examples/numerics
```

```
cooling.py:21 [float-equality, warning] exact equality with a float; ...
```

The temperature approaches 20 °C but, in floating point, never equals it exactly,
so the early exit never runs. If it is needed at all, compare the remaining
difference against a tolerance chosen from the measurement precision.
