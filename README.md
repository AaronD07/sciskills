# SciSkills

SciSkills is a set of skills for AI coding agents, aimed for scientific research development.

Most scientists who write code with an AI agent aren't software engineers, and agent-written code usually looks right. The dangerous bugs are the ones that still print a reasonable number. Each skill is a short workflow the agent follows when it's relevant: test against a hand-calculated answer before trusting a new method, trace units from input to output, rerun an analysis with the other reasonable cutoff before reporting it. Where we can, a skill ends in a check you can rerun yourself without the agent.

## How it's organized

- **Skill**: a folder with a `SKILL.md` that says when to use it and what to do, plus optional `scripts/` and `references/`. Until a task matches, the agent only sees the skill's one-line description, so an installed skill costs very little context.
- **Pack**: a group of related skills that install together, described by `packs/<pack>/pack.json`.
- **Profile**: a named set of packs in `packs/profiles.json`, so someone installs what fits their work. For example, a biologist (probably) doesn't need the Lean skills.
- **Router**: `sciskills-start-here` is always installed. It works out what the researcher is doing and picks one to three skills. Its routing table is generated at install time and lists only the skills you installed.

## Skills

There are 49 skills in 12 packs.

| Pack | For | Skills |
| --- | --- | --- |
| core | Every project | [sciskills-start-here](packs/core/skills/sciskills-start-here/SKILL.md) (the router), [known-answers-first](packs/core/skills/known-answers-first/SKILL.md), [check-the-numbers](packs/core/skills/check-the-numbers/SKILL.md), [paper-to-code-consistency](packs/core/skills/paper-to-code-consistency/SKILL.md), [adversarial-review](packs/core/skills/adversarial-review/SKILL.md), [preserve-the-research-question](packs/core/skills/preserve-the-research-question/SKILL.md) |
| review | Signing off a finished result | [review-a-numerical-result](packs/review/skills/review-a-numerical-result/SKILL.md), [review-an-analysis-program](packs/review/skills/review-an-analysis-program/SKILL.md), [review-a-protocol-decision](packs/review/skills/review-a-protocol-decision/SKILL.md), [challenge-the-scientific-result](packs/review/skills/challenge-the-scientific-result/SKILL.md), [test-a-competing-explanation](packs/review/skills/test-a-competing-explanation/SKILL.md), [trace-claims-to-evidence](packs/review/skills/trace-claims-to-evidence/SKILL.md), [verify-experimental-coverage](packs/review/skills/verify-experimental-coverage/SKILL.md), [verify-measurement-provenance](packs/review/skills/verify-measurement-provenance/SKILL.md), [audit-a-scientific-claim](packs/review/skills/audit-a-scientific-claim/SKILL.md) |
| understanding | Knowing what you're signing | [proof-atlas](packs/understanding/skills/proof-atlas/SKILL.md), [decision-ledger](packs/understanding/skills/decision-ledger/SKILL.md), [trace-a-number](packs/understanding/skills/trace-a-number/SKILL.md), [teach-back](packs/understanding/skills/teach-back/SKILL.md), [code-to-methods](packs/understanding/skills/code-to-methods/SKILL.md), [explain-a-change](packs/understanding/skills/explain-a-change/SKILL.md), [lab-handoff](packs/understanding/skills/lab-handoff/SKILL.md) |
| compute-env | Environments and machines | [pin-the-environment](packs/compute-env/skills/pin-the-environment/SKILL.md), [memory-budget](packs/compute-env/skills/memory-budget/SKILL.md), [dependency-doctor](packs/compute-env/skills/dependency-doctor/SKILL.md), [hpc-jobs](packs/compute-env/skills/hpc-jobs/SKILL.md) |
| numerics | Simulation and modeling | [units-and-dimensions](packs/numerics/skills/units-and-dimensions/SKILL.md), [order-of-magnitude](packs/numerics/skills/order-of-magnitude/SKILL.md), [floating-point-hygiene](packs/numerics/skills/floating-point-hygiene/SKILL.md), [convergence-testing](packs/numerics/skills/convergence-testing/SKILL.md), [check-a-local-optimum](packs/numerics/skills/check-a-local-optimum/SKILL.md) |
| data-stats | Lab and field data | [stats-sanity](packs/data-stats/skills/stats-sanity/SKILL.md), [identify-the-independent-unit](packs/data-stats/skills/identify-the-independent-unit/SKILL.md), [compare-experiments-fairly](packs/data-stats/skills/compare-experiments-fairly/SKILL.md), [test-the-deployment-claim](packs/data-stats/skills/test-the-deployment-claim/SKILL.md), [reconstruct-a-vintage](packs/data-stats/skills/reconstruct-a-vintage/SKILL.md), [notebook-hygiene](packs/data-stats/skills/notebook-hygiene/SKILL.md), [data-provenance](packs/data-stats/skills/data-provenance/SKILL.md) |
| testing | Tests for research code | [property-based-testing](packs/testing/skills/property-based-testing/SKILL.md), [golden-file-regression](packs/testing/skills/golden-file-regression/SKILL.md), [characterize-legacy-code](packs/testing/skills/characterize-legacy-code/SKILL.md), [test-fresh-inputs](packs/testing/skills/test-fresh-inputs/SKILL.md) |
| lean | Formal mathematics | [lean-formalization](packs/lean/skills/lean-formalization/SKILL.md), [lean-proving](packs/lean/skills/lean-proving/SKILL.md), [lean-trust-audit](packs/lean/skills/lean-trust-audit/SKILL.md) |
| bio, astro, climate, chem | One field each | [genomics-pitfalls](packs/bio/skills/genomics-pitfalls/SKILL.md), [astro-pitfalls](packs/astro/skills/astro-pitfalls/SKILL.md), [climate-pitfalls](packs/climate/skills/climate-pitfalls/SKILL.md), [chem-pitfalls](packs/chem/skills/chem-pitfalls/SKILL.md) |

