# Making a quick estimate

1. **Name the quantity and its unit.** "Energy deposited per pulse, in joules."
2. **Pick the simplest model that keeps the dominant effect.** A sphere instead of a
   cell, a point mass instead of a planet, the slowest step instead of the full
   reaction network, a steady state instead of the transient.
3. **Use round numbers.** One significant figure is enough: g ≈ 10 m/s², a cell is
   about 10 µm across, a protein is about 50 kDa, a year is about 3e7 s.
4. **Carry the units through every line.** If they do not cancel to the unit you
   wanted, the model is wrong before the arithmetic starts.
5. **Bound it when unsure.** Estimate a plausible minimum and maximum. If the code
   lands outside both, something is wrong. The geometric mean of the bounds is a
   reasonable single estimate.
6. **Use limiting cases.** Zero rate, infinite time, one particle, no friction. The
   code must reproduce these exactly, not just roughly.
7. **Write it down before running the code**, so the comparison is honest.

## Example

How long does light from the Sun take to reach Earth?

- Distance about 1.5e11 m; speed of light about 3e8 m/s.
- Time ≈ 1.5e11 / 3e8 = 500 s, about 8 minutes.

A code that prints 0.5 s confused kilometres and metres somewhere (ratio 1000).
One that prints 8.3 is fine if its unit is minutes and wrong if it claims seconds.
