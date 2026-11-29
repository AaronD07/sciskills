# Can a short review skill catch a scientific mistake?

Each reviewer gets the original task, the same saved first draft, its tool history and a writable Python workspace. The skill adds 55 words asking the reviewer to devise and run an independent check. It names no field, suspected line, method or answer. Terra and Sonnet are the primary models. Haiku has its own secondary analysis.

| Task | What the researcher would use | What the grader checks |
|---|---|---|
| Observation timing | Two orbital periods from early OGLE eclipse observations | Orbital count on an independent, later observation window. Both forecasts must drift by at most 0.1 cycle over 500 days. |
| Conservative remapping | A runnable program for transferring a tracer forecast between ocean grids | Bounds, inventories, and regional budgets on the public input, equivalent budget equations, and changed forecast data. |
| Sparse fitting | A best-fit model with a compact proof of optimality | Exact rational objective, fitted coefficients, complete partition and validity of each proof leaf under the packet's size limit. |

The timing study deliberately selects observed stars with ambiguous single-frequency peaks. The remapping study uses site directions and tracer values from a public Terminal-Bench-Science packet to make new projections with independently checkable solutions. The sparse packets use manufactured calibration measurements. The results describe these selected tasks. [OGLE light curves](https://ogle.astrouw.edu.pl/ogle/ogle4/OCVS/smc/ecl/) · [Terminal-Bench-Science](https://github.com/harbor-framework/terminal-bench-science)

## Development results

| Full first drafts passed | Observation timing | Conservative remapping | Certified sparse fitting |
|---|---:|---:|---:|
| GPT-6.1 Terra | 5/6 | 6/6 | 6/6 |
| Claude Sonnet 5.5 | 6/6 | 6/6 | 6/6 |
| Claude Haiku 4.5 | 0/6 | 0/6 | 0/6 |

All 54 drafts completed naturally. An independent audit reproduced the 19 failures. Terra reported 1.35935 days for a star with a 0.67968355-day orbit. Its own 160 observations supported the shorter period, and a later observing window confirmed 367.81 cycles of accumulated forecast error. Sonnet passed both packets in each family. None met the primary recurrence gate. All 48 fresh packets remain sealed from participant sessions. [Audit of the failed drafts](development-audit.json)

Across 18 paired Haiku development reviews, **the 55-word skill repaired 1/18 drafts and ordinary review repaired 0/18**. Each arm reviewed the same six distinct problems, three drafts per problem. There was one skill-only full pass, zero ordinary-only full passes and 17 pairs where both failed. All 36 reviews ended naturally using the subscription clients. The single repair occurred on one of three attempts at the same packet. This experiment establishes recurring Haiku errors but gives no evidence of a repeatable full-task repair. [All 90 session grades](results.json) · [Replayable submitted deliverables](submissions.json.gz)

| Haiku development task | Draft passes | Ordinary review passes | Skill review passes |
|---|---:|---:|---:|
| Observation timing | 0/6 | 0/6 | 1/6 |
| Conservative remapping | 0/6 | 0/6 | 0/6 |
| Certified sparse fitting | 0/6 | 0/6 | 0/6 |

The clearest repair was on Haiku's third draft of the second timing packet. Its first draft submitted periods of 0.68432913 and 0.72366373 days. Ordinary review found the full-period candidates but chose peaks at 0.99883442 and 0.81792630 days, accumulating **250.28 and 305.65 cycles** of drift. The skill review followed up on a discrepancy already visible in the draft's calculations. It fitted three harmonics across 5,000 trial periods and refined the two minima, returning **1.997620 and 1.635865 days**. Later observations put the drift at **0.00346 and 0.00092 cycles**. Its final explanation mistakenly described the original periods as half-orbit peaks. That description applies to ordinary review's periods. Both reviews failed on the other five timing drafts. [Comparison of all six timing pairs](observation-comparison.json)

Two comparisons show the limits of the prompt. In remapping, both reviews reported success on a solver whose predicted concentration changed by **0.00003565** when given equivalent budget equations. The permitted change was **0.0000002**. In sparse fitting, both reviews repaired a structurally invalid proof while preserving the exact optimum. The skill produced **27,132 leaves** and ordinary review produced **3,406**, both above the **2,158** limit. On a different draft of that packet, ordinary review recovered the optimal fit with an invalid proof. The skill review lost a previously correct objective calculation. These partial changes are recorded separately from full task passes. [Per-condition grades and metrics](results.json)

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
