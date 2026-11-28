---
name: property-based-testing
description: Test scientific code against properties that must hold for every valid input, such as conservation laws, symmetries, scaling, monotonicity, round-trips and limiting cases, using generated inputs (for example with the Hypothesis library) rather than a few hand-picked examples. Use when writing tests for numerical functions, simulations, data transforms or parsers, when example-based tests pass but bugs keep appearing for unusual inputs, or when no exact expected values are available.
---

# Property-based testing

Use when correctness can be stated as a rule ("total mass is unchanged", "rotating the input rotates the output", "parse then format gives the original") rather than as a few known answers. Generated inputs find the edge cases people do not think to write down: zero, negative values, empty arrays, huge magnitudes, repeated values.

## Workflow

1. **List the properties from the science.** Ask what must always be true. Typical families, with examples in [the property catalog](references/properties.md):
   - conservation (mass, energy, probability, counts)
   - symmetry and invariance (permutation, translation, rotation, units)
   - scaling laws
   - monotonicity
   - bounds (probabilities in [0, 1], concentrations ≥ 0)
   - round-trips (serialize then parse, transform then inverse)
   - agreement with a slow, obviously correct reference implementation
   - limiting cases
2. **Describe valid inputs precisely.** Decide ranges, sizes, units and constraints (sorted, positive, finite) with the researcher. Property tests are only as good as the input description. Too narrow misses bugs; too wide reports failures for inputs the code was never meant to handle.
3. **Write the tests.** If the project can use it, Hypothesis is the standard Python tool (`pip install hypothesis`; ask before adding a dependency). Start from [the template](templates/properties_template.py). Without Hypothesis, loop over a seeded random sample of inputs plus explicit edge values, which gives part of the benefit.
4. **Use tolerances that scale.** Floating-point properties rarely hold exactly. Compare with `math.isclose` or `np.allclose`, with `rtol` set from the computation and `atol` from the scale of values near zero (see `floating-point-hygiene`).
5. **Run and shrink.** When a property fails, Hypothesis reports the smallest failing input it can find. Reproduce it as an ordinary example test, decide with the researcher whether the code or the property is wrong, and fix that.
6. **Keep failures as regression examples.** Add each minimal failing input as an explicit `@example(...)` or a separate test.
7. **Report** the properties tested, the input ranges, any failures found with their minimal inputs, and how each was resolved.

## Guardrails

- Do not narrow the input strategy just to make a failing property pass. If an input is genuinely out of scope, make the code reject it explicitly and document why.
- Do not weaken a property (loosen tolerances, drop a case) without understanding the failure.
- Properties complement known answers; they do not replace them. A function can satisfy every property and still compute the wrong quantity. Keep at least one `known-answers-first` test.
- Keep property tests fast (limit `max_examples` in CI) and seeded, so failures reproduce.

## Completion checklist

- [ ] Properties derived from the science and confirmed with the researcher
- [ ] Valid input space described explicitly
- [ ] Tests written with scaled tolerances
- [ ] Failures reduced to minimal examples and kept as regression tests
- [ ] At least one known-answer test alongside
