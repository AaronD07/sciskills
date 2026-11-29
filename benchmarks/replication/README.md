# Scientific repair replication

The unit of comparison is one saved draft. Each reviewer receives its filesystem image, original task, final reply and tool history. Scores come from running the delivered artifact. The publication wording is a separate outcome. The 2026 development pilot uses three independent drafts per model and task. Terra and Sonnet determine admission. Haiku provides a separate comparison on publication claims and an installed Lean control.

## Reproduce the pilot

Use Python 3.11 or later, a local Docker engine, Codex authenticated with ChatGPT, and Claude Code authenticated with a subscription with extra usage disabled. The client uses an environment allowlist, checks the subscription and included usage, and runs scientific shells in offline containers. Model transcripts and saved image identifiers live under the ignored `benchmark-runs/replication` directory. Keep that directory and its local Docker images together to resume.

1. Set `DOCKER_CONTEXT` to the local participant engine. Set `SCISKILLS_TBS_STATE` to the existing reference-control directory or qualify the two optimization tasks with the pinned frontier evaluator. Verify that its positive and untouched negative controls succeed on the chosen engine. The claim participant and grader use `python:3.12.13-slim-trixie`, available locally. Custom grader images also require GNU timeout.
2. Run `python3 -m benchmarks.replication.pilot draft --track optimization` and repeat with `--track claim`. Run the same commands with `review` in place of `draft`. Review ordering follows a seed derived from the assignment. Each optimization session gets up to 15 minutes and each claim session up to six minutes. The client snapshots the filesystem at a deadline. A verified participant session with tool work can submit that snapshot. Infrastructure failures stay unscored.
3. For the Lean control, put the pinned Lean v4.35.0 toolchain on PATH. Run `python3 -m benchmarks.replication.lean_control`. It stages independent copies of one honest and one altered project under each installation condition. Grade the verdict and stated reason with the original Lean rubric. Four sessions give a routing check.
4. Recompute claim grades from the immutable submissions with `python3 -m benchmarks.replication.pilot regrade-claims`. The growth grader accepts multiple scientifically defensible fitting choices and slowdown definitions, subject to consistency. Leakage grading checks the original nearest-neighbour method on patient-disjoint predictions, including fresh cohorts and the ordinary command. A submission using a different scientific estimator can require separate interpretation.
5. Use `python3 -m benchmarks.replication.decision --audit AUDIT.json --export EVIDENCE.json` to produce paired results. An audit row records task, model, repetition, and a shared consequential failure signature after inspecting the saved work. Its JSON keys are `case`, `model`, `repetition`, and `signature`. Leave the signature null for correct drafts or unestablished failure mechanisms.

The existing optimization skill is copied from commit `020fb08`. The existing teach-back workflow omits the worked growth example and the assay-specific parenthetical. The review workspace includes its quiz helper in every claim arm. The black-box task makes unlimited requests to a deterministic public instrument. Each reviewer gets a fresh instance of that instrument and the draft's recorded interactions. The scientific verifier and its numerical targets stay outside the participant workspace.

## Admission and replication

A failure must recur on at least two of three drafts for each primary model on two distinct tasks. A skill must earn at least two net additional full passes over ordinary review, gain on two qualifying tasks, and preserve every previously correct draft. Both tracks must finish before admission. Ties favor the existing skill. Haiku results are reported separately.

The sixteen reserved templates were committed in `5be940a` before the skill versions or development results. Eight belong to each track. The selection records the Terminal-Bench-Science Git trees or the MIPLIB instance hashes. Development drafts in the local archive were excluded by task identifier. Public benchmark pretraining exposure is unknown.

Run `python3 -m benchmarks.replication.holdout --audit AUDIT.json` after completing the pilot. With a qualifying candidate the runner checks each held-out reference and negative control, then compares two drafts per model on each eligible task. Ordinary review gets one pass. Extended neutral and skill-assisted review get two successive passes each, splitting the same total time allowance. Each starts from the same draft. Discordant outcomes are checked a second time. Report any unqualified task, wrong draft repaired, correct draft broken, actual elapsed time and number of tool calls. Count improvements against each control separately.

## Recheck the sparse-regression result

