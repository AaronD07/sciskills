---
name: characterize-legacy-code
description: Safely change inherited or untested scientific code, for example a former student's scripts, a MATLAB or Fortran port, or a lab's long-running pipeline, by first pinning down exactly what it currently does with characterization tests, then changing it in small verified steps. Use when asked to refactor, clean up, speed up, port to another language, or extend code that has no tests and whose author is unavailable.
---

# Characterize legacy code

Use before changing code that "works" but has no tests and no one who fully understands it. The danger is not the change you mean to make. It is the behaviour nobody knew about, which disappears with the change.

## Workflow

1. **Get it running unchanged.** Before editing anything, reproduce one known output, ideally a published figure or a result the researcher trusts. Record the environment that reproduces it (`pin-the-environment`). If it cannot be reproduced, stop and tell the researcher; a refactor cannot preserve results that do not exist.
2. **Map it.** List the entry points, inputs (files, arguments, global settings, environment variables), outputs and side effects (written files, plots, printed numbers). Note hard-coded paths, constants and magic numbers, along with their units. Ask the researcher which outputs matter scientifically.
3. **Pin its current behaviour.** For each function or script that will change, write characterization tests that record what it does now, using the `golden-file-regression` skill's `golden.py`. Choose inputs that exercise every branch you can find: typical cases, edges, empty input and invalid input. Keep surprising behaviour, such as a sign convention, silent clipping or an off-by-one index, as it is. Record it in the test with a comment saying it may be a bug.
4. **Change in small steps.** Make one kind of change at a time (rename, extract a function, vectorize, port one module), and rerun the characterization tests after each. Commit after each passing step, so any break can be traced to one commit.
5. **Handle the surprises explicitly.** If a test reveals likely buggy behaviour, do not fix it as part of a refactor. Report it to the researcher with its effect on results, then fix it as a separate, labelled change that updates the tests on purpose.
6. **Port with an oracle.** When translating (MATLAB to Python, Fortran to C++), run the old and new versions on the same inputs and compare with `golden.py diff`. Watch for:
   - 1-based versus 0-based indexing
   - column-major versus row-major order
   - integer division
   - default floating-point precision
   - random number generators that differ even with the same seed
7. **Add real tests as understanding grows.** Once a function is understood, add `known-answers-first` tests that check correctness, not just sameness.
8. **Report** what was characterized, every step taken, behaviour preserved that may be a bug, and anything still untested.

## Guardrails

- Never refactor and change behaviour in the same step.
- Never delete code that looks unused without checking whether some entry point, notebook or job script calls it. Search the whole project and ask.
- Do not "clean up" magic numbers by guessing their meaning. Find their source or ask, then name them.
- Keep the original version runnable, on a branch or tag, until the researcher has accepted the new one.

## Completion checklist

- [ ] One trusted result reproduced with the original code, environment recorded
- [ ] Entry points, inputs, outputs and side effects mapped
- [ ] Characterization tests recorded before any change
- [ ] Changes made in small steps, each verified and committed
- [ ] Suspected bugs reported separately, not silently fixed
- [ ] Original version kept runnable until the new one is accepted
