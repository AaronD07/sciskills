# Unit mistakes worth knowing

Real incidents, useful as examples when explaining why unit checks matter.
Details are from the public investigation reports; check the original sources
before quoting figures.

- **Mars Climate Orbiter (1999).** One team's ground software reported thruster
  impulse in pound-force seconds; the navigation software expected newton seconds.
  The factor of about 4.45 accumulated over months of trajectory corrections, and the
  spacecraft was lost in the Martian atmosphere. The NASA investigation named the
  unit mismatch as the root cause.
- **Air Canada Flight 143, the "Gimli Glider" (1983).** Fuel was calculated with a
  conversion factor for pounds instead of kilograms, so the aircraft carried less than
  half the fuel needed. It ran out at altitude and glided to a landing.
- **Degrees versus radians.** `math.sin(30)` is about -0.988, not 0.5. A common
  version in scientific code: angles read from a file in degrees and passed directly
  to NumPy trig functions.
- **Milliseconds versus seconds.** Instrument logs, operating-system timers and
  JavaScript use milliseconds; most physics code expects seconds. Rates come out
  1000 times too large or too small. The `kinetics` task in `benchmarks/tasks/` is
  this bug.
- **Celsius versus Kelvin.** Fine for differences, wrong for anything proportional
  to absolute temperature (ideal gas law, Arrhenius rates, black-body radiation).
- **Natural versus base-10 logarithms.** `np.log` is natural. pH, decibels and
  magnitudes use base 10. The two differ by a factor of 2.303.
- **Per molecule versus per mole.** Energies or rate constants that differ by
  Avogadro's number (6.02e23), or by R versus k_B.
- **Concentration.** mM versus µM versus M, mass versus molar concentration, and
  "percent" as w/v, w/w or v/v.
