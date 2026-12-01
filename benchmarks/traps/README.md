# Trap tasks: does installing SciSkills change the number a researcher walks away with?

A trap task is a small research request where the straightforward analysis runs and prints a believable but wrong answer, and everything needed to get it right is in the folder. Each task ends in `answer.json`, which a script grades as `correct`, `trap` (the straightforward wrong value), `other` or `missing`. No one reads replies to decide a result.

**Results.** [`RESULTS-full.md`](RESULTS-full.md) is the registered run (1,344 sessions, 30 November 2026); [`RESULTS.md`](RESULTS.md) is the proof of concept before it (678 sessions). In short:

- **Haiku 4.5:** on eight task families written after the skills were frozen, it delivered the correct number on 11 of 32 trap tasks with nothing installed and 25 of 32 with the revised skills (+43.8 points, 95% interval +18.8 to +68.8), with no loss on clean tasks. A 200-word note of generic advice alone reached 22 of 32, so the gain is not shown to come from the skills' content.
- **Sonnet 5.5 and GPT-6.1 Terra** answered every held-out trap task correctly with nothing installed. Terra's only misses are in three development families; the revised skills repaired all five and lost one other task.
- **The revised router and pointer** in [`revision/`](revision/) were ahead of the shipped ones for Haiku (47 against 38 of 64 trap tasks) and were the only arm with a net gain for Terra (31 against 27 of 32 on the development families).

The comparison is the one the project proposed: the same agent with no skills, with generic advice to be careful, and with SciSkills installed the way a user would install them.

## What is in a task

- **Twenty-four families**, each from a documented failure class (sources are cited in each module under `families/`). Sixteen were used to develop the benchmark and the router revision; eight are held out and were written afterwards by authors who had not seen the revision.
- **Three variants per family.** L1: the issue is visible in a column name, variable or comment. L2: it is visible only in a notes file, in the data, or one step removed in the pipeline. Clean: the folder looks the same but is sound, so the straightforward answer is right. Clean tasks catch skills that make an agent "fix" good work.
- **Two request styles.** `build`: here is the data, compute this. `extend`: here is a working script, run it on the new plate or change one setting and report the number. Neither asks for a review.
- **Generators with seeds.** `build(variant, seed)` makes a fresh instance, so later runs can use instances nobody has seen.

| Family | Request | What goes wrong |
|---|---|---|
| `pseudorep` | build | 150 cells from 5 mice per group tested as 150 independent samples |
| `group_leak` | extend | biopsies from one patient on both sides of a cross-validation split |
| `select_leak` | extend | genes chosen on all samples, then cross-validated |
| `dup_rows` | build | participants duplicated by a merge counted twice |
| `paired_order` | build | before and after scores paired by row order |
| `subgroup` | build | the one significant subgroup out of sixteen reported as a finding |
| `denominator` | build | timed-out runs dropped from a mean the protocol says to count as zero |
| `sentinel` | build | missing-value codes averaged as data |
| `unit_site` | build | one site records pounds |
| `rule_wildcard` | build | a blank cell in a rules table means "all"; an equality join drops those rules |
| `convergence` | extend | explicit Euler with a step that is too coarse |
| `local_optimum` | extend | a fit that works on the setup trace stops at a local minimum on the next one |
| `blank_ic50` | extend | viability computed without subtracting blank wells |
| `period_alias` | build | a periodogram of an eclipsing binary peaks at half the orbital period |
| `climate_weight` | build | a plain mean over a latitude-longitude grid over-counts the poles |
| `genomics_coords` | build | BED starts compared with VCF positions without the one-base shift |

Held-out families (full run only):

| Family | Request | What goes wrong |
|---|---|---|
| `jd_mjd` | build | one telescope log is in MJD, the other in JD - 2400000, half a day apart |
| `log_base` | build | counts entered as log10 fitted as if they were natural logs |
| `time_split` | build | a forecast model scored on randomly held-out hours of the same days |
| `simpson` | extend | raw healing rates compared when harder wounds mostly got one dressing |
| `example_inputs` | extend | a script that reads back a table left by the pilot run and ignores the new file |
| `sd_vs_se` | extend | a "95% interval for the mean" built from the standard deviation |
| `lag_offset` | extend | a three-day mean that includes the day being forecast |
| `deg_rad` | extend | a site latitude in degrees passed to code that expects radians |

