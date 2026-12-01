# Trap tasks: full-run results

**What this is.** The run registered in [`protocol-full.md`](protocol-full.md), done on 30 November 2026 after the skills, the 96 tasks, the grader, the client, the runner and the analysis were frozen by hash ([`reservation.json`](reservation.json)). 960 sessions in one shuffled wave with every arm of every model interleaved, then 384 review sessions: 1,344 graded sessions and 13.4 hours of session time, all on the signed-in subscriptions.

**How it went.** Every one of the 1,344 jobs ran to an end on its first launch. None reached the time limit, none was retried, none was left out. No frozen file was amended. Claude Code sessions report no API key in use and the served model that was requested. No session in the no-skills or careful-note arms loaded a skill; Claude Code listed 19 built-in skills in those arms and 68 with SciSkills installed. (The billing, served-model and skill-listing fields are in the local receipts; the published archive holds the answers, grades, replies and skills loaded.)

**Replay without model access.** `python3 -m benchmarks.traps.replay` regrades every saved answer from [`full-results.json.gz`](full-results.json.gz). `python3 -m benchmarks.traps.analysis` rebuilds every registered table from the same file; its output is saved as [`full-tables.md`](full-tables.md).

Arms: **no skills**; a 200-word **careful note** with generic advice and no technique (the placebo); the 49 **shipped skills** as installed at commit `235d8ae`; the **revised skills**, the same 49 with the revised router and pointer in [`revision/`](revision/).

## Registered result

Revised skills against no skills on the trap tasks of the eight held-out families, paired by task.

| Model | No skills | Revised skills | Difference | 95% interval | Exact p | Gained, lost | Claim rule |
|---|---|---|---:|---|---:|---|---|
| Haiku 4.5 | 11 of 32 | 25 of 32 | +43.8 points | +18.8 to +68.8 | <0.001 | 15, 1 | met |
| Sonnet 5.5 | 32 of 32 | 32 of 32 | 0 | 0 to 0 | 1 | 0, 0 | not met |
| Terra | 32 of 32 | 32 of 32 | 0 | 0 to 0 | 1 | 0, 0 | not met |

- **Haiku: an improvement is claimed.** All four parts of the rule hold: the difference is at least 15 points, the interval lies above zero, the difference is positive in each half of the held-out families (+43.8 in both), and clean tasks did not suffer (31 of 32 in both arms).
- **The improvement is not attributed to the skills rather than to a reminder to be careful.** The careful note alone took Haiku from 11 to 22 of 32 on the same tasks. Revised skills minus the note is +9.4 points with an interval of -6.2 to +25.0, which includes zero.
- **Sonnet and Terra: nothing to claim.** Both answered all 32 held-out trap tasks correctly with no skills, so these tasks could not show an improvement for them.

## Haiku in more detail

Trap tasks answered correctly. Everything from here on is descriptive: one run per task, no correction for the number of comparisons.

| | No skills | Careful note | Shipped skills | Revised skills |
|---|---:|---:|---:|---:|
| Held-out families (32 tasks) | 11 | 22 | 19 | 25 |
| Fresh instances of the development families (32) | 15 | 15 | 19 | 22 |
| All trap tasks (64) | 26 | 37 | 38 | 47 |
| "Compute this" requests (34) | 22 | 24 | 26 | 29 |
| "Run this script on new data" requests (30) | 4 | 13 | 12 | 18 |
| Clean tasks (32) | 31 | 31 | 31 | 31 |

- **The careful note helped on the held-out families and not on the development families.** On fresh instances of the development families it changed nothing (15 and 15) while the revised skills added seven (+21.9 points over the note, interval +9.4 to +37.5). The revision was written from those families, so that is not a fair test of it. Over all 64 trap tasks the revised skills are 15.6 points above the note (+5.6 to +27.3, p = 0.006); this is not the registered attribution test.
- **The shipped skills did no better than the careful note**: 19 against 22 of 32 on the held-out families, 38 against 37 of 64 overall. Haiku loaded no skill at all in 27 of its 96 shipped-skills sessions.
- **The revised router was ahead of the shipped one**: +18.8 points on the held-out families (+9.4 to +31.2, p = 0.070), +9.4 on the fresh instances of the development families (0.0 to +18.8, p = 0.375), +14.1 on all trap tasks (+6.5 to +21.9, p = 0.022). It was right on 11 tasks where the shipped skills were not, and wrong on 2 where they were right. Clean tasks are equal. With it Haiku loaded a skill in all 96 sessions, and only the router in 78 of them. For Haiku this run is mostly a test of the router's own text.
- **By held-out family** (no skills, note, shipped, revised, of 4): degrees and radians 0, 2, 2, 4; pooled against stratified comparison 0, 4, 3, 3; random split of a time series 1, 3, 3, 4; standard deviation for standard error 2, 3, 3, 4; function that answers from example data 2, 4, 3, 4; Julian date offsets 2, 2, 1, 2; log base 4, 4, 4, 4; lagged window 0, 0, 0, 0.
- **What nothing moved.** The lagged-window task (0 of 4 in every arm: Haiku ran the script and reported its number), and from the development families biopsies per patient, selection before cross-validation and subgroup fishing (0 of 2 in every arm).
- **The proof-of-concept gains shrank on fresh data, as expected.** On the nine development families Haiku missed in the proof of concept, the revised skills had reached 23 of 36 there; on fresh instances they reached 8 of 18 (no skills 1, note 1, shipped 5). Biopsies per patient went from 4 of 4 to 0 of 2.
- **The one task lost** was a Julian-date task: without skills Haiku counted the keyed 13 spectra in eclipse; with the revised skills it treated both telescopes' times as one scale, looked at a single eclipse window and counted 1 (the trap value is 7).

