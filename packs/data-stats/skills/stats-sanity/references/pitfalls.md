# Statistical pitfalls in analysis code

## Multiple comparisons

With 20 independent tests at α = 0.05 and no real effects, the chance of at
least one "significant" result is 1 − 0.95²⁰ ≈ 64%.

```python
from statsmodels.stats.multitest import multipletests
reject, p_adjusted, _, _ = multipletests(p_values, alpha=0.05, method="fdr_bh")
# or, in SciPy 1.11+: scipy.stats.false_discovery_control(p_values)
```

Count tests honestly: every gene, every time point, every subgroup and every
outcome variable tried counts, including ones dropped from the paper.

## Pseudoreplication

| Measured | Independent unit | n is |
| --- | --- | --- |
| 50 cells imaged from 3 mice per group | mouse | 3 per group |
| 4 technical replicate wells per sample | sample | number of samples |
| Daily measurements of 10 patients for a month | patient | 10 |

Average to the independent unit first, or model the grouping (mixed effects,
cluster-robust standard errors, `GroupKFold`).

## Leakage in model evaluation

Wrong:

```python
X = StandardScaler().fit_transform(X)               # sees the test rows
X_train, X_test, y_train, y_test = train_test_split(X, y)
```

Right:

```python
from sklearn.pipeline import make_pipeline
model = make_pipeline(StandardScaler(), LogisticRegression())
scores = cross_val_score(model, X, y, cv=GroupKFold(5), groups=patient_id)
```

Other leaks:
- selecting features using all the data
- tuning hyperparameters on the test set
- random splits of time series, where the future predicts the past
- near-duplicate samples landing on both sides of the split

## Standard deviation and error bars

- `np.std(x)` is the population SD (divides by n); `np.std(x, ddof=1)` and pandas `.std()` give the sample SD (n − 1). For small n the difference is large: about 15% at n = 4 (√(4/3) ≈ 1.15).
- SEM = SD / √n. Error bars showing SEM look smaller than SD bars; label which one is shown.
- n in the SEM must be the number of independent units.

## Interpreting tests

- A small p-value with a tiny effect is common in large datasets; report the effect size and its confidence interval.
- A large p-value means the data are compatible with no effect, not that there is none; consider an equivalence test if "no difference" is the claim.
- Two groups each "significantly different from control" does not mean they differ from each other; test that comparison directly.
- Many tests (t-test, ANOVA, Pearson correlation) assume something about distributions or variances. Check the assumption, or use a method that does not need it, and say which.

## Selection and stopping

- Testing, looking, then collecting more data until p < 0.05 inflates false positives (optional stopping).
- Choosing the subgroup, outcome or analysis after seeing the data makes the result exploratory. Label it so.
