# Benchmarks

Everything we used to test whether the skills help lives here, one folder per
study. Each folder has a README with the design and a way to rerun it, and the
results next to it. Every study is reported, including the ones where the
skills made no difference.

## The studies

| Folder | Question | Models | What we found |
| --- | --- | --- | --- |
| [`lean_proofs/`](lean_proofs/) | Does an agent with the Lean pack catch fake proofs? | Sonnet 5.5, Haiku 4.5 | Sonnet caught them either way. Haiku caught 13 of 14 with the pack, 1 of 17 without. |
| [`real_libraries/`](real_libraries/) | Do the skills help fix planted bugs in real libraries (astral, pyfaidx)? | Haiku 4.5 | No difference at first. After a routing fix, a soft-masking bug was fixed 9 of 15 times with skills and 0 of 20 without. Not blind: that check was added after round 1. |
| [`understanding/`](understanding/) | Does an agent actually check an analysis before publication? | Haiku 4.5 | With skills it ran the analysis 29 of 32 times (13 without) and measured how much a choice moved the result 12 times (never without). Held-out IC50: corrected value given 3 of 8 times vs 0. |
| [`study/`](study/) | Pilot: does adding a skill to the prompt improve one-shot repairs? | Sonnet 5.5, GPT-6.2 (Codex) | 30 of 36 full passes either way. The native tasks were already solved at baseline. Rerun with Haiku 4.5 ([HAIKU_RERUN.md](study/HAIKU_RERUN.md)): 19 of 20 either way, so the tasks are too easy even for a weaker model. |
| [`fieldstudy/`](fieldstudy/) | Does a worksheet improve an audit of scientific records? | GPT-6 Luna, GPT-6.1 Terra, Sonnet 5.5 | Terra and Sonnet were perfect either way. Luna got worse with the worksheet (13.4% to 10.0% field accuracy). |
| [`input-transfer/`](input-transfer/) | Do agents use the caller's data or copy the example? | Sonnet 5.5, Codex | No net change from the fresh-input skill. A static check flagged all 9 known cases of copied inputs. |
| [`ledger-replay/`](ledger-replay/) | Can agents rebuild a dataset as of a cutoff date? | Luna, Sonnet 5.5 | All 11 fields correct in every run, with and without the skill. |
| [`paired_review/`](paired_review/) | Does a skill improve a second review of a first draft? | Luna, Terra, Sonnet 5.5 | 69 of 71 science pairs passed either way. The skill repaired one draft that ordinary review missed; each kind of review broke one correct draft. |
| [`external_review/`](external_review/) | Do skills help review drafts on hard public benchmarks (P-Bench, LiveCodeBench, DABstep, FrontierScience)? | Luna, Terra, Sonnet 5.5 | Ordinary, general and specialist review repaired 3, 2 and 3 of 6 wrong drafts; 1, 3 and 1 on a repeat. |
| [`integrity_review/`](integrity_review/) | Can a review skill prevent a false scientific sign-off? | Luna, Terra, Sonnet 5.5 | Both specialist and ordinary review reached 16 of 18; general review 15. |
| [`research_review/`](research_review/) | Does a repair skill improve frontier science tasks (Terminal-Bench-Science) and everyday handoffs? | Terra, Sonnet 5.5 (high effort); Luna, Opus 5.5 on transfer | Everyday: 39 of 40 in every arm. Frontier holdout: one extra full pass out of 20 (4 to 5). |

Other folders:

- [`tasks/`](tasks/) and `benchmark.py`: seven short repair tasks with 56 scored checks, used by the pilot and as skill exercises.
- [`external/`](external/): the DS-1000 adapter used by the pilot.
- [`original-skills/`](original-skills/): skill texts as they were studied, for skills that have since changed.
- `skill_files.py`: finds a skill's files by name, for the study harnesses.

## Reading the results together

The two halves of this folder point the same way. Strong models on general
tasks, where the first draft was usually right already, gained little from a
skill: most of the studies from `study/` down. The skills made a difference
when the model was weaker, the code was larger, or the task needed knowledge the
model did not bring with it: which Lean checkers exist, what soft-masking is,
that an analysis should be run before it is signed off.

## Running studies on a small machine

Agent sessions are memory-hungry. Run trials one at a time on an 8 GB machine.
Outputs go to `benchmark-runs/`, which git ignores.