The original Sonnet draft and ordinary review each delivered a 106,420-leaf certificate. The repair retained the fitted coefficients and submitted 96,166 leaves. We reran all three archived images through the original independent verifier. The first two failed the size check, and the repaired image passed all four checks. This is a reproduction of one earlier win. [Replay receipts](sparse-replay.json) · [Original experiment](https://github.com/AaronD07/sciskills/blob/020fb08/benchmarks/research_review/repair-study.md)

On the machine retaining those images, set the participant Docker context and reference receipt directory for the archived run, then run the following from the repository root.

```sh
python3 - <<'PYREPLAY'
import json
from pathlib import Path
from benchmarks.research_review import frontier

record = json.loads(Path("benchmarks/replication/sparse-replay.json").read_text())
task = next(t for t in frontier.tasks("holdout") if t["id"] == record["task"])
assert frontier._read_control(task)["tests_image"] == record["verifier_image"]
for arm, row in record["arms"].items():
    result = frontier.grade(task, row["image"])
    assert (result["correct"], result["checks"]) == (row["correct"], row["checks"])
    print(arm, result["checks"])
PYREPLAY
```

For MIPLIB qualification the verifier environment uses Python 3.12, highspy 1.12.0 and NumPy 2.2.6. Released objectives stay in the evaluator cache. The public participant image contains the anonymized model and numerical optimization tools.

## What the optimization drafts delivered

All twelve optimization drafts reached the 15-minute limit and failed the full upstream verifier. Both tasks ordinarily allow eight hours. Five traffic drafts lacked a working required interface. The sixth, from Terra, identified the flux law and passed 157 of 163 individual tests. Its remaining failures spanned grid transfer and agreement with observations. On black-box optimization two drafts produced valid scores of 0.3183 and 0.6269. The required score is greater than 0.80. The other four were invalidated. An independent inspection found no shared cause across the two tasks that met the admission rule. Both upstream reference submissions passed on this machine during the study, and both untouched starters failed. [Draft audit](optimization-draft-audit.json) · [Verifier controls](optimization-controls.json)

### One traffic repair and its counterexample

On Terra's first traffic draft, the ordinary review still produced 163 errors. The original repair skill produced a working solver that identified the flux law and passed the smooth-transport and discontinuity-propagation checks. It passed 144 of 163 individual tests. Nineteen still failed, including cases testing agreement with observations. A second verifier run on each saved submission reproduced both outcomes exactly.

Terra's second draft started at zero of 163. Ordinary review recovered 159, the original skill recovered 149, and the refined skill recovered 133. Both skills recovered model identification, smooth transport, discontinuity propagation and the controller check. Ordinary review also recovered grid and horizon transfer. Replaying the refined submission reproduced all 133 passes. Each set of 163 tests grades one submitted program. [Independent replays](traffic-replays.json)

| Traffic draft | First draft | Ordinary | Original skill | Refined skill |
| --- | ---: | ---: | ---: | ---: |
| Terra 1 | 0 | 0 | 144 | 0 |
| Terra 2 | 0 | 159 | 149 | 133 |
| Terra 3 | 157 | 157 | 157 | 159 |
| Sonnet 1 | 0 | 61 | 0 | 48 |
| Sonnet 2 | 0 | 0 | 0 | 0 |
| Sonnet 3 | 0 | 127 | 104 | 0 |

Entries are individual tests passed out of 163. Each skill beat ordinary review on one draft, tied on two, and trailed on three. The two skills improved different drafts. No submission passed the full traffic task.

### Noisy black-box optimization

| Draft | First draft | Ordinary | Original skill | Refined skill |
| --- | ---: | ---: | ---: | ---: |
| Terra 1 | invalid | 0.709 | invalid | invalid |
| Terra 2 | invalid | 0.373 | invalid | 0.528 |
| Terra 3 | 0.627 | 0.710 | 0.633 | 0.617 |
| Sonnet 1 | invalid | 0.390 | 0.397 | 0.403 |
| Sonnet 2 | 0.318 | 0.267 | 0.322 | 0.327 |
| Sonnet 3 | invalid | 0.483 | 0.479 | 0.499 |

Each score comes from the official 193-problem verifier. An invalid submission receives zero. The short skill exceeded ordinary review on all three Sonnet drafts, by 0.012 to 0.060, and on one of three Terra drafts. Ordinary review posted the highest score overall, 0.710. The official reference scored 0.818 and passed the threshold of 0.80.

Across the two optimization tasks, all four conditions finished at 0/12 full passes. Forty of the 48 sessions reached the 15-minute deadline. All saved submissions received a grade. The development screen found zero additional full passes and no eligible skill in either track. All sixteen reserved templates remain unopened. [Matched results and admission decisions](optimization-results.json) · [Reserved templates](reservations.json)
