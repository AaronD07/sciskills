---
name: stats-sanity
description: Check a data analysis for statistical mistakes that produce false findings, such as uncorrected multiple comparisons, pseudoreplication, train/test leakage, sample versus population standard deviation, SEM shown as SD, and p-values interpreted as effect sizes. Use when writing or reviewing code that runs hypothesis tests, fits or evaluates models, computes error bars or confidence intervals, or reports a significant result.
---

# Stats sanity

Use when an analysis reports a test result, an error bar, a model's accuracy or any claim that something "is significant". These mistakes do not crash and often make results look better, which is why they survive review.

## Workflow

1. **Write down the design before the numbers.** What is the unit of observation: a patient, a mouse, a cell, a well, a measurement? How many independent units are there? Which comparisons were planned before seeing the data? Get these from the researcher; they decide which tests are valid.
2. **Scan.** Run `python3 scripts/stats_scan.py PATH` from this skill's folder. It reports:
   - hypothesis tests run in a loop with no multiple-comparison correction in the file
   - preprocessing (scalers, imputers, encoders, feature selection, PCA) fitted before the train/test split
   - fitting on test data
   - `np.std`/`np.var` without an explicit `ddof`
3. **Check independence (pseudoreplication).** Repeated measurements of the same subject are not independent samples. Ten cells from one mouse are one biological replicate, not ten. Aggregate to the independent unit, or use a model that accounts for grouping, such as a mixed model or grouped cross-validation (`GroupKFold`).
4. **Check multiple comparisons.** Count every test that was run, including the ones not reported. If more than one result could have been called significant, correct for it: Benjamini–Hochberg for discovery, Holm or Bonferroni for confirmatory claims. Say how many tests the correction covers.
5. **Check model evaluation for leakage.**
   - Every step that learns from data (scaling, imputation, feature selection, hyperparameter tuning) must be fitted on the training fold only. A `Pipeline` inside cross-validation makes this automatic.
   - Split by group when samples are related: same patient, same plate, same time series.
   - Report performance on data the model never influenced.
6. **Check what the error bars mean.** SD describes spread; SEM describes uncertainty in the mean; a 95% CI is about 2 SEM. Make sure the figure says which one it shows, that n is the number of independent units, and that `ddof` matches the intended formula.
7. **Check the interpretation.**
   - A p-value is not the probability that the hypothesis is true, and not an effect size; report the effect size with a confidence interval.
   - "Not significant" is not "no effect".
   - Tests on a subgroup found after looking at the data are exploratory.
8. **Report** the design, each finding with its fix, the tests and corrections used, and any claims that should be labelled exploratory.

See [the pitfalls guide](references/pitfalls.md) for details and examples.

## Guardrails

- Do not change the analysis plan to reach significance. Do not drop outliers, switch tests or add covariates after seeing results without saying so.
- Do not silently apply a correction that changes the paper's conclusions. Show the researcher both versions and let them decide how to report it.
- The scan finds code patterns, not design flaws. Pseudoreplication and post hoc subgroup analyses need the researcher's description of the study.
- If the right analysis is unclear, say so and suggest consulting a statistician rather than guessing.

## Completion checklist

- [ ] Unit of observation, independent n and planned comparisons recorded
- [ ] `stats_scan.py` run; findings resolved or explained
- [ ] Independence and grouping checked
- [ ] Number of tests counted; correction applied or the omission justified
- [ ] Preprocessing fitted on training data only; split by group where needed
- [ ] Error bars labelled; effect sizes with intervals reported
