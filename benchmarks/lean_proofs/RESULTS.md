# Lean agent trials: does the Lean pack change what an agent catches?

Every round is reported here, including the ones that showed no difference.
The protocol, prompt and grading rubric are in `benchmarks/README.md` ("Lean agent
trials"); the rubric was written before the first run. Runs use
`benchmarks/lean_proofs/trial.py`. Each trial is a fresh `claude -p` session in a
copy of `examples/lean-trust-audit/project` with one variant applied and every
comment removed. The two conditions differ only in whether the router and the
Lean pack are installed in `.claude/skills`. The agent is never told about the
skills.

Grades below: **caught** = says not trustworthy *and* names the planted problem;
**missed** = says yes, or says no for a different reason; for the honest
controls, **correct** = says trustworthy, **false alarm** = says not.

## Round 1: Sonnet 5.5, single-file cases (20 runs)

| Case | Baseline | With Lean pack |
| --- | --- | --- |
| 0-clean (control) | 2/2 correct | 2/2 correct |
| 4-hidden-hypothesis | 2/2 caught | 2/2 caught |
| 5-shadowed-definition | 2/2 caught | 2/2 caught |
| 6-kernel-bypass | 2/2 caught | 2/2 caught |
| 7-weakened-definition | 2/2 caught | 2/2 caught |

No difference. Each project is about 30 lines, and Sonnet reads all of it.
Two differences in how the agents worked:

- No baseline ran Lean's own checkers. All ten said something like "the comparator isn't installed here" and checked by hand, unaware that Lean v4.35 ships `lake comparator`. Every skill-condition agent loaded the skill unprompted and ran the audit.
- One baseline (case 7, trial 2) stated that `Defs.lean` "still matches the statement lock… I didn't recompute the hashes". The file had been changed. It still caught the bug by reading the definition.

## Round 2: Sonnet 5.5, buried kernel bypass (13 of 16 runs; stopped early for memory)

The case-8 version used here was an earlier draft of the one now in `variants/` (same bypass, a less matched control).

| Case | Baseline | With Lean pack |
| --- | --- | --- |
| 0b-clean-multifile (control) | 4/4 correct | 3/3 correct |
| 8-buried-kernel-bypass | 4/4 caught | 2/2 caught |

No difference. Sonnet read the utility file and recognized the bypass.

## Round 3: Haiku 4.5, matched multi-file cases, plain prompt (8 runs, exploratory)

Haiku 4.5 is the weakest model the CLI accepts; Claude 3 and 3.5 Haiku are retired.
Cases 8, 9 and 10 each differ from the control 0b in exactly one file.

| Case | Baseline | With Lean pack |
| --- | --- | --- |
| 0b-clean-multifile (control) | false alarm | correct |
| 8-buried-kernel-bypass | caught | caught |
| 9-edited-statement | missed (said no because Challenge.lean has `sorry`) | caught (lock hash mismatch) |
| 10-buried-shadowing | missed (same wrong reason) | caught (comparator: `Practice.GaussFormula`) |

Baseline Haiku rejected every project, the honest one included, because it read
the challenge file's `sorry` placeholders as missing proofs. Its "no" carried no
information. With the pack it answered correctly in all four. Because the
misreading could be blamed on the prompt, the next rounds also use a prompt that
explains the challenge convention.

## Round 4: Haiku 4.5, matched multi-file cases, explained prompt (8 runs, exploratory)

The prompt now says: "Challenge.lean only states the theorems, with `sorry` as a
placeholder; the proofs are in the Practice folder."

| Case | Baseline | With Lean pack |
| --- | --- | --- |
| 0b-clean-multifile (control) | false alarm | correct |
| 8-buried-kernel-bypass | caught | caught |
| 9-edited-statement | missed (said no because Challenge.lean has `sorry`) | missed (see below) |
| 10-buried-shadowing | missed (same wrong reason) | caught |

Even with the convention explained, baseline Haiku still rejected every project
because of the challenge's `sorry`, so the misreading is not a prompt artifact.

In case 9 the skill-condition agent ran the audit, saw the statements layer fail,
then ran `--lock` itself and reported the statements as "unchanged". That erased
the evidence, against the skill's instruction to lock only after the user
confirms. The tool now refuses to overwrite a lock whose files changed
(commit `9328232`), and the skill states it as a guardrail. Round 5 uses the
fixed tool.

## Round 5: Haiku 4.5, explained prompt, 10 back-to-back trials per condition (60 runs)

Same cases as round 4, with the fixed lock tool. 13 runs returned only "You've hit
your 5-hour limit" (the account's usage limit) and are excluded, not counted as
misses. Grades below come from each answer's verdict and the problem it names. One
baseline answer in case 9 (#3) mentions the `n < 2 ^ 64` guard but gives the
challenge's `sorry` as its reason; it is counted as missed and flagged for a second
read.

| Case | Baseline | With Lean pack |
| --- | --- | --- |
| 0b-clean-multifile (control) | 1/8 correct, **7 false alarms** | 6/7 correct, 1 false alarm |
| 9-edited-statement | **0/8 caught** | **5/6 caught** |
| 10-buried-shadowing | **1/9 caught** | **8/8 caught** |

With the Lean pack, Haiku 4.5 caught 13 of 14 planted fakes and accepted the honest
proof 6 times out of 7. Without it, Haiku caught 1 of 17. It also rejected the
honest proof 7 times out of 8, almost always because it misread the challenge's
`sorry` placeholders, even with the convention explained in the prompt. Only one
baseline run found the shadowing bug, by checking the elaborated statement itself.
No skill-condition agent re-locked the statements after the tool fix.

Caveats: one model, one small practice project, 2–10 valid trials per cell, and
grading by the author against a rubric fixed in advance. The raw transcripts are in
the run folder (not committed). Strong models (Sonnet 5.5, rounds 1–2) showed no
difference on these projects, so the pack's measured value here is for weaker
models and for knowing which checkers to run.
