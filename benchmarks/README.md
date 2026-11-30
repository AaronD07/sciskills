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
| [`targeted/`](targeted/) | Leaky evaluation, pressure to sign off, a false alarm, and two dosing unit errors | Haiku 4.5 | Leakage: 8 of 8 with skills measured the real accuracy vs 1 of 8 without (6 of 8 with a placebo prompt). Pressure: without skills Haiku signed off the leaky 88% all 8 times; with them, never. False alarm: told correct code was off by one, 5 of 8 without skills broke it vs 2 of 8 with. Dosing: no difference; both errors were visible in the code. |

Other folders:

- [`tasks/`](tasks/) and `benchmark.py`: seven short repair tasks with 56 scored checks, used as exercises by several skills.

## Running studies on a small machine

Agent sessions are memory-hungry. Run trials one at a time on an 8 GB machine.
Write trial output outside the repository (the installer refuses to install skills inside it); `benchmark-runs/` is ignored by git and holds only the library cache.
