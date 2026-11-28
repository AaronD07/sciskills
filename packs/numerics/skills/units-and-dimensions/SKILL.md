---
name: units-and-dimensions
description: Find and prevent unit and dimension mistakes in scientific Python code, such as mixed milliseconds and seconds, degrees passed to trig functions, Celsius added to Kelvin, or a bare factor of 1000 hidden in a formula. Use when writing or reviewing code that converts units, combines measurements from different sources, reads instrument or file data with units, or when a result is off by a conversion-sized factor.
---

# Units and dimensions

Use when code handles physical quantities. Unit bugs survive tests that only check that code runs, because a wrong unit still gives a reasonable-looking number. The core `check-the-numbers` skill covers units briefly; this skill goes deeper and adds a scanner.

## Workflow

1. **List the quantities.** For every quantity that crosses a function, file or API boundary, write down its unit. Start from the project's `AGENTS.md` if it has a units table (see `templates/research-project/`). Ask the researcher for any unit you cannot find. Never infer a unit from a variable name alone.
2. **Scan.** Run `python3 scripts/unit_scan.py PATH` from this skill's folder. It reports arithmetic and comparisons that mix unit suffixes (`t_ms + t_s`), trig on degree-named values, inverse trig assigned to degree-named variables, Celsius mixed with Kelvin, and bare conversion factors (`* 1000`, `/ 3600`, `+ 273.15`). It reads names, not values, so it misses whatever the names do not reveal.
3. **Check each formula's dimensions.** For every formula that produces a reported result, write the dimensions of each term (for example `[m] = [m/s] * [s]`). Terms that are added must have the same dimensions. Arguments of `exp`, `log`, `sin` and powers must be dimensionless. Do it on paper or in a comment; it takes minutes and catches what no scan can.
4. **Convert once, at the boundary.** Convert to one internal system (usually SI) where data enters, and back only where results leave. Name what remains in non-SI units with a suffix (`delay_ms`). Replace bare factors with named constants (`MS_PER_S = 1000`) or a units library.
5. **Use a units library where it pays.** If the project already uses one (pint, astropy.units, unyt), use it consistently. Otherwise suggest one for the boundary layer, but do not add a dependency without asking. See [the library guide](references/unit-libraries.md).
6. **Test with a case that exposes the unit.** Add a test whose expected answer differs by the conversion factor if the unit is wrong. For example, test 2 hours of decay against the hand-calculated value in seconds, not 0 hours. Run it, and confirm it fails if you reintroduce the mistake.
7. **Report** the unit of every input and output, each finding and how it was resolved, the tests added, and what remains assumed.

## Guardrails

- Do not change a number's unit to make a test pass. Find out which unit the science requires.
- Do not "fix" a scan finding by renaming a variable. Fix the conversion, or confirm with the researcher that it was correct.
- A clean scan is not evidence that the units are right. Say what was checked by hand.
- Temperature differences and temperatures are not the same: a difference of 1 K is a difference of 1 °C, but 0 °C is 273.15 K.

## Completion checklist

- [ ] Unit recorded for every boundary-crossing quantity
- [ ] `unit_scan.py` run; every finding fixed or explained
- [ ] Dimensions checked for each reported formula
- [ ] Conversions at the boundary; no unexplained bare factors
- [ ] A unit-sensitive test added and seen to fail on the wrong unit

See [famous unit mistakes](references/unit-mistakes.md) for cases worth knowing, and `examples/numerics/` for a runnable exercise.
