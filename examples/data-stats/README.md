# Data and statistics exercise

An analysis script and a notebook with planted problems. The scanners read the
files without running them, so no scientific packages need to be installed.

## Statistics

```bash
python3 packs/data-stats/skills/stats-sanity/scripts/stats_scan.py examples/data-stats
```

```
expression_analysis.py:17 [multiple-tests, warning] ttest_ind inside a loop with no multiple-comparison correction ...
expression_analysis.py:26 [fit-before-split, warning] scaler is fitted before the train/test split on line 27 ...
expression_analysis.py:34 [ddof, info] np.std without ddof uses the population formula (ddof=0) ...
```

- **Multiple tests.** One t-test per gene at α = 0.05. With 20,000 genes and no real effect, about 1,000 would be called significant. Fix: collect the p-values and apply Benjamini–Hochberg (`multipletests(p, method="fdr_bh")`).
- **Leakage.** The scaler learns the mean and SD of all samples, the test samples included, before the split. Fix: split first, or put the scaler and the model in one `Pipeline` and cross-validate it.
- **ddof.** `np.std` gives the population SD. Error bars over a few replicates usually want the sample SD (`ddof=1`), and the figure should say whether it shows SD or SEM.

The scanner cannot see design problems. Before trusting the classifier, ask whether
several samples come from the same patient or plate. If they do, split by group
(`GroupKFold`).

## Notebook

```bash
python3 packs/data-stats/skills/notebook-hygiene/scripts/nb_check.py examples/data-stats
```

```
exploration.ipynb [out-of-order, warning] cells ran out of order (execution counts in page order: [1, 2, 6, 5, 7, 8]) ...
exploration.ipynb cell 4 [use-before-def, error] reads `baseline`, which is first assigned in cell 5 ...
exploration.ipynb cell 3 [absolute-path, warning] hard-coded path into a home directory ...
exploration.ipynb cell 7 [error-output, error] saved output contains an error: KeyError
exploration.ipynb [no-seed, warning] draws random numbers but never sets a seed ...
```

The normalization cell divides by `baseline`, which is computed in the cell below it.
It worked only because the author ran the cells out of order. Run top to bottom,
the notebook fails, so the saved numbers came from a state nobody can recreate.

## Provenance

```bash
python3 packs/data-stats/skills/data-provenance/scripts/provenance.py record \
  --data examples/data-stats/expression_analysis.py --out /tmp/demo/provenance.json --seed 0
python3 packs/data-stats/skills/data-provenance/scripts/provenance.py verify /tmp/demo/provenance.json
```

`record` stores the input's hash, the git commit and the environment. `verify`
reports any input that has changed since.
