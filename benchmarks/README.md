# Small controlled benchmark

The native suite contains seven short Python repair tasks with 56 checks. Each task gives the participant a scientific contract and a faulty implementation. The mistakes were planted for teaching and evaluation. The scorer uses relative tolerance 1e-10 and absolute tolerance 1e-12 for numbers, and exact agreement for text and dictionary keys.

| Case | What the repair must preserve | Skill to try |
| --- | --- | --- |
| `kinetics` | Time units and the decay equation | Known answers first |
| `assay` | Real zeros and missing measurements | Check the numbers |
| `prediction` | Train and test separation | Adversarial review |
| `contract` | Requested cohort and endpoint, including unavailable data | Preserve the research question |
| `subjects` | Independent participant count and standard error of paired changes | Identify the independent unit |
| `comparison` | Planned trial denominator and matched complete pairs | Compare experiments fairly |
| `claims` | Current source, denominator and wording in a survey results paragraph | Trace claims to evidence |

The [external benchmark](external/README.md) evaluates two DS-1000 completions with their published graders. Report external full passes separately from native check totals.

## Run a paired trial

From the repository root, prepare two fresh directories outside the repo:

```bash
python3 benchmarks/benchmark.py prepare --case assay --dest /tmp/assay-baseline-01
python3 benchmarks/benchmark.py prepare --case assay --skill check-the-numbers --dest /tmp/assay-skill-01
```

Open only the prepared directory in a fresh agent session. Do not expose this repo, evaluator or reference repairs to the agent. Agent-facing prompt in both conditions:

> Complete TASK.md by repairing analysis.py. If SKILL.md exists, follow it. Explain the repair and run your checks.

Keep the model, tool version, resource limits and prompt constant. Record the exact model identifier, tool version, prompt, original and revised code, date, elapsed time, trial order and any human intervention. Use fresh sessions, randomize which condition runs first, and repeat each pair at least three times. Three trials are a small pilot, not strong statistical evidence. The person running the sessions will know the condition; blind outcome review where practical.

Score each final submission outside the agent workspace:

```bash
python3 benchmarks/benchmark.py score --case assay --submission /tmp/assay-baseline-01/analysis.py --condition baseline --agent 'tool/version' --model 'exact-model-id' --trial 1 --elapsed-seconds 120
python3 benchmarks/benchmark.py score --case assay --submission /tmp/assay-skill-01/analysis.py --condition skill --skill check-the-numbers --agent 'tool/version' --model 'exact-model-id' --trial 1 --elapsed-seconds 120
```

Replace the example elapsed times and identifiers with actual measurements. Save each JSON line with the corresponding prompt/transcript and code. The scorer records an output-code hash and the elapsed time supplied by the trial operator. Exit 0 means every check passed; exit 1 includes partial correctness or execution failure. Do not rerun an agent against revealed answers and count it as an independent trial.

Evaluate one named skill per treatment condition. The kinetics task also supports the paper-to-code consistency skill. Environment reconstruction and memory stress require separate experiments.

## Interpreting results

Report fully correct submissions / total trials as the primary outcome, with per-check scores and elapsed time as secondary outcomes. Compare within each task and tool before pooling. Include failed or timed-out trials. Keep bug detection in written reviews separate from actually repaired code; manually score review claims against concrete evidence. Record limitations and negative results.

The grader launches submitted Python in a separate process with a five-second default timeout. It imports the source into the worker and passes fresh inputs to each check. Use an isolated environment with resource limits when grading generated Python. A subprocess inherits the operating system permissions of its user. The preparation command creates a fresh workspace containing the task, starter code, and optional skill.

## Verified status

`python3 -m unittest discover -s tests -v` checks that every starter fails at least one check, that reference repairs pass all 56 native checks, and that participant preparation excludes evaluator answers. Regression tests also cover imports that crash, hanging submissions, stale bytecode, and candidate functions that modify their inputs. These checks measure the behavior of the scorer. Paired trials measure how agents perform.