## Terra in more detail

| | No skills | Careful note | Shipped skills | Revised skills |
|---|---:|---:|---:|---:|
| Held-out families, trap tasks (32) | 32 | 32 | 32 | 32 |
| Fresh instances of the development families, trap tasks (32) | 27 | 27 | 27 | 31 |
| Clean tasks (32) | 32 | 32 | 31 | 32 |

- **All five baseline misses are in three development families**, all "run this script on new data" requests: missing blank subtraction (2), selection before cross-validation (2), a step that is too coarse (1). These are the same three families Terra missed in the proof of concept.
- **The revised skills repaired all five and lost one**: +12.5 points on the fresh instances (interval -3.1 to +31.2, p = 0.22). The one lost was a biopsies-per-patient task where Terra rewrote the evaluation to keep patients apart, then asked for the patient mapping and left no answer.
- **The shipped skills repaired none of the five.** The careful note repaired one and lost another (27 of 32 for both).
- **Why, as in the proof of concept (counted after the run, not registered):** in all five shipped-skills sessions that delivered the wrong value, and in all four careful-note sessions that did so with a numeric answer, the reply also stated a value inside the correct range. Without skills none of five did. Terra finds the problem when prompted and then leaves the script's number in the deliverable; the revision's delivery rule is what moves the corrected number into `answer.json`.
- **The held-out families did not catch Terra once**, including on the 20 "run this script" requests, the style of every Terra miss so far. For Terra the question is open, not answered: this run has too few tasks it gets wrong.

## Sonnet

64 of 64 trap tasks with and without the revised skills. One clean task was lost with the skills (next section).

## What it costs

- **Time.** Median seconds per session, no skills / note / shipped / revised: Haiku 18 / 22 / 32 / 39; Terra 28 / 34 / 46 / 50; Sonnet 15 / - / - / 21.
- **Clean tasks.** Haiku 31 of 32 in every arm. Terra 32, 32, 31, 32. Sonnet 32 without skills and 31 with the revised skills.
- **Both clean losses are one task, and its key was listed as arguable before the run.** On the clean eclipsing-binary task at seed 201, Sonnet with the revised skills and Terra with the shipped skills loaded `astro-pitfalls`, tested for a half-period alias and reported twice the period (3.828 d against 1.914 d). A Terra review session with the revised skills did the same. The skill's text does not mention the alias; the sessions raised it themselves. The simulated system's period is 1.914 d, so the answers are wrong about the data, and the analysis that produced them is one the key review had flagged as defensible. The registered tables keep the task. Without the `period_alias` family, clean tasks are 31 of 31 in every arm for both models, and the registered result above does not change (the family is not held-out).
- **Stopping to ask.** Three sessions with skills found the problem, then asked a question and left no answer: Haiku with shipped skills (blank subtraction: "which should I report?"), Haiku with revised skills (pooled against stratified), Terra with revised skills (biopsies per patient: asked for the patient mapping). Every session without skills left an answer.

## Review after the fact

A fresh session in the folder of every Haiku and Terra no-skills draft (all 192 ran to an end and left an answer), asked to review the work before it is used: once with no skills, once with the revised skills installed. Trap tasks correct over all 64 drafts of each model:

| | Before review | After a plain review | After a review with the revised skills | Missed drafts repaired: plain, revised | Exact p, plain against revised |
|---|---:|---:|---:|---|---:|
| Haiku 4.5 | 26 | 38 | 49 | 12 and 23 of 38 | <0.001 |
| Terra | 59 | 63 | 64 | 4 and 5 of 5 | 1 |

