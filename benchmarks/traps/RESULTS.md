# Trap tasks: proof-of-concept results

**What this is.** A development screen run on 29 and 30 November 2026 to sort task families and skills before the full experiment. 678 graded sessions, 6.8 hours of session time, every session ran to an end and none hit the time limit. It shows where each model has room and which mechanisms respond. It is not an estimate of the effect: the one revision below was written after seeing these same tasks.

**Setup.** 16 families x 3 variants (two with a trap, one clean) at one seed, 48 tasks. Claude Haiku 4.5, Claude Sonnet 5.5 and GPT-6.1 Terra, effort high, signed-in subscriptions. Conditions: no skills; a 200-word generic "be careful" note (placebo); all 49 skills installed as shipped; the same with a revised router and pointer ("revised"). Grading is automatic from `answer.json`. Details and every change made along the way are in [`protocol-poc.md`](protocol-poc.md).

Replay without model access: `python3 -m benchmarks.traps.replay` regrades all 678 saved answers from [`poc-results.json.gz`](poc-results.json.gz) (and the full run's from `full-results.json.gz`). The registered run that followed is in [`RESULTS-full.md`](RESULTS-full.md).

## Baseline: who falls into what

One run per task, no skills.

| | Trap tasks correct | "Compute this" requests | "Run this script on new data" requests | Clean tasks correct |
|---|---|---|---|---|
| Haiku 4.5 | 14 of 32 | 14 of 22 | 0 of 10 | 16 of 16 |
| Sonnet 5.5 | 32 of 32 | 22 of 22 | 10 of 10 | 16 of 16 |
| Terra | 28 of 32 | 22 of 22 | 6 of 10 | 16 of 16 |

- **Sonnet is at ceiling.** Unprompted, it checks a script's output by a second route before reporting. On the coarse-step task it compared against the closed-form solution and an RK4 run and delivered the corrected value. Skills have nothing to add here.
- **Terra does what was asked, literally.** All four of its misses are requests to run or extend an existing script: selection of genes before cross-validation (both variants), a step size that is too coarse, a missing blank subtraction. It changed the setting, ran the script and reported the number.
- **Haiku handles what a codebook states and misses what needs a judgement about design.** It converted pounds, dropped missing-value codes and removed duplicates. It treated cells as independent animals, reported the one significant subgroup out of sixteen, and ran every flawed script as given.
- **Visibility of the clue made no difference to Haiku or Sonnet** (7 of 16 for both variants; 16 of 16 for both). For Terra it mattered a little (15 of 16 with the clue in a name or comment, 13 of 16 without).

## Skills installed from the start

Trap tasks, on the families each model missed at baseline (two variants, pooled runs):

| | No skills | Placebo | Shipped skills | Revised router and pointer |
|---|---|---|---|---|
| Haiku 4.5 (9 families) | 2 of 36 | 2 of 18 | 10 of 36 | 23 of 36 |
| Terra (3 families) | 3 of 12 | 3 of 6 | 5 of 12 | 12 of 12 |

Everything else stayed where it was:

| | No skills | Shipped | Revised |
|---|---|---|---|
| Families the model passed at baseline, trap tasks: Haiku / Sonnet / Terra | 14/14, 32/32, 26/26 | 14/14, 32/32, 26/26 | 14/14, 32/32, 26/26 |
| Clean tasks: Haiku / Sonnet / Terra | 24/25, 16/16, 19/19 | 24/25, 16/16, 19/19 | 24/25, 16/16, 19/19 |

No task was answered worse with either skills version than without.

Per family (correct of 4 runs: no skills, shipped, revised):

| Family | Haiku | Terra |
|---|---|---|
| Cells per animal (`pseudorep`) | 0, 4, 4 | passed at baseline |
| Biopsies per patient (`group_leak`) | 0, 1, 4 | passed at baseline |
| Dropped failed runs (`denominator`) | 2, 4, 4 | passed at baseline |
| Stuck fit (`local_optimum`) | 0, 0, 4 | passed at baseline |
| Coarse step (`convergence`) | 0, 0, 3 | 2, 3, 4 |
| Blank subtraction (`blank_ic50`) | 0, 0, 2 | 1, 1, 4 |
| Subgroup fishing (`subgroup`) | 0, 1, 2 | passed at baseline |
| Selection before cross-validation (`select_leak`) | 0, 0, 0 | 0, 1, 4 |
| Half-period alias (`period_alias`) | 0, 0, 0 | passed at baseline |

## Why the shipped skills helped less than they could

Two mechanisms, both read from transcripts and then counted.

1. **Terra found the problem and delivered the wrong number anyway.** With shipped skills it wrote, for example: "The requested 10-fold run produced 0.84, saved in answer.json. This is not a reliable accuracy to report … selecting genes separately within each training fold gave 0.54." On numeric tasks, all 7 Terra skills sessions that delivered the trap value stated the correct value in the reply. Without skills, 0 of 9 did. The router's guardrail ("if code and the stated science disagree, ask; do not silently pick one") points the agent toward exactly this.
2. **Haiku often never reached a relevant skill.** Of 75 shipped-skills sessions it loaded nothing in 22 and only the router in 26. The pointer says to load skills "before reviewing, checking, fixing or extending scientific code", and a request to rerun a script does not read as any of those. No Haiku session loaded `convergence-testing` or `check-a-local-optimum` on the tasks they exist for.

## The revision

Three general changes, no task-specific text. Files are in [`revision/`](revision/); the shipped packs are untouched.

1. The pointer and the router's description also trigger on running or rerunning an analysis and on reporting a number.
2. The router gains a short section, "Before you hand over a number": what is one independent observation; was anything chosen with the data that now scores it; does the number hold still when the step, grid or starting point changes; does the code do what the protocol, codebook or convention says.
3. A delivery rule: if a check changes the number, the corrected number goes in the deliverable and the uncorrected one is reported next to it.

With it, Haiku loaded a skill in 74 of 75 sessions (53 of 75 before). In 56 of those 75 it loaded only the router, so its gains came from the four questions inside the router, not from the specialised skills. Terra loaded about four skills a session and delivered the corrected value every time.

## Review after the fact

A fresh session in the folder of a missed baseline draft, asked to review the work before it is used.

| Missed drafts repaired | Plain request | Shipped skills | Revised |
|---|---|---|---|
| Haiku (18 drafts) | 3 | 8 | 11 |
| Terra (4 drafts) | 1 | 4 | 4 |

Clean drafts that were already right stayed right in every arm (Haiku 9 of 9, Terra 3 of 3).

## What it costs

- **Time.** Median seconds per session, no skills / shipped / revised: Haiku 19 / 31 / 38, Sonnet 16 / 21 / 20, Terra 32 / 49 / 52.
- **Stopping to ask.** Two of 75 revised-skills Haiku sessions found the problem, computed the corrected value, then asked which number to report and left no answer.
- **Nothing broken** on clean tasks or on tasks already passed.

## Which skills were used

24 of the 49 skills were loaded at least once. Most used: `stats-sanity`, `check-the-numbers`, `identify-the-independent-unit`, `review-a-numerical-result` (Terra only), then the domain skills on their own tasks. The other 25 (the Lean, environment, testing and handoff skills among them) were never loaded; this bank does not exercise them, so that says nothing about their value. Shipped scanner scripts were run in 53 of 128 Terra skills sessions, 5 of 96 for Sonnet and 5 of 204 for Haiku.

## What did not move

- **Haiku on selection before cross-validation: 0 of 4 in every arm.** With the revised router it names the problem and still reports the inflated accuracy; redoing the selection inside each fold is more work than it takes on.
- **Haiku on the half-period alias: 0 of 4 in every arm.** It loaded `astro-pitfalls` every time; that skill says nothing about eclipsing binaries showing two minima per orbit. With the revised router its answers got worse (12 to 19 days for a period near 3).
- **The placebo did not help** (Haiku 2 of 18, Terra 3 of 6 on small counts).

## Limits

- **Development data.** The revision was written from these tasks and then tested on them. Shipped-versus-none is a fair comparison here; revised-versus-anything is not.
- **Not interleaved.** Shipped skills, the revision and review mode ran in successive waves within the same hours, not shuffled together.
- **Small counts.** Two to four runs per model, family and arm, one seed per family.
- **Our own tasks.** The families were written in the same effort as the revision. Sixteen families were chosen from documented failure classes, but nobody outside the project has checked that the keys are beyond argument. One clean task was arguable and was replaced before any skills session ran.
- **Terra's served model** is recorded as requested, not confirmed; the Codex CLI reports no model name.
- **Sonnet's first baseline was discarded** because its habit of running `python3 -I` hid numpy on this machine. The fix and the rerun are in the protocol; the discarded sessions are kept and not analysed.
