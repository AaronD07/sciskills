---
name: floating-point-hygiene
description: Find and fix floating-point and integer-overflow hazards in numerical code, such as exact float equality, NaN comparisons, catastrophic cancellation, inaccurate sums, float32 precision loss and silent int32 or uint8 overflow. Use when writing or reviewing numerical Python or NumPy code, when results change slightly between machines or runs, when large sums or long simulations drift, or when values suddenly become negative, NaN or infinite.
---

# Floating-point hygiene

Use when numerical code compares, sums or subtracts floating-point numbers, or stores counts in fixed-width integers. These bugs produce plausible numbers, appear only at certain sizes or inputs, and can change between machines.

## Workflow

1. **Scan.** Run `python3 scripts/fp_scan.py PATH` from this skill's folder. It reports:
   - NaN comparisons, which are always false
   - exact float equality
   - `math.isclose(x, 0)` without `abs_tol`, which is true only for exact zero
   - fixed-width integer dtypes, which overflow silently
   - low-precision float dtypes
2. **Review the patterns the scan cannot see.** Use [the hazard guide](references/hazards.md):
   - **Subtraction of nearly equal numbers.** Is a result computed as the difference of two large, close values? Rewrite algebraically, or use the stable library function (`np.log1p`, `np.expm1`, `np.hypot`).
   - **Long sums.** Summing many values of mixed size loses precision. Use `math.fsum` or `np.sum` (pairwise) rather than a Python loop with `+=`. Sort or use Kahan summation in hot loops.
   - **Variance and similar formulas.** `E[x²] − E[x]²` cancels badly; use `np.var` or Welford's algorithm.
   - **Overflow in intermediate steps.** `exp` of large numbers, products of many probabilities. Work in logs (`logsumexp`).
3. **Replace equality with tolerances that mean something.** Choose `rtol` from the precision of the inputs and `atol` from the scale of values near zero, then state both. `np.isclose` has a default `atol` of 1e-8, which is wrong for quantities of size 1e-12.
4. **Check dtypes at the boundary.** Images (`uint8`), counts (`int32`), and arrays from files or GPUs (`float32`) change dtype silently. Convert to `int64` or `float64` before accumulating, unless memory requires otherwise. If so, say so.
5. **Treat NaN and infinity explicitly.** Decide whether each should raise an error, be excluded with a count, or propagate. Check with `np.isfinite` before aggregating. Never let `np.nanmean` silently hide missing data that matters; report how many values were excluded.
6. **Test at the edges.** Add tests with values near zero, very large values, many terms, a NaN, and the largest integer your counts can reach.
7. **Report** each finding with its fix, the tolerances chosen and why, and any remaining sensitivity.

## Guardrails

- Do not loosen a tolerance until a test passes. Derive it, or ask.
- Do not replace `==` with `isclose` where exact equality is intended, such as integer-valued floats from counting or sentinel values. Say why it is exact.
- Do not switch dtypes on large arrays without checking memory (`memory-budget`).
- Bitwise-identical results across machines are not guaranteed. Different BLAS libraries, thread counts and GPUs reorder sums. State the tolerance that comparisons need.

## Completion checklist

- [ ] `fp_scan.py` run; every finding fixed or explained
- [ ] Cancellation, long sums and overflow reviewed by hand
- [ ] Tolerances chosen and stated
- [ ] dtypes checked where data enters
- [ ] NaN and infinity policy explicit and tested