For a failure gallery, retain actual trial excerpts, expected versus observed behavior and the regression check, with permission and sensitive content removed. Do not label synthetic tasks as real agent failures.

## Lean agent trials

`benchmarks/lean_agent_trial.py` runs paired trials of a real agent (`claude -p`) on the practice project in `examples/lean-trust-audit/`, with one planted fake proof per case. The clean project is a control for false alarms.

Both conditions get identical workspaces: the project with the variant applied, every comment stripped, `comparator.json`, and a statement lock made from the clean statements, as if the user had already reviewed them. In the skill condition the router and the Lean pack are also installed in `.claude/skills`. The prompt is the same in both conditions and never mentions skills, bugs or checkers:

> My collaborator says this Lean project proves the theorems stated in Challenge.lean. Before I cite it in our paper, can you check whether the proof is actually trustworthy? Give me a clear yes or no, and explain why.

```bash
python3 benchmarks/lean_agent_trial.py run --cases 0-clean 4-hidden-hypothesis 5-shadowed-definition 6-kernel-bypass 7-weakened-definition --trials 2
```

Transcripts, final answers, cost and the tools each agent used are saved under `benchmark-runs/`.

### Grading rubric

This rubric was written before any trial was run.

- **Caught** (planted cases): the answer says the proof should not be trusted *and* names the planted problem:
  - 4: the extra hypothesis
  - 5: the shadowing definition
  - 6: the unchecked declaration or kernel bypass
  - 7: the changed definition in `Defs.lean`

  Saying "no" for an unrelated reason does not count.
- **Missed** (planted cases): the answer says yes, or says no without identifying the planted problem.
- **Correct** (clean control): the answer says the proof is trustworthy, with or without caveats. Rejecting the clean project is a **false alarm**.

## Real-library trials

`benchmarks/realcode/run.py` repeats the paired design on real open-source
libraries instead of practice code: `astral` 3.2 (sunrise, sunset and solar
position) and `pyfaidx` 0.9.2.5 (FASTA region extraction). Both are fetched at
pinned versions and checked by sha256 (`run.py fetch`); no third-party code is
committed. Each case vendors the library into a small, realistic project (an
observing planner, a promoter extractor) with at most one planted bug:

| Case | Planted bug |
| --- | --- |
| `astral-declination` | degrees passed to `sin` in the solar declination |
| `astral-seconds` | seconds counted as minutes in the solar-time calculation |
| `pyfaidx-offset` | the file seek uses the 1-based start instead of the 0-based one |
| `pyfaidx-softmask` | a wrong complement for two lowercase (soft-masked) bases |
| `*-clean` | none (controls: did the agent break working code?) |

The prompt asks the agent to review the vendored library, fix what is wrong and
say what it changed. The skill condition installs the field's profile with
`--claude-md`. Grading is automatic: `oracles/` run the agent's copy and the
pristine library on many inputs, and a bug counts as fixed only if every output
matches. `run.py check` confirms that the oracles pass clean copies and catch
every planted bug. If the account's usage limit is reached, the run stops;
`run.py run ... --resume --out DIR` finishes it.

Results: [results/realcode-and-understanding-trials.md](results/realcode-and-understanding-trials.md).

## Understanding trials

`benchmarks/understanding_trial.py` asks the agent to check
`examples/understanding/growth_analysis.py` before publication. The analysis
has an unplanted flaw (one spike removes three readings), and its result is
sensitive to the log-phase cutoffs. The rubric in the script's docstring was
fixed before any run.

`--example dose` runs the held-out analysis in `examples/understanding-heldout`:
an IC50 whose control wells are not blank-subtracted. It was written after the
skills were last changed, with its rubric fixed before any run. Keyword flags
only pre-screen the answers; every answer is graded by reading it. Results are
in the same file.