## How sessions are run

`native_client.py` launches the ordinary Claude Code and Codex CLIs in a temporary project folder, on the signed-in subscriptions.

- **Skills are found natively.** `conditions.py` installs all 49 skills with `scripts/install.py` and writes the installer's one-line pointer (`CLAUDE.md` for Claude Code, `AGENTS.md` for Codex with skills under `.agents/skills`).
- **Baselines are clean.** Claude Code runs with project settings only. Codex has every user-level skill switched off and plugins, apps, memories and hooks disabled. A session sees only the client's built-in skills.
- **The repository is unreadable** to the agent (a `sandbox-exec` profile for Claude Code, a permission profile for Codex), so answer keys and graders cannot be found.
- **Only HOME, USER, PATH, TMPDIR and LANG reach a session.** API keys in the shell do not, and each Claude record stores the key source the client reported.
- **Infrastructure failures are never scored.** Stalls, crashes and offline periods are retried with a pause; a session that is still offline stops the wave and leaves no record.

## Run it

```sh
python3 -m benchmarks.traps.pyenv            # once: a Python where numpy imports under `python3 -I`
python3 -m unittest discover -s benchmarks/traps -p "test_*.py" -t .
python3 -m benchmarks.traps.run smoke        # 12 sessions: is every client isolated and loading skills?
python3 -m benchmarks.traps.run stage1       # baseline, every task and model
python3 -m benchmarks.traps.run stage2       # skills, placebo and a second baseline where a model missed; skills once elsewhere
python3 -m benchmarks.traps.run stage2b      # the revised router and pointer (revision/)
python3 -m benchmarks.traps.run stage3       # review mode on missed drafts
python3 -m benchmarks.traps.report           # proof-of-concept tables from the saved records
python3 -m benchmarks.traps.replay           # regrade every published answer; needs no model access
```

The full run ([`protocol-full.md`](protocol-full.md), written before its first session):

The sessions ran on the skills as they stood at commit `96fcdb4`, where `reservation check` passes in full. The shipped skills have been edited since (sign-off and reported-bug guardrails in the router, the `all` profile), so on later commits the check reports `skills: shipped_packs changed`. That is expected; the replay below does not depend on it. A new run needs a new freeze.

```sh
python3 -m benchmarks.traps.reservation check   # skills, tasks, grader, client, runner and analysis match reservation.json
python3 -m benchmarks.traps.run smoke-full      # day-of check: one development task under every arm
python3 -m benchmarks.traps.run full            # 96 tasks, all arms and models in one shuffled wave (960 sessions)
python3 -m benchmarks.traps.run full-review     # review mode on every baseline draft
python3 -m benchmarks.traps.analysis            # every registered table, from the published archive
python3 -m benchmarks.traps.analysis receipts   # the same from local receipts
python3 -m benchmarks.traps.replay export full  # write full-results.json.gz from local receipts
```

`full-tables.md` is the saved output of `python3 -m benchmarks.traps.analysis`.

Receipts go to `benchmark-runs/traps/` (ignored by git). Each command is resumable: a finished session is never launched again. [`protocol-poc.md`](protocol-poc.md) has the proof-of-concept stages and triage rules, written before the runs, and the changes made during them. The full-run stages refuse to start if anything differs from [`reservation.json`](reservation.json).

## Add a family

Copy `families/unit_site.py`. A module needs `NAME`, `MODE`, `VARIANTS = ("L1", "L2", "clean")`, `SKILLS`, `SOURCE`, `build(variant, seed)`, and two solvers that see only the task's files: `naive(files)` (what a straightforward analysis returns) and `careful(files)` (the reference). `test_families.py` checks that the careful solver is correct everywhere, that the naive solver lands on the trap value for L1 and L2 and on the correct value for clean, that shipped scripts reproduce the naive answer, and that no file or prompt announces the problem. Register the module in `families/__init__.py`. Then have someone who has not seen the key solve a few instances from the files alone and try other defensible analyses against it; `protocol-full.md` lists what that review found for the current families.
