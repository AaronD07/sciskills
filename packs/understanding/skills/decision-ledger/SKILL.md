---
name: decision-ledger
description: Surface every analytic choice in research code, record who made it (the researcher or the AI) and why, and test whether the conclusion survives reasonable alternatives with a small multiverse (specification-curve) analysis. Use when an AI has written or changed analysis code, before reporting an effect size or significance, when results depend on thresholds, filters, windows, outlier rules or model settings, or when a reviewer asks "would the result change if you had chosen differently?".
---

# Decision ledger

Use whenever code turns data into a conclusion. Every analysis is full of choices: an outlier cutoff, a fitting window, how to handle missing values, which test to run. When an AI writes the code, it makes those choices silently, and the researcher signs a paper built on decisions they never saw. This skill makes every choice visible, attributed and tested.

## Workflow

1. **Build the ledger.** Run `python3 scripts/decisions.py scan ANALYSIS.py --markdown decisions.md` from this skill's folder. It lists:
   - named parameters (module-level constants)
   - thresholds buried in conditions
   - arguments that encode choices (`ddof`, window sizes, `dropna`/`fillna`/`clip`, quantiles, seeds, test alternatives)
   - calls that silently rely on library defaults
2. **Sign every decision.** Mark each line with a comment saying who made the choice and why:
   - `# DECISION(human): matches the plate reader's linear range` for choices the researcher made or approved
   - `# DECISION(ai): common default; needs the researcher's check` for choices you made

   Move buried literals into named parameters at the top of the script, so they can be varied. Rerun the scan until nothing is "not recorded".
3. **Review the AI-made decisions with the researcher.** Go through every `DECISION(ai)` line, explain the alternatives in plain language, and let the researcher choose. Change the tag to `human` only when they do.
4. **Run the multiverse.** For each parameter where reasonable people could choose differently, give two or three defensible values. They should span the range a careful colleague might pick, from the literature or the instrument's limits. Small nudges either side of the chosen value make any result look robust:

   ```
   python3 scripts/decisions.py multiverse ANALYSIS.py --vary NAME=a,b,c --vary OTHER=auto --metric RESULT_NAME
   ```

   The script must print `RESULT_NAME=value`. The report shows:
   - the range of results across every combination
   - whether the sign of the effect is stable
   - which choice moves the result most
   - a specification curve, with the original analysis marked
5. **Interpret it honestly.**
   - **Robust:** the conclusion holds across most reasonable analyses. Report the range alongside the headline number.
   - **Fragile:** the conclusion depends on one choice. Name that choice in the paper, justify it with evidence independent of the result, or soften the claim.
   - **Never** pick the variant with the best result after seeing the multiverse.
6. **Report** the ledger, the multiverse summary and the decision that matters most.

## Guardrails

- Choose the alternative values before looking at their results, from what the field would consider defensible. Write them down first.
- The multiverse shows sensitivity, not truth. A stable wrong answer is still wrong; pair it with known-answer tests (`known-answers-first`).
- Do not mark a decision as `human` unless the researcher actually made or approved it.
- Keep the multiverse small enough to understand (the tool refuses more than 300 combinations).

## Completion checklist

- [ ] Ledger generated; buried literals moved into named parameters
- [ ] Every decision tagged human or ai, with a reason
- [ ] AI-made decisions reviewed with the researcher
- [ ] Multiverse run on the contested choices, with alternatives fixed in advance
- [ ] Robustness (or fragility) reported along with the headline result
