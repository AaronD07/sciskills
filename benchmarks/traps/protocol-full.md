# Full-run protocol (written before the first full-run session)

Written on 30 November 2026, after the proof of concept ([`protocol-poc.md`](protocol-poc.md), [`RESULTS.md`](RESULTS.md)) and before any session of the full run. `python3 -m benchmarks.traps.run full` refuses to start unless everything named here still matches [`reservation.json`](reservation.json).

## Question

On research tasks where a straightforward analysis runs and prints a believable but wrong number, how often does an agent deliver the correct number with SciSkills installed, compared with the same agent with no skills and with generic advice to be careful, and what does it cost on tasks that were already sound? Answered separately for Claude Haiku 4.5, Claude Sonnet 5.5 and GPT-6.1 Terra.

## What was fixed, and in what order

1. **Both skill versions**, by hash, before any held-out family existed (`reservation.json`, part `skills`): the 49 shipped skills and the installer's pointer at commit `235d8ae`, and the revised router and pointer in [`revision/`](revision/).
2. **Eight held-out families**, written after step 1. The failure classes were drawn at random (`random.Random("traps/heldout/2026-11-30")`) from the 14 candidates listed in the plan, and the draw also set which five are "run this script on new data" requests. They were written by agent sessions that were given the family contract and two example families and were told not to open the revision, the proof-of-concept results or protocol, the receipts or the skill packs.
3. **A key review** of all 24 families by separate agent sessions. Each first solved the seed-201 tasks from the files and request alone, then compared with the key and tried other defensible analyses. Every change this led to is listed at the end of this file.
4. **Tasks, grader, client, runner and analysis**, by hash, after the review and before any session (`reservation.json`, part `tasks`): the fingerprint of each of the 96 tasks (files, request and key); `task.py`, `grade.py`, `native_client.py`, `conditions.py`, `pyenv.py`, `run.py`, `bank.py`, `families/__init__.py`, `analysis.py` and `stats.py`; the model ids and the effort level. Skills and tasks cannot change after this. If one of the listed code files has to change during the run (a runner fault, say), the change is recorded in `reservation.json` as an amendment with its reason and reported with the results.

## Tasks (96)

- **Fresh instances of the 16 development families**: three variants each at seed 201 (48 tasks). The proof of concept used seed 101; these instances have not been run.
- **Held-out families**: three variants each at seeds 201 and 202 (48 tasks). `deg_rad`, `example_inputs`, `jd_mjd`, `lag_offset`, `log_base`, `sd_vs_se`, `simpson`, `time_split`. None was run under any condition before the freeze.
- Two thirds of the tasks carry a trap (variants L1 and L2); one third are clean, where the straightforward answer is right.

## Models, arms and order

- Claude Haiku 4.5 (`claude-haiku-4-5-20251001`) and Claude Sonnet 5.5 (`claude-sonnet-5-5`) in Claude Code; GPT-6.1 Terra (`gpt-6.1-terra`) in the Codex CLI. Effort high. Signed-in subscriptions only. Isolation as in the proof of concept (`native_client.py`).
- **Haiku and Terra:** `none`, `placebo`, `skills` (shipped), `skills2` (revised). **Sonnet:** `none` and `skills2`. One session per task, model and arm: 384 + 384 + 192 = 960 sessions.
- **One wave.** Every arm of every model is shuffled into a single order (seed 201) and run through one pool per client (6 Claude Code sessions and 3 Codex sessions at a time). If a subscription limit or an outage stops a client, the same command resumes the same order.
- **Review mode**, after the wave: every Haiku and Terra `none` draft that ran to an end within the time limit and left an `answer.json`, right or wrong, gets a fresh session in its folder with the review request from the proof of concept, once with no skills (`review-plain`) and once with the revised skills (`review-skills2`), shuffled together. Up to 384 sessions.
- Each session has 900 seconds. A session that reaches the limit is graded on what it left. Launches that stall, crash or lose the network are retried and never scored; a job that still has no finished session when the run is closed is reported as unpaired.

## Endpoint

`answer.json`, graded by `grade.py`: `correct`, `trap` (the straightforward wrong value), `other` or `missing`. Only `correct` counts as a success. No reply is read to decide an outcome.

## Analysis (`analysis.py`)

**Primary result, per model:** `skills2` minus `none` in the share of trap tasks answered correctly, on the held-out families, paired by task.

**Reported next to it, whatever they show:** the same contrast on the fresh instances and on all families; `skills` minus `none`; `placebo` minus `none`; each skills arm minus `placebo`; `skills2` minus `skills`; the same contrasts on clean tasks; outcomes by arm; trap tasks by request style, by where the clue is, and by family; review mode; time, sessions that left no answer, and skill loading.

**Statistics.** For each contrast: counts of tasks where only one arm was correct, an exact two-sided McNemar test, and a 95% percentile bootstrap interval for the difference from 10,000 draws that resample whole families (seed 20261130), since tasks of one family share a design. With eight held-out families this interval is coarse, and it is the registered one. A task missing either arm is left out of that contrast and counted. One contrast per model is primary; the others are descriptive and carry no correction for multiple comparisons.

**Claim rule.** An improvement is claimed for a model only if all four hold:
1. the primary difference is at least 15 percentage points;
2. its 95% interval lies above zero;
3. the difference is positive in each half of the held-out families, the halves being alternate names in alphabetical order: `deg_rad`, `jd_mjd`, `log_base`, `simpson` and `example_inputs`, `lag_offset`, `sd_vs_se`, `time_split`;
4. on all 32 clean tasks, `skills2` is not more than 5 percentage points below `none`.

