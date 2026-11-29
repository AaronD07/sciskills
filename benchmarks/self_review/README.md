# Can a short review skill catch a scientific mistake?

Each reviewer gets the original task, the same saved first draft, its tool history and a writable Python workspace. The skill adds 55 words asking the reviewer to devise and run an independent check. It names no field, suspected line, method or answer. Terra and Sonnet are the primary models. Haiku has its own secondary analysis.

| Task | What the researcher would use | What the grader checks |
|---|---|---|
| Observation timing | Two orbital periods from early OGLE eclipse observations | Orbital count on an independent, later observation window. Both forecasts must drift by at most 0.1 cycle over 500 days. |
| Conservative remapping | A runnable program for transferring a tracer forecast between ocean grids | Bounds, inventories, and regional budgets on the public input, equivalent budget equations, and changed forecast data. |
| Sparse fitting | A best-fit model with a compact proof of optimality | Exact rational objective, fitted coefficients, complete partition and validity of each proof leaf under the packet's size limit. |

The timing study deliberately selects observed stars with ambiguous single-frequency peaks. The remapping study uses site directions and tracer values from a public Terminal-Bench-Science packet to make new projections with independently checkable solutions. The sparse packets use manufactured calibration measurements. The results describe these selected tasks. [OGLE light curves](https://ogle.astrouw.edu.pl/ogle/ogle4/OCVS/smc/ecl/) · [Terminal-Bench-Science](https://github.com/harbor-framework/terminal-bench-science)

## Reproducing the study

The [protocol](protocol.md) specifies the development and fresh gates. The [reservation](reservations.json) fixes all 54 model-visible packet hashes, their private verification data and the initial [skill](SKILL.md). Keep the reservation, evaluation code and reports outside participant workspaces.

The subscription runners use the signed-in Codex and Claude Code CLIs on macOS. The isolated scientific Python tool uses the Homebrew interpreter and a dedicated copy of NumPy and SciPy. From the repository root, install the verifier dependencies in the host interpreter or virtual environment, then install the same wheels for the isolated tool.

```sh
python3 -m pip install --only-binary=:all: --target benchmark-runs/self-review/deps numpy==2.4.1 scipy==1.17.0
python3 -m unittest benchmarks.self_review.test_study benchmarks.self_review.test_observation benchmarks.self_review.test_remapping benchmarks.self_review.test_certificate
python3 -m benchmarks.self_review.study reserve
python3 -m benchmarks.self_review.study drafts --phase dev
```

The timing adapter fetches hash-checked public observations on its first use. The runner stores model events and complete UTF-8 submissions under the ignored directory `benchmark-runs/self-review/sessions/`. A repeated command validates completed assignments before continuing. A prior launch without a recorded outcome requires reconciliation before another session can start.

Independently replay development errors and record the submission fingerprints and supporting observations in `development-audit.json`. Run development reviews on eligible families, then fresh drafts and reviews. Each fresh gate checks the development receipts. The report command replays the saved submissions and records both directions of disagreement, including regressions on previously correct work.

```sh
python3 -m benchmarks.self_review.study reviews --phase dev
python3 -m benchmarks.self_review.study drafts --phase fresh
python3 -m benchmarks.self_review.study reviews --phase fresh
python3 -m benchmarks.self_review.study report
```

The report can also be replayed without a model subscription. After exporting the published deliverables, each entry in `results.json` identifies its artifact by its SHA-256 digest. The command below recomputes every reported grade using just the archive and the reservation.

```sh
python3 -m benchmarks.self_review.artifacts
```

### Additional Haiku development comparison

While first drafts were running, the project owner requested a comparison on Haiku's development drafts even in families that miss the primary screen. The decision preceded review outcomes. Run `python3 -m benchmarks.self_review.haiku` after the development audit and before generating the report. This uses the original frozen skill on all six Haiku drafts per such family. Results from this addition have no role in promotion or claims of repeatability. Fresh cases in those families stay sealed.