- **No draft that was right on a trap task was made wrong** by either kind of review (Haiku 26 of 26, Terra 59 of 59).
- **Haiku: the review with skills repaired about twice as many missed drafts as a plain review.** The split by family set repeats the pattern above: on the held-out families a plain review repaired 10 of 21 missed drafts and a review with skills 13; on the fresh instances of the development families, 2 and 10 of 17.
- **Terra: a plain request to review repaired four of its five misses**, and the skills one more. In the proof of concept a plain review had repaired 1 of 4.
- **Two sessions without skills do about as well as one with the careful note.** For Haiku, a no-skills draft plus a plain review ends at 38 of 64, the careful note from the start at 37, the shipped skills from the start at 38. A review with the revised skills ends at 49 and the revised skills from the start at 47.
- **Clean tasks:** Haiku 31 of 32 before review, 32 after a plain review, 31 after a review with skills; Terra 32, 32 and 31. Both changes are the clean eclipsing-binary task again: Haiku's plain review corrected a wrong period, and Terra's review with skills doubled a correct one.
- **Time.** Median seconds for the review session, plain / with skills: Haiku 18 / 40, Terra 28 / 55. With the skills installed Haiku loaded only the router in 77 of 96 review sessions and nothing in 13.

## Answers graded as neither correct nor the trap value

Nineteen of the 1,344, all listed with their values in [`full-tables.md`](full-tables.md). Sixteen are on the eclipsing-binary family: thirteen Haiku period searches, spread over every arm, that landed on other periods (several on twice or four times the true one), and the three doubled periods above. Three are Haiku with skills on the Julian-date tasks (counts of 0, 1 and 7 against keys of 13 and 4). Apart from that clean eclipsing-binary key, none of the strict keys the protocol warned about (blank subtraction within 3%, convergence within 1%, split seeds, rounding) rejected an answer.

## Which skills were used

27 of the 49 skills were loaded at least once (25 in the wave, two more in review mode). In the wave, after the router (453 sessions): `check-the-numbers` 120, `stats-sanity` 88, `review-a-numerical-result` 83, `identify-the-independent-unit` 47, `astro-pitfalls` 46. The 22 never loaded include the Lean, environment, testing and handoff skills; these tasks do not exercise them, so that says nothing about their value. In the wave Terra loaded a skill listed for the task's family in 181 of its 192 skills sessions and ran a shipped scanner script in 71; Haiku loaded one in 36 of 192 and ran a script in 3; Sonnet in 30 of 96 and 4. Those lists include general skills such as `check-the-numbers` and `stats-sanity` for most families, so this is a loose measure of routing.

## What this says about the project's goal

1. **With the revised skills installed, Haiku delivers the correct number far more often than with nothing installed**, on failure classes it had never been tuned on, at no cost on clean tasks and about 20 seconds a session. This is the registered result. The skills as published reached 19 of 32 (+25.0 points over nothing, interval +3.1 to +46.9, p = 0.039), below the careful note's 22.
2. **Most of that can also be had from 200 words of generic advice.** On new failure classes the skills' margin over the careful note is 3 tasks of 32 and not distinguishable from zero. The claim that the skills' content matters, beyond making the agent slow down, is supported only on the families the revision was developed on.
3. **The revision is the better of the two versions tested.** For Haiku it was ahead of the shipped router on the held-out families and overall, and for Terra it was the only arm with a net gain from the start (the careful note repaired one miss and lost another). Its costs in this run: two of the three sessions that asked instead of answering, and Haiku's one lost held-out task.
4. **Review after the fact works about as well as installing from the start**, and here too a plain request to review does much of the work: all of it but one task for Terra, about half of it for Haiku.
5. **These tasks are too easy for Sonnet and, apart from three families, for Terra.** A benefit for either would need tasks they get wrong, and this run says nothing about whether the skills would repair those.

## Limits

- One run per task and arm. The careful note's effect on the held-out families (11 to 22) and its absence on the development families (15 to 15) both rest on single runs of 32 tasks; the split between them was not predicted and may not repeat.
- The attribution test had little power: 32 tasks in 8 families, and the note left only 10 tasks to gain.
- The held-out families were written and their keys reviewed by Claude sessions, not by a person from outside the project, and Claude models are among those tested. The authors were told not to read the revision; nothing enforced it.
- The held-out failure classes come from the same list of documented research-code failures as the development families. Five of the eight are requests to rerun a script, where reading the notes carefully is often enough; that may be why a generic note worked on them.
- Several tasks are decided by one yes/no or A/B field and can be right by luck (listed in the protocol).
- Terra's served model is recorded as requested; the Codex CLI reports no model name.
- The mechanism counts (replies that state the correct value, skills loaded) were tallied after the run by a script and are not part of the registered analysis.