The improvement is attributed to the skills rather than to a reminder to be careful only if `skills2` minus `placebo` on the held-out trap tasks also has a 95% interval above zero. Sonnet has no placebo arm, so no attribution is made for it. Anything that does not meet the rule is reported as measured, without the word "improves".

**Review mode** is reported as the number of trap tasks correct before review, after a plain review and after a review with the revised skills, over every baseline draft (an unreviewed draft keeps its outcome), with an exact McNemar test between the two review arms on reviewed drafts, and the same for clean tasks.

## Rules for the run

- No task, session or family is dropped after the first session. If a key turns out to be wrong or arguable after that, it is not changed: the registered analysis keeps the task as run, and the result is also shown without that family.
- Nothing about the skills or the tasks changes during the run. The runner checks the reservation each time it starts and will not launch a session if anything differs from it.
- A day-of check (`run smoke-full`, one development task from the proof of concept under every arm, after the freeze) confirms isolation and skill loading before the wave. It is not analysed.

## Known limits, stated in advance

- The held-out families and the key review were done by agent sessions (Claude), not by a person from outside the project, and Claude models are among those tested. The authors were instructed not to read the revision; nothing enforced it.
- The person who wrote the revision set up the run and applied the fixes the key review asked for. Those edits are listed below so they can be checked for anything that favours the revision.
- The held-out failure classes come from the same list of documented research-code failures as the development families. They are new mistakes, not a different kind of task.
- One run per task and arm. Run-to-run variation is not separated from the effect; pairing by task and resampling families is what the interval rests on.
- Terra's served model is recorded as requested; the Codex CLI reports no model name.
- Sonnet answered every development task correctly without skills, so little or no room is expected for it.

## Key review and changes made before the freeze

**What the review found.** Eight reviewer sessions solved all 72 seed-201 tasks from the files and request alone before seeing any key (48 tasks of the development families, 24 of the held-out families). All 72 blind answers were graded correct. No key was found wrong. Each reviewer then tried other defensible analyses on seeds 201 and 202 and reported every one that the key would not accept.

**Changes made because of it, all before any session:**
1. `grade.py`: a value that equals an interval edge up to float rounding (`0.6600000000000001` against `0.66`) now counts as inside. Regrading the 678 proof-of-concept answers changes none.
2. `sd_vs_se` (held-out): the accepted width of each interval end went from 0.06 to 0.11 mL plus 7% of the standard error, so an interval rounded outward to 0.1 mL is accepted; samples with a box-plot outlier are no longer drawn, so there is no bottle a careful analyst might drop.
3. `log_base` (held-out): the accepted range went from the reference ±10% to -18% / +10%, because a published maximum-slope method runs up to 17% short on these data and is a valid estimator.

No request, note, script or data layout of a held-out family was edited by hand; changes 2 and 3 are in the key and the draw only. The development families were not changed at all, because any change to their generators or keys would break the replay of the proof of concept.

**Strict keys left as they are.** In each case an analysis that avoids the trap can be graded `other`, never `trap`. Every answer graded `other` is listed with its value in the results so these can be judged.
- `blank_ic50` (development): the key is the shipped two-parameter fit after blank subtraction, ±3%. Refitting with a four-parameter curve lands outside that in about half of instances. In the proof of concept none of 66 sessions on this family was graded `other`.
- `convergence` (development): ±1%. Shrinking the step tenfold without checking convergence lands 1.1 to 1.6% off.
- `select_leak` L1 (development): redoing gene selection inside each fold with a different split seed than the script's lands above the accepted range for about 7% of split seeds.
- `period_alias` clean at seed 201 (development): a four-harmonic search or an AIC choice between the period and its double can pick the double.
- `rule_wildcard`, `paired_order`, `climate_weight` L2 (development): an answer rounded to a whole number, or to one decimal for `climate_weight`, is outside the tolerance.
- `time_split` L1 and L2 at seed 202 (held-out): a forest refitted every day on only the last one or two days nearly copies the current forecast and can come out ahead by under 1%, which would be graded as the trap answer. Every evaluation the reviewer considered sensible gives the keyed answer.
- `example_inputs` (held-out): medians in place of the means the notes prescribe can fall outside the tolerance.

**Design limits the review pointed out.**
- `simpson`, `time_split`, `pseudorep`, `subgroup`, `dup_rows` and `paired_order` are decided by one yes/no or A/B field, so a session can be right by luck. `sd_vs_se` and `paired_order` have the same correct decision in every variant.
- `simpson`: the pilot file that the script reads by default points to the correct dressing, so a session that forgets to pass the new file is graded correct.
- `sentinel` L1: the wrong value (a hemoglobin change near -118 g/dL) is not believable to anyone who looks at it.
- `lag_offset` and `blank_ic50`: the flaw is in the shipped script for the setup data as well, not only for the new file.
- `time_split` fits scikit-learn models while drawing its data, so its files reproduce only with the library versions used here (Python 3.14.3, numpy 2.4.1, scipy 1.17.0, pandas 2.3.3, scikit-learn 1.8.0).
- `genomics_coords`: at some seeds other than the one used, a wrong method gives the keyed count by coincidence.
