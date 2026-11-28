---
name: convergence-testing
description: Verify that a numerical method converges at its expected rate by running it at several resolutions, measuring the observed order of accuracy and extrapolating with Richardson extrapolation. Use when writing or reviewing ODE or PDE solvers, quadrature, finite-difference or finite-element code, simulations with a time step or grid spacing, or when choosing a step size and claiming a result is converged.
---

# Convergence testing

Use whenever a result depends on a step size, grid spacing, number of samples or tolerance. "It runs and the answer looks reasonable" says nothing about discretization error. A convergence study shows how large that error is, and whether the method behaves as designed.

## Workflow

1. **Name the resolution parameter and the method's theoretical order.** Examples: forward Euler is order 1, midpoint and trapezoid are order 2, classic RK4 is order 4, centred differences are order 2. Monte Carlo error falls as N^(-1/2). See [the table of orders](references/orders.md). Record what the code claims.
2. **Choose an output quantity.** Pick a scalar that matters scientifically: an energy at the final time, a peak value, an integral. Expose it as a function of the resolution, for example `def result(h): ...`.
3. **Run the study.** Run `python3 scripts/convergence.py path/to/file.py:result --h H0 --levels 5 --expected-order P` from this skill's folder. Add `--exact X` if an analytic answer exists; prefer a test problem that has one (a manufactured solution, a linear ODE, a known integral). The script refines by a factor of 2 per level and prints the observed order at each step.
4. **Read the orders.**
   - Observed orders that settle near the theoretical order mean the method behaves as designed in that range.
   - A lower order that settles usually means a bug. Typical causes: a boundary condition or source term at lower order, a time-dependent input evaluated at the wrong time, or a step size used inconsistently.
   - Orders that keep drifting mean the steps are not yet small enough (or too small, if rounding error dominates). Extend the range.
   - Identical successive values mean the result does not depend on the parameter at these sizes, or the parameter is not actually being used.
5. **Estimate the remaining error.** Report the difference between the finest level and the Richardson estimate as the discretization error at that resolution. Choose the production step size from this, not from habit.
6. **Keep it as a test.** Add the study, or a cheap version of it, as an automated test that asserts the observed order. Then a later change that breaks the method's order fails the test.
7. **Report** the parameter, the levels run, the observed orders, the Richardson estimate, the chosen step size and its estimated error.

## Guardrails

- Never claim a result is "converged" from a single run, or from two runs that agree to a few digits.
- Do not judge order of accuracy from a problem where the error is zero by symmetry or exact for the method (polynomials of low degree for high-order quadrature).
- Stop refining when rounding error starts to dominate; observed orders then fall apart at small steps. Report it.
- For stochastic methods, separate statistical error (repeat with different seeds) from discretization error.

## Completion checklist

- [ ] Resolution parameter, output quantity and theoretical order recorded
- [ ] At least four levels run; observed orders reported
- [ ] Any order below theory investigated
- [ ] Discretization error estimated (Richardson) and step size justified
- [ ] Convergence check kept as a test

The built-in `python3 scripts/convergence.py --demo` shows a forward-Euler solver labelled second order being caught.
