# Data and statistics example: an analysis that finds what it wants to find

## The situation

A lab compares gene activity in treated and untreated samples. Two files hold
the work:

- `expression_analysis.py` tests every gene for a difference between the two
  groups, trains a simple model to tell treated from untreated samples, and
  computes error bars for a figure.
- `exploration.ipynb` is a Jupyter notebook, the interactive document many
  scientists work in, where code is split into cells that can be run one at a
  time and in any order.

Both look like normal lab code. Both contain mistakes that make results look
stronger or more certain than they are. These are among the most common
problems in published data analysis.

## What is wrong in the analysis script

**Testing thousands of genes, one at a time.** The script runs a separate
statistical test on each gene and calls any gene with p < 0.05 "different".
That threshold means a 1 in 20 chance of a false alarm per test. Across 20,000
genes, about 1,000 would look significant even if the treatment did nothing at
all. The standard fix is a correction for testing many things at once, and the
script doesn't apply one.

**The model peeks at the test.** To judge a predictive model fairly, you hide
some samples, train on the rest, and test on the hidden ones. Here the data
are rescaled using averages computed from all the samples, hidden ones
included, before the split. The model has indirectly seen the test data, so its
accuracy is overstated. This is called leakage.

**Error bars from the wrong formula.** The error bars use the formula for an
entire population rather than for a small sample. With three or four replicates
this makes them noticeably too small, and the figure doesn't say which kind of
error bar it shows.

The statistics checker found all three by reading the code, without running it.
It also has a limit worth knowing: it can't see the design of the experiment.
If several samples come from the same patient or the same plate, they aren't
independent, and no amount of code checking will reveal that. The skill tells
the agent to ask.

## What is wrong in the notebook

The notebook checker found five problems. The most serious: one cell divides
by a value called `baseline` that is calculated in the cell *below* it. It only
worked because the author happened to run the cells out of order. Anyone who
opens the notebook and runs it from top to bottom gets an error. So the numbers
saved in the notebook came from a sequence of steps nobody wrote down and nobody
can repeat.

The others: cells run out of order in general, a file path that only exists on
the author's computer, an error message saved in the output, and random numbers
drawn without fixing the starting point, so every run gives different results.

## Why it matters

Each of these mistakes pushes in the same direction: more "significant" genes,
a better-looking classifier, tighter error bars, results that can't be checked.
None produces an error message. An AI assistant asked to "analyse this data"
can write any of them, and a reviewer reading the paper can't see them. The
checks take seconds and point to the exact line.

## Try it yourself

From the top folder of this repository (the checkers only read the files, so no
scientific packages are needed):

```bash
python3 packs/data-stats/skills/stats-sanity/scripts/stats_scan.py examples/data-stats
python3 packs/data-stats/skills/notebook-hygiene/scripts/nb_check.py examples/data-stats
```

A third tool records exactly which data, code version and software produced a
result, and later tells you if any of them changed:

```bash
python3 packs/data-stats/skills/data-provenance/scripts/provenance.py record \
  --data examples/data-stats/expression_analysis.py --out /tmp/demo/provenance.json --seed 0
python3 packs/data-stats/skills/data-provenance/scripts/provenance.py verify /tmp/demo/provenance.json
```

The fixes, for reference: correct the p-values with Benjamini–Hochberg
(`multipletests(p, method="fdr_bh")`), split the data before rescaling (or put
both steps in one scikit-learn `Pipeline`), use `np.std(values, ddof=1)`, and
restart the notebook and run it top to bottom.
