# Numerics example: a cannonball that flies 900,000 km

## The situation

Two short simulation scripts of the kind a student or an AI assistant writes
in a few minutes:

- `projectile.py` works out how far a ball travels when launched at 100 m/s at
  a 45° angle.
- `cooling.py` works out how a cup of coffee cools to room temperature, and its
  comments say it uses a particular accurate method.

Both run without errors and print a number. Both numbers are wrong, in ways
that are very common in real research code.

## What is wrong, and how each mistake was caught

**1. The answer is absurd, if you stop to estimate it.** A ball thrown at
100 m/s can travel about a kilometre at most; that comes from a one-line
textbook formula. The script says about 911,000 km, more than twice the
distance to the Moon. The order-of-magnitude check compares the program's answer
with a rough estimate and says how far apart they are. Here they differ by
about a million times. No single common slip explains a gap that size, which
tells you there is more than one mistake.

**2. The mistakes the variable names give away.** The units checker reads the
code without running it and found three:

- The angle is given in degrees, but Python's sine and cosine expect radians,
  a different unit for angles. sin(45) in radians is a completely different
  number from sin(45°).
- Metres are multiplied by 1000 to get kilometres. They should be divided.
- A time in milliseconds is added to a time in seconds, like adding 5 minutes
  to 3 hours and calling it 8.

After fixing the angle, the check said the answer was still off by a factor
of about a million and listed "multiplying by 1000 where dividing was meant"
as a likely cause. Fixing that gives 1.02 km, which matches the estimate.

**3. The method is not what the comments say.** The cooling script claims a
"second-order" method. That means halving the step size should make the error
four times smaller. The convergence check ran the script at several step sizes
and compared each result with the exact answer, which is known for cooling.
The error only halved each time, so the method is the simpler, less accurate
one. The comment was wrong, and anyone trusting its accuracy would have been
misled.

**4. A test that can never be true.** The cooling script stops early "when the
coffee reaches room temperature", by checking whether two decimal numbers are
exactly equal. Computers store decimals with tiny rounding errors, and a
cooling curve only approaches room temperature, so that test never passes.
The floating-point checker flagged it.

## Why it matters

None of these mistakes crash the program. They produce confident numbers. The
first one is easy to catch with a habit any physicist has, a rough estimate,
but AI assistants rarely do it unprompted. The others need someone to look for
them deliberately. The checks do that in seconds and say where to look.

## Try it yourself

From the top folder of this repository (no extra software needed):

```bash
python3 examples/numerics/projectile.py
python3 packs/numerics/skills/order-of-magnitude/scripts/oom_check.py --expected 1.02 --actual 9.113e5
python3 packs/numerics/skills/units-and-dimensions/scripts/unit_scan.py examples/numerics
python3 packs/numerics/skills/convergence-testing/scripts/convergence.py \
  examples/numerics/cooling.py:final_temperature_c --h 20 --levels 5 --expected-order 2 --exact 41.08359483
python3 packs/numerics/skills/floating-point-hygiene/scripts/fp_scan.py examples/numerics
```

To fix the method, replace the update line in `cooling.py` with a real midpoint
step:
`temp_c += h * -K_PER_S * (temp_c + 0.5 * h * -K_PER_S * (temp_c - ROOM_C) - ROOM_C)`.
The convergence check then reports the expected order of 2.
