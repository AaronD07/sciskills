# SciSkills

SciSkills is a set of skills for AI coding agents, aimed at the mistakes that hurt research code: a unit converted twice, zeros silently dropped as missing data, test data leaking into a fit, an environment nobody else can rebuild. We're building it for a Caltech CS 143 project.

Most scientists who write code with an AI agent aren't software engineers, and agent-written code usually looks right. The dangerous bugs are the ones that still print a reasonable number. Each skill is a short workflow the agent follows when it's relevant. For example: test against a hand-calculated answer before trusting a new method, trace units from input to output, or reproduce a suspected bug before reporting it. Where we can, a skill ends in a check you can rerun yourself without the agent.

## How it's organized

- **Skill**: a folder with a `SKILL.md` that says when to use it and what to do, plus optional `scripts/` and `references/`. Until a task matches, the agent only sees the skill's one-line description, so an installed skill costs very little context.
- **Pack**: a group of related skills that install together, described by `packs/<pack>/pack.json`.
- **Profile**: a named set of packs in `packs/profiles.json`. Profiles let someone install what fits their work (a biologist doesn't need the Lean skills).
- **Router**: `sciskills-start-here` is always installed. It asks the researcher a few plain questions and picks which skills to follow. Its routing table is generated at install time and lists only the skills you installed.

## Skills available now

| Pack | Skill | Use it when |
| --- | --- | --- |
| core | [sciskills-start-here](packs/core/skills/sciskills-start-here/SKILL.md) | You're not sure which check a task needs |
| core | [known-answers-first](packs/core/skills/known-answers-first/SKILL.md) | Writing tests, or about to trust a new numerical method |
| core | [check-the-numbers](packs/core/skills/check-the-numbers/SKILL.md) | Handling measurements, units, missing values or NaN |
| core | [paper-to-code-consistency](packs/core/skills/paper-to-code-consistency/SKILL.md) | Implementing or checking a method from a paper or protocol |
| core | [adversarial-review](packs/core/skills/adversarial-review/SKILL.md) | Reviewing an analysis or AI-written code; results look too good |
| compute-env | [pin-the-environment](packs/compute-env/skills/pin-the-environment/SKILL.md) | Sharing a project, or results differ between machines |
| compute-env | [memory-budget](packs/compute-env/skills/memory-budget/SKILL.md) | Running out of RAM or GPU memory, or scaling up |
| compute-env | [dependency-doctor](packs/compute-env/skills/dependency-doctor/SKILL.md) | An import or install fails, or code broke after an upgrade |
| compute-env | [hpc-jobs](packs/compute-env/skills/hpc-jobs/SKILL.md) | Writing or debugging SLURM jobs on a cluster |
| lean | [lean-formalization](packs/lean/skills/lean-formalization/SKILL.md) | Stating a theorem in Lean so it means what you intend |
| lean | [lean-proving](packs/lean/skills/lean-proving/SKILL.md) | Writing Lean proofs, or setting up Lean and Mathlib |
| lean | [lean-trust-audit](packs/lean/skills/lean-trust-audit/SKILL.md) | Deciding whether a Lean proof can be trusted |
| numerics | [units-and-dimensions](packs/numerics/skills/units-and-dimensions/SKILL.md) | Converting units, or a result off by a conversion-sized factor |
| numerics | [order-of-magnitude](packs/numerics/skills/order-of-magnitude/SKILL.md) | About to trust or report a computed physical number |
| numerics | [floating-point-hygiene](packs/numerics/skills/floating-point-hygiene/SKILL.md) | Float comparisons, long sums, overflow, NaN |
| numerics | [convergence-testing](packs/numerics/skills/convergence-testing/SKILL.md) | A result depends on a step size, grid or sample count |
| data-stats | [stats-sanity](packs/data-stats/skills/stats-sanity/SKILL.md) | Hypothesis tests, error bars, model evaluation |
| data-stats | [notebook-hygiene](packs/data-stats/skills/notebook-hygiene/SKILL.md) | Sharing or rerunning a Jupyter notebook |
| data-stats | [data-provenance](packs/data-stats/skills/data-provenance/SKILL.md) | Tracing which data and code produced a result |
| testing | [property-based-testing](packs/testing/skills/property-based-testing/SKILL.md) | Rules that must always hold, but no exact expected values |
| testing | [golden-file-regression](packs/testing/skills/golden-file-regression/SKILL.md) | Refactoring or upgrading code whose results are trusted |
| testing | [characterize-legacy-code](packs/testing/skills/characterize-legacy-code/SKILL.md) | Changing inherited, untested or ported code |
| bio | [genomics-pitfalls](packs/bio/skills/genomics-pitfalls/SKILL.md) | Joining or overlapping BED, VCF, GTF or gene tables |
| astro | [astro-pitfalls](packs/astro/skills/astro-pitfalls/SKILL.md) | Catalogs, coordinates, photometry, time scales, cosmology |
| climate | [climate-pitfalls](packs/climate/skills/climate-pitfalls/SKILL.md) | Averaging or converting gridded climate and Earth-science data |
| chem | [chem-pitfalls](packs/chem/skills/chem-pitfalls/SKILL.md) | Molecules, energies, concentrations and chemical datasets |
| understanding | [proof-atlas](packs/understanding/skills/proof-atlas/SKILL.md) | Understanding a large Lean proof you did not write |
| understanding | [decision-ledger](packs/understanding/skills/decision-ledger/SKILL.md) | Which choices a result rests on, and whether it survives alternatives |
| understanding | [trace-a-number](packs/understanding/skills/trace-a-number/SKILL.md) | Where a number in a result came from |
| understanding | [teach-back](packs/understanding/skills/teach-back/SKILL.md) | Checking a researcher can predict what their code does |
| understanding | [code-to-methods](packs/understanding/skills/code-to-methods/SKILL.md) | Writing or checking a methods section against the code |
| understanding | [lab-handoff](packs/understanding/skills/lab-handoff/SKILL.md) | Someone is leaving, or you are inheriting their code |
| understanding | [explain-a-change](packs/understanding/skills/explain-a-change/SKILL.md) | Reviewing what a code change did to the science |

## Understanding what you built

Correctness checks will be absorbed into better models. The need to understand what a piece of code or a proof actually does will not. A correct proof that nobody can follow teaches nothing, and an analysis nobody can explain cannot be defended. The understanding pack makes AI-built work legible to the people who sign it:

- **Proof Atlas** (`proof-atlas`): maps a Lean proof from its source in seconds. On the 113,650-line Riemann Hypothesis proof it finds the spine every route to the theorem passes through (`New.grh` → `star_inequality` → `integral_forms_long` → …). This matches the authors' own outline, and `site/proof-atlas/` is an explorable page built from it.
- **Decision ledger and multiverse** (`decision-ledger`): lists every analytic choice in a script, records whether a person or the AI made it, and reruns the analysis across reasonable alternatives. In the example, the reported effect ranges from 3.5% to 8.3% depending on one cutoff.
- **Trace a number** (`trace-a-number`): the recipe behind any printed value, covering its files, fields, parameters and the lines in execution order.
- **Teach-back** (`teach-back`): the researcher predicts what the code does on probing cases before seeing it. In the example, the first case revealed a real bug: one spike deletes three readings.
- **Code to methods** (`code-to-methods`): a methods section written from, and checked against, what the code actually does.
- **Explain a change** (`explain-a-change`): what an edit to analysis code did to the science (changed parameters, new buried thresholds, functions whose behaviour changed, and how far each result moved), not just which characters changed.
- **Lab handoff** (`lab-handoff`): before a student or postdoc leaves, a generated handoff for the whole codebase, and the questions only they can answer.

See [examples/understanding](examples/understanding/).

## The Lean pack

The Lean pack came out of the 2026 Riemann Hypothesis proof: about 17 million lines of Lean, checked by half a dozen independent verifiers before anyone trusted it. `lean-trust-audit` runs those same checkers in layers (source scan, build, `#print axioms`, kernel replay, `lake comparator`, independent kernels) and writes a trust report saying what passed, what was skipped and what no tool can check. It also lists the few files a person must read to trust a proof. For the compact 76,000-line edition of the RH proof, that is 36 lines.

[examples/lean-trust-audit](examples/lean-trust-audit/) has a practice project with eight fake proofs that all build cleanly, and a table of which checker catches each one.

## The numerics pack

Four skills for simulation and modeling code, each with a script that gives a definite answer:

- `unit_scan.py` finds arithmetic that mixes unit suffixes (`t_ms + t_s`), trig on degree-named values, Celsius added to Kelvin, and bare conversion factors.
- `oom_check.py` compares a result with a back-of-envelope estimate and names the factor that explains a mismatch: ×1000 for a prefix, 57.3 for degrees and radians, 3600 for hours.
- `fp_scan.py` finds NaN comparisons, exact float equality and silently overflowing integer types.
- `convergence.py` measures a solver's observed order of accuracy and gives a Richardson estimate of the remaining error.

[examples/numerics](examples/numerics/) walks through a projectile and a cooling model with planted mistakes that each tool catches.

## The data-stats pack

For lab and field data analysis:

- `stats_scan.py` finds hypothesis tests run in a loop without a multiple-comparison correction, preprocessing fitted before the train/test split (leakage), fitting on test data, and `np.std` without an explicit `ddof`.
- `nb_check.py` finds notebooks run out of order, variables used before the cell that defines them, saved errors, personal paths and unseeded randomness.
- `provenance.py` records the hashes of a result's input data, the git commit and package versions, and later reports anything that changed.

The skills also cover what no scan can see, such as pseudoreplication and post hoc subgroup analyses. [examples/data-stats](examples/data-stats/) has a planted analysis script and notebook.

## Install into a project

From a clone of this repo (Python 3.10+, no dependencies):

```bash
python3 scripts/install.py list
python3 scripts/install.py install --into ~/my-project --profile general
```

This copies the skills into `~/my-project/.claude/skills`, where Claude Code finds them. For another agent, pass `--skills-dir` with the folder it reads skills from. Other useful options:

- `--packs core,compute-env` installs specific packs instead of a profile.
- `--link` symlinks instead of copying, so edits in this repo show up in the project immediately.
- `--dry-run` shows what would be installed without writing anything.
- `--claude-md` adds a two-line, clearly marked pointer to the router in the project's `CLAUDE.md`. In our trials, Haiku never loaded an installed skill without it.
- `--agents` installs the `science-reviewer` subagent, an independent reviewer that works in a fresh context.
- `--hooks` also installs the packs' Claude Code hooks into the project's `.claude/settings.json`. The Lean pack's hooks scan every edited `.lean` file and stop the agent from claiming a proof is verified without a fresh passing audit. Your own settings and hooks are kept, and `uninstall` removes only what was added.

Running `install` again replaces the previous install. `uninstall --into ~/my-project` removes it. Both only touch skills that SciSkills installed, which are tracked in `.sciskills.json`.

Also copy [templates/research-project/AGENTS.md](templates/research-project/) into your project and fill it in. It records the facts an agent shouldn't guess: units, conventions, where raw data lives and how to run the checks.

## Working on this repo

```bash
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s examples/pin-the-environment -p 'test_*.py' -v
python3 scripts/lint_skills.py .
python3 scripts/install.py sync-router    # after editing any pack.json
```

The linter checks each skill's frontmatter and required sections and validates the paths it mentions. It also checks that every skill directory is listed in its pack's manifest and that the committed router table is up to date. CI runs all of this on Python 3.10 and 3.12. `scripts/check_repo.py <path>` is a separate helper that reports whether a project has tests, lockfiles and seed calls; it doesn't judge whether they're any good.

To add a skill, see [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).

## Benchmarks

We ran paired trials: fresh headless Claude Code sessions on identical projects, with and without SciSkills, one at a time. Every round is reported, including the null ones.

- **Lean proofs** ([results](benchmarks/results/lean-agent-trials.md)): Sonnet found the planted fakes either way. Claude Haiku 4.5 with the Lean pack caught 13 of 14 fakes and accepted the honest proof 6 of 7 times. Without it, Haiku caught 1 of 17 fakes and accepted the honest proof 1 of 8 times.
- **Real libraries** ([results](benchmarks/results/realcode-and-understanding-trials.md)): Haiku reviewed vendored copies of `astral` and `pyfaidx` with one planted bug, graded automatically against the untouched library. Round 1 showed no difference (9 of 20 either way) and exposed a routing gap. After the fix, a soft-masking bug was fixed 9 of 15 times with SciSkills and never in 20 tries without. That check was written in response to round 1, so this result is not blind.
- **Understanding** (same file): asked to check an analysis before publication, Haiku without skills mostly read the code and listed standard caveats. With them, it ran the analysis 29 of 32 times (13 without) and measured how a choice moved the result 12 times (never without). On a held-out IC50 analysis written after the last skill change, it found the flaw 4 of 8 times (2 without) and gave a corrected value 3 times (never without).

Samples are small and one model family was used. The harnesses are `benchmarks/lean_agent_trial.py`, `benchmarks/realcode/run.py` and `benchmarks/understanding_trial.py`. `benchmarks/` also has three small synthetic repair tasks with a hidden-check scorer; see [benchmarks/README.md](benchmarks/README.md).

## Status

### Done

- [x] Thirty-three skills in eleven packs (core, compute-env, lean, numerics, data-stats, testing, bio, astro, climate, chem, understanding), including the router
- [x] Understanding pack: Proof Atlas of the RH proof, decision ledger and multiverse, number tracing, teach-back, methods fact sheets
- [x] Field packs for astronomy (`astro_scan.py`), climate (`climate_scan.py`) and chemistry; profiles for biology, astronomy, earth-science, chemistry, simulation, experimental and math
- [x] `science-reviewer` subagent (`install.py --agents`) and the `CLAUDE.md` pointer (`--claude-md`)
- [x] Lean hooks: scan each edited `.lean` file; block "verified" claims without a fresh passing audit (`install.py --hooks`)
- [x] Bio pack: `genomics_check.py` for 0- vs 1-based coordinates, chr naming, hg19/hg38 build mix-ups, bad intervals and strands
- [x] Compute-env additions: `deps_check.py` (undeclared and unpinned dependencies, NumPy 2 / pandas 2 removed APIs) and `slurm_lint.py` (SLURM job scripts)
- [x] `lean_audit.py`: layered Lean proof audit with statement locking; practice project with eight planted fake proofs
- [x] Pack manifests, profiles, and an installer that generates the router per install
- [x] Skill linter, tests for the installer and benchmark harness, CI
- [x] Numerics pack: units scanner, order-of-magnitude checker, floating-point scanner, convergence study; worked exercise
- [x] Data-stats pack: statistics scanner, notebook checker, provenance recorder; worked exercise
- [x] Testing pack: property catalog and Hypothesis template, `golden.py` record/check/diff with tolerances, legacy-code workflow
- [x] `AGENTS.md` template for research projects
- [x] Synthetic benchmark tasks and scorer
- [x] Paired agent trials: Lean (5 rounds), real libraries with an oracle grader (2 rounds plus a 20-run confirmation), understanding (3 rounds plus a held-out analysis); results in `benchmarks/results/`
- [x] Showcase page (`site/showcase/`) and a 20-minute talk outline (`docs/presentation-outline.md`)

### Planned

- [ ] **lean** follow-up: run the full audit on the compact RH proof on a Linux machine with 24 GB or more, with planted variants
- [ ] Benchmark v2:
  - real bug fixes from well-tested scientific repos, graded by the maintainers' own tests
  - new bugs planted in well-tested libraries
  - Lean proofs judged by the kernel rather than by the agent's claim
  - review tasks that include clean controls
  - a same-length "be careful" placebo prompt as a control condition
  - an interference test: do extra installed packs make results worse?
  - automated headless runs, with the hypotheses committed before the runs

### Still to do for the final presentation

- [ ] Second-reader grading of the understanding trials (one person graded them)
- [ ] Optional small pilot with classmates who don't use AI tools much
- [ ] Verify any citations and statistics we reuse in the slides against their original sources
- [ ] Slides and report
- [ ] Publish the packs as Claude Code plugins (on hold until the project is ready)
