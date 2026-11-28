---
name: order-of-magnitude
description: Sanity-check a computed scientific result against an independent back-of-envelope (Fermi) estimate before trusting it, and identify which conversion or slip explains a mismatch. Use when a simulation, analysis or model produces a number someone will rely on, when a result "looks off", or before reporting any physical quantity for the first time.
---

# Order of magnitude

Use before a new number is trusted or reported. Most catastrophic numerical bugs are off by a large, recognizable factor: 1000 for a prefix, 3600 for hours, 57.3 for degrees, 2π for frequency. A rough estimate made independently of the code catches them in minutes, without understanding the code.

## Workflow

1. **Estimate first, without the code.** Before looking at the output, estimate the answer from a simple model:
   - Keep only the dominant physics.
   - Use round numbers.
   - Carry units through every step.

   Write the estimate down with its assumptions. See [the estimation guide](references/estimation.md) and [reference magnitudes](references/magnitudes.md).
2. **Get the computed value.** Run the code or read its output. Note the unit the code claims.
3. **Compare.** Run `python3 scripts/oom_check.py --expected EST --actual VALUE` from this skill's folder. The default tolerance is a factor of 10. Tighten it (`--tolerance 3`) when the estimate is good.
4. **If it is inconsistent, investigate the named culprits.** The script lists conversion factors and common slips whose size matches the ratio. A ratio near 1000 points at a milli/kilo prefix, near 57.3 at degrees and radians, near 3600 at seconds and hours. For each candidate, find the line in the code where it could happen and test it. A match is a lead, not a diagnosis.
5. **If it is consistent, still look at the ratio.** A ratio of almost exactly 2, 2π or 4.184 inside the tolerance is suspicious. The script reports these "near misses".
6. **Fix and rerun.** After a fix, rerun the comparison, and add a regression test with a hand-calculated value.
7. **Report** the estimate and its assumptions, the computed value, the ratio, and what was found.

## Guardrails

- Never derive the estimate from the code's output, or adjust it after seeing the output. Record it first.
- Agreement within a factor of 10 is weak evidence. It catches gross errors only; say so.
- When the estimate and the code disagree, the estimate can be the wrong one. Check its assumptions as carefully as the code.
- Distinguish this skill from `memory-budget`, which estimates memory use.

## Completion checklist

- [ ] Estimate written down, with assumptions and units, before reading the result
- [ ] `oom_check.py` run on each headline number
- [ ] Every mismatch investigated; near-miss ratios checked
- [ ] Regression test added after any fix