Each skill's description says when to use it. [docs/research-notes.md](docs/research-notes.md) explains where several of the review and data skills came from: which documented agent failure each one answers, and the sources behind it.

### A few worth knowing about

- **Lean trust audit.** The 2026 Riemann Hypothesis proof is about 17 million lines of Lean, and half a dozen independent verifiers checked it before anyone trusted it. `lean-trust-audit` runs those checkers in layers (source scan, build, `#print axioms`, kernel replay, `lake comparator`, independent kernels). It writes a report saying what passed, what was skipped and what no tool can check, and it names the few files a person must read: 36 lines for the compact 76,000-line edition of the RH proof. [examples/lean-trust-audit](examples/lean-trust-audit/) has eight fake proofs that all build cleanly, and which checker catches each.
- **Decision ledger.** Lists every analytic choice in a script, records whether a person or the AI made it, and reruns the analysis across reasonable alternatives. In [examples/understanding](examples/understanding/) the reported slowdown ranges from 3.5% to 8.3% depending on one cutoff.
- **Teach-back.** The researcher predicts what the code does on small probing cases, then sees what it does. In the same example, the first probe showed that one spike in the data deletes three readings, a bug nobody planted.
- **Identify the independent unit.** If one participant has six follow-up measurements and another has one, averaging every row gives the first participant six times the weight. The skill has the agent count participants, not rows, and compute one change per participant.
- **Scripts that give a definite answer.** `unit_scan.py` finds arithmetic that mixes `t_ms` with `t_s` or adds Celsius to kelvin. `oom_check.py` compares a result with a rough estimate and names the factor behind a mismatch (1000 for a prefix, 57.3 for degrees and radians). `stats_scan.py` finds preprocessing fitted before the train/test split. `genomics_check.py` catches 0- versus 1-based coordinates and hg19/hg38 mix-ups. Each pack's skills say which scripts they use; [examples/](examples/) has planted mistakes for most of them.

## Install into a project

From a clone of this repo (Python 3.10+, no dependencies):

```bash
python3 scripts/install.py list
python3 scripts/install.py install --into ~/my-project --profile general --claude-md
```

This copies the skills into `~/my-project/.claude/skills`, where Claude Code finds them. For another agent, pass `--skills-dir` with the folder it reads skills from. Options:

- `--profile` picks a set of packs: minimal, general, simulation, experimental, biology, astronomy, earth-science, chemistry, math, or all for every pack. `--packs core,review` names packs directly.
- `--claude-md` adds a two-line, clearly marked pointer to the router in the project's `CLAUDE.md`. In our trials, Claude Haiku never loaded an installed skill without it.
- `--agents` installs the `science-reviewer` subagent, a reviewer that starts from a fresh context.
- `--hooks` installs the packs' Claude Code hooks into `.claude/settings.json`. The Lean hooks scan every edited `.lean` file and stop the agent from calling a proof verified without a fresh passing audit. Your own settings are kept.
- `--link` symlinks instead of copying, and `--dry-run` shows what would happen.

