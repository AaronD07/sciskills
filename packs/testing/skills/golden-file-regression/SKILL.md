---
name: golden-file-regression
description: Protect a working scientific pipeline from unnoticed changes by recording its outputs on a fixed set of inputs and comparing later versions against them with stated numeric tolerances. Use when refactoring, optimizing, porting or upgrading dependencies of code whose current results are trusted, when adding tests to code that has none, or when results must stay identical across versions.
---

# Golden-file regression

Use when the current outputs are trusted (validated, published or reviewed) and later changes must not move them without anyone noticing. A golden test does not check that results are correct. It checks that they have not changed, so pair it with `known-answers-first` for correctness.

## Workflow

1. **Confirm the current results are worth freezing.** Ask what validated them. If nothing did, run `known-answers-first` first. Freezing a wrong result protects the bug.
2. **Choose the inputs.** Pick a small set that exercises every branch that matters: typical values, boundaries, zero and empty inputs, edge regimes (for example both sides of a threshold), and invalid inputs that should raise. Write them as a JSON list in `tests/golden/<name>_cases.json`. Each case is a list of arguments or `{"args": [...], "kwargs": {...}}`.
3. **Record.** Run `python3 scripts/golden.py record path/to/module.py:function --inputs CASES.json --out tests/golden/<name>.json` from this skill's folder. Exceptions are recorded too, so a changed error becomes a difference. Commit the golden file together with the commit hash and environment that produced it (`pin-the-environment`).
4. **Choose tolerances deliberately.** Identical code on the same machine should reproduce float64 results almost exactly (`--rtol 1e-12`). Results can legitimately move by about 1e-15 to 1e-10 relative with a different machine, BLAS library, thread count or compiler. Larger tolerances must come from the science, such as measurement precision. Write the chosen values and the reason in the test.
5. **Check after every change.** Run `python3 scripts/golden.py check path/to/module.py:function --golden tests/golden/<name>.json --rtol R --atol A`. Better, call the same functions from a unit test so CI runs it. Every difference is reported with its location in the output and its size.
6. **When a check fails, decide on purpose.** If the change was unintended, it is a regression: fix the code. If it was intended (a bug fix or better method), explain why the new values are better, ideally with a known answer, then re-record. Mention the change in the commit message. Never re-record just to make the test pass.
7. **Report** the inputs covered, the tolerances and their justification, and any intended changes, with their size.

## Guardrails

- Do not re-record golden files to silence a failure without explaining the change and getting the researcher's agreement when results change materially.
- Do not use tolerances so loose that a real bug would pass. As a check, introduce a small deliberate change and confirm the test fails.
- Do not store large outputs. Record summaries (means, sums, selected elements, a hash of a canonical rounding) when full arrays would be megabytes.
- Golden files record behaviour, including wrong behaviour. Label them so nobody mistakes them for validated reference values.

## Completion checklist

- [ ] Current results validated before freezing
- [ ] Cases cover typical, boundary, empty and error inputs
- [ ] Golden file committed with the commit and environment that produced it
- [ ] Tolerances chosen, justified and shown to catch a deliberate change
- [ ] Checks run in CI or the test suite
