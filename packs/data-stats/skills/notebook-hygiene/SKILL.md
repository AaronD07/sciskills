---
name: notebook-hygiene
description: Find hidden state and reproducibility problems in Jupyter notebooks, such as cells run out of order, variables defined in a later cell, saved error outputs, hard-coded personal paths and missing random seeds, and turn a notebook into something that reruns from top to bottom. Use when reviewing, sharing or publishing a notebook, when a notebook's results cannot be reproduced, or before turning notebook code into a script or package.
---

# Notebook hygiene

Use whenever a notebook's output will be shared, published or built on. Notebooks keep state between cells, so a notebook can show results that its own code, run from the top, would not produce.

## Workflow

1. **Check without running.** Run `python3 scripts/nb_check.py NOTEBOOK.ipynb` (or a folder) from this skill's folder. It reports:
   - out-of-order execution
   - code cells that were never run
   - names read in a cell but only assigned in a later cell
   - saved error outputs
   - hard-coded home-directory paths
   - `%run` or `exec` of other files
   - randomness with no seed
2. **Fix what it finds, in the notebook's own order.** Move definitions above their uses, and replace absolute paths with paths relative to the project. Set seeds once near the top (see `pin-the-environment`). Delete or fix cells that only work after a manual step.
3. **Rerun from a clean kernel.** Restart the kernel and run all cells, either in Jupyter or with `jupyter nbconvert --to notebook --execute --output rerun.ipynb NOTEBOOK.ipynb`. A notebook is reproducible only if this works. If it fails or the numbers change, that is the finding. Do not overwrite the original's outputs until the user agrees.
4. **Compare the key numbers.** Compare the headline results of the original notebook and the rerun. Differences mean the original depended on hidden state, an old data file or randomness. Report them; do not choose which one is "right" without the researcher.
5. **Move durable code out.** Put functions used by more than one notebook, and anything that needs tests, into a `.py` module the notebook imports. Test that module (`known-answers-first`). Keep the notebook for exploration and figures.
6. **Record provenance** for any result that leaves the notebook (`data-provenance`).
7. **Report** the findings, what was changed, whether a clean rerun reproduced the results, and any differences.

## Guardrails

- Do not delete outputs or cells the researcher may need without asking. Work on a copy if in doubt.
- Do not "fix" a use-before-definition by reordering cells if that changes what the analysis does. Ask.
- A notebook that passes `nb_check.py` can still depend on files, environment variables or a database outside it. Only a clean rerun on a fresh environment shows it reproduces.

## Completion checklist

- [ ] `nb_check.py` run; every finding fixed or explained
- [ ] Clean-kernel rerun done (or why not stated)
- [ ] Headline numbers compared between original and rerun
- [ ] Shared code moved to a tested module where useful
- [ ] Seeds, paths and data versions recorded