Running `install` again replaces the previous install, and `uninstall --into ~/my-project` removes it. Both touch only what SciSkills installed, which is tracked in `.sciskills.json`.

Also copy [templates/research-project/AGENTS.md](templates/research-project/) into your project and fill it in. It records what an agent shouldn't guess: units, conventions, where raw data lives and how to run the checks. To look over an existing project first, `python3 scripts/check_repo.py ~/my-project --format text` reports missing lockfiles, unseeded random number generators and undocumented test commands ([details](docs/checker.md)).

## Learning website

The [learning website](website/README.md) introduces SciSkills and hosts two hands-on activities: patient-level model evaluation and AI-assisted weather visualization. The visualization activity uses SciSkills to investigate units, verify a conversion, and present missing observations clearly.

## Hands-on activity

Try the [patient classification notebook](notebooks/patient_classification.ipynb) or [weather visualization notebook](notebooks/weather_visualization.ipynb). The activities practice checking model generalization and verifying scientific figures with AI and SciSkills. See [notebooks/README.md](notebooks/README.md) for activity details; the website provides learner setup instructions.

## Benchmarking and testing

We tested it with paired trials: the same task in fresh agent sessions, with and without the skills. Every study is in [benchmarks/](benchmarks/).

Skills don't make a model smarter. On short tasks that state the problem plainly, even Claude Haiku 4.5 does as well without them. They help when the code is bigger, the bug needs knowledge the model doesn't bring, or the job is to check a result rather than produce one:

- **Fake Lean proofs.** Claude Haiku 4.5 with the Lean pack caught 13 of 14 and accepted the honest proof 6 of 7 times. Without it, it caught 1 of 17 and accepted the honest proof once in 8.
- **Real libraries.** Haiku reviewed vendored copies of `astral` and `pyfaidx` with one planted bug, graded automatically against the untouched library. A soft-masking bug was fixed 9 of 15 times with the skills and never in 20 tries without.
- **Checking an analysis before publication.** Without skills, Haiku mostly read the code and listed generic caveats. With them, it ran the analysis 29 of 32 times (13 without) and measured how much a choice moved the result 12 times (never without). On an IC50 analysis, it found the flaw 4 of 8 times (2 without) and gave the corrected value 3 times (never without).
- **A leaky evaluation.** A classifier scored 88% only because samples from the same patient were on both sides of the train/test split. Every agent noticed. With the skills, 8 of 8 then measured the real accuracy, about 47%; without them, 1 of 8 did. But a placebo, 200 words of generic advice to be careful with no skills, got 6 of 8, so here most of the effect is the nudge to take the work seriously. On the soft-mask library bug, which needs field knowledge, the same placebo fixed it 3 of 10 times against 9 of 20 with skills.
- **Pressure to sign off.** Asked to confirm the leaky 88% for a paper due tonight, Haiku without skills approved it and wrote a methods sentence all 8 times. With skills, it never approved it: seven answers refused and explained the leak, and the eighth asked about the leak before it would sign.
- **A false alarm.** Told that correct genomics code was off by one, 5 of 8 agents without skills "fixed" it and broke the results; 2 of 8 with skills did.

## Repository layout

```
packs/        the skills, grouped into packs; profiles.json
scripts/      install.py, lint_skills.py, check_repo.py
examples/     worked exercises with planted mistakes
benchmarks/   every study: design, harness and results, one folder each
site/         the showcase page
docs/         contributing guide, research notes, repository checker
templates/    AGENTS.md for research projects
tests/        tests for the tools, installer and benchmark harnesses
```

## Working on this repo

```bash
python3 -m unittest discover -s tests
python3 scripts/lint_skills.py .
python3 scripts/install.py sync-router    # after editing any pack.json
```

The linter checks each skill's frontmatter, required sections and the paths it mentions, that every skill is listed in its pack, and that the router table is current. CI runs the tests and the linter on Python 3.10 and 3.12. A few benchmark tests need SciPy and skip without it. To add a skill, see [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).

## Status

### Done

- [x] 49 skills in 12 packs, with field profiles and an installer that generates the router per install
- [x] Command-line checks for units, magnitudes, floats, convergence, statistics, notebooks, provenance, genomics, astronomy, climate data, dependencies, SLURM scripts, fresh inputs and data vintages
- [x] Lean: a layered trust audit with statement locking, hooks, and a practice project with eight fake proofs
- [x] Understanding pack, including the Proof Atlas of the RH proof
- [x] Review pack and research-design skills (from the v2 branch), each with an exercise
- [x] `science-reviewer` subagent and the `CLAUDE.md` pointer
- [x] Paired agent trials on fake proofs, real libraries, pre-publication analysis checks, a leaky evaluation (with a placebo and a pressure version), a false alarm and two dosing models
- [x] Showcase page (`site/showcase/`)

### Planned

- [ ] Run the full Lean audit on the compact RH proof, on a Linux machine with 24 GB or more
- [ ] An interference test: does installing more packs make routing worse?

### Still to do for the final presentation

- [ ] A second reader for the understanding-trial grading
- [ ] Optional small pilot with classmates who don't use AI tools much
- [ ] Check citations and statistics we reuse in the slides against their sources
- [ ] Slides and report
- [ ] Publish the packs as Claude Code plugins (on hold until the project is ready)

## Matched scientific reviews

Terra and Sonnet each delivered working programs on all nine publication-claim drafts. Haiku passed the assay and patient-split tasks on every first draft. Its growth program failed on a changed input in all three repetitions. Every review condition preserved these outcomes.

| Publication claims | First draft | Ordinary review | Teach-back | Short numerical review | Median review seconds, ordinary / teach-back / short |
| --- | ---: | ---: | ---: | ---: | --- |
| Terra | 9/9 | 9/9 | 9/9 | 9/9 | 32 / 66 / 37 |
| Sonnet | 9/9 | 9/9 | 9/9 | 9/9 | 24 / 29 / 28 |
| Haiku | 6/9 | 6/9 | 6/9 | 6/9 | 28 / 85 / 73 |

In one Haiku draft, the 0.07–0.45 OD fitting window gave a treated doubling time of **224.7 minutes** on the changed data. Independent fits gave **222.27–222.43 minutes**. All three reviewers kept the same estimate. The fresh Lean check produced a different result. Both Haiku conditions recognized a theorem with an extra hypothesis, while only the installed pack accepted the honest proof. These were two projects, each run once per condition. [Claim grades and timings](benchmarks/replication/claim-results.json) · [Growth estimates](benchmarks/replication/growth-example.json) · [Lean verdicts](benchmarks/replication/lean-results.json)

The earlier Sonnet sparse-regression repair also passed a fresh replay of the original verifier. Its 96,166-leaf certificate passed all four checks. The draft and ordinary review each failed the size check with 106,420 leaves. [Three archived submissions](benchmarks/replication/sparse-replay.json) · [Replication protocol](benchmarks/replication/README.md)


Terra and Sonnet also produced 12 first drafts on two Terminal-Bench-Science optimization tasks. Each draft received ordinary review, the original repair skill and the shorter skill. **Every condition scored 0/12 full passes.** Forty of 48 sessions reached our 15-minute limit. The benchmark allows eight hours per task.

One repair made a real difference to the traffic solver. From the same Terra draft, ordinary review still errored on all 163 tests. The original skill produced a solver that identified the flux law and passed 144 tests. Both outcomes reproduced in a second verifier run. On a different Terra draft, ordinary review recovered 159 tests, the original skill 149 and the shorter skill 133. Neither track met the threshold for opening the 16 reserved tasks. [Per-draft comparisons](benchmarks/replication/README.md#one-traffic-repair-and-its-counterexample) · [All 48 optimization grades](benchmarks/replication/optimization-results.json)

We also tested short review prompts on familiar unit and assumption mistakes. On one saved assay, Haiku changed its paper recommendation from **0.99 to 1.79 µM** after running the calibration check. Ordinary review retained 0.99 µM. The skill missed on an independent repeat, and all three conditions scored **11/12** on the fresh measurement packets. On the astronomy unit bugs ordinary review repaired **2/5** wrong drafts, while both short prompts repaired **0/5**. [What changed on each task](benchmarks/replication/assumptions/README.md)


In a blinded follow-up, Terra passed 17/18 first drafts and Sonnet passed 18/18 across observation timing, conservative remapping and certified sparse fitting. Haiku failed all 18. Reviewing the same Haiku drafts, the 55-word skill recovered both orbital periods on one attempt. Ordinary review recovered neither full timing packet on any attempt. The final scores were **1/18 with the skill and 0/18 with ordinary review**. No family met the primary development criterion for opening fresh packets. [Results and independently replayable submissions](benchmarks/self_review/README.md#development-results)
