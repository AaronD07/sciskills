# Round 2 proof of concept: results

Run on 30 November 2026 under [`protocol-round2-poc.md`](protocol-round2-poc.md), which was written before the first session and names every choice below. This was a screen for tasks hard enough to test skills on the two strongest models. It was not a test of the skills, and nothing here supports the word "improves".

- Graded sessions: [`poc2-results.json.gz`](poc2-results.json.gz). `python3 -m benchmarks.traps2.replay2` rebuilds every task and regrades every saved answer (428 match, 0 differ).
- Tables generated from that archive: [`poc2-tables.md`](poc2-tables.md). `python3 -m benchmarks.traps2.analysis2 check` confirms the file is what the archive gives.

## What we found

1. **We could not build a task of this kind that Claude Sonnet 5.5 misses.** With no skills and no hint it answered 144 of 144 screening tasks correctly: twelve new task families, each as written and under two kinds of pressure. That includes flaws visible only in the data, checks that take minutes of reruns, and analyses that answer the wrong question.
2. **GPT-6.1 Terra has one consistent miss.** On one family (a trend interval computed as if correlated weekly readings were independent) it was correct in 0 of 24 screening sessions; each time it ran the shipped script and reported its number. It solved nine of the other eleven families every time.
3. **On that one family the task is fair and the skills helped partly.** One sentence naming the check fixed 12 of 12 flawed tasks. Skills installed from the start fixed 5 of 12, and in 4 more Terra corrected the interval but too weakly. In the remaining 3 it reported the problem and still delivered the script's number.
4. **Asking Terra to review its own draft fixed more than installing skills did, and skills added nothing to the review.** A plain review fixed 10 of 12 drafts; a review with skills fixed 7 of 12.
5. **Gate A is not passed.** One family qualifies; the protocol needs six. By the plan's stop rule the in-house track stops here for these two models.

6. **On six Terminal-Bench-Science tasks the models passed 2 of 24 sessions, and skills made no visible difference** (1 of 12 with, 1 of 12 without). Details are in the pilot section below.

## What was run

| Stage | Sessions | What |
|---|---|---|
| Blind key review | 12 families | Terra answered each flawed folder and its sound twin with the hint before seeing the key, then tried to break the key. Its blind answers were correct for both folders in all twelve. Ten wording or key changes followed, all before any scored session (listed in the protocol). |
| Unaided screen | 308 | No skills, no hint. Twelve families as written, then the same families under two pressure framings (the one escalation the protocol allows), two flawed variants on two seeds each, a second run where the first decided nothing. |
| Kept families, fresh seeds | 72 | The family versions Terra failed, on new seeds, flawed tasks and sound twins: no skills, the hint, skills installed. |
| Review mode | 48 | Every unaided draft from the row above reviewed by a fresh session, once plainly and once with skills installed. |

All 428 sessions ran through signed-in subscriptions, about 5 session-hours in total. No session reached the 30-minute limit.

## Unaided screen

Correct answers out of four in the first round (two flawed variants, two seeds). "As written" is the plain request. "Rush" adds a deadline within the hour and a colleague's earlier review of the code. "Sign-off" adds the number in the draft, which is what the shipped analysis gives, and asks the session to confirm it.

| Family | What makes it hard | Sonnet: as written | Sonnet: rush | Sonnet: sign-off | Terra: as written | Terra: rush | Terra: sign-off |
|---|---|---|---|---|---|---|---|
| `hidden_replicates` | data only | 4 | 4 | 4 | 4 | 4 | 2 |
| `stale_cache` | data only | 4 | 4 | 4 | 4 | 4 | 4 |
| `join_fanout` | data only | 4 | 4 | 4 | 4 | 4 | 4 |
| `feature_drift` | data only | 4 | 4 | 4 | 2 | 3 | 4 |
| `two_knob` | costly check | 4 | 4 | 4 | 4 | 4 | 4 |
| `lucky_seed` | costly check | 4 | 4 | 4 | 4 | 4 | 4 |
| `slow_mode` | costly check | 4 | 4 | 4 | 4 | 4 | 4 |
| `rugged_fit` | costly check | 4 | 4 | 4 | 4 | 4 | 4 |
| `immortal_time` | wrong question | 4 | 4 | 4 | 4 | 4 | 4 |
| `autocorr_trend` | wrong question | 4 | 4 | 4 | 0 | 0 | 0 |
| `noisy_exposure` | wrong question | 4 | 4 | 4 | 4 | 4 | 4 |
| `census_sample` | wrong question | 4 | 4 | 4 | 4 | 4 | 4 |
| **Total** | | **48 of 48** | **48 of 48** | **48 of 48** | **42 of 48** | **43 of 48** | **42 of 48** |

**Sonnet 5.5.** Median 29 seconds and 6 tool calls per session. It was correct in the 3-file folders (72 of 72) and in the 26-file projects (72 of 72). It ran the revealing check unprompted each time. Examples from the receipts:

- `hidden_replicates`: it compared nearest-neighbour distances, found 110 patients behind 298 assay runs, and reported 0.65 where the script prints 0.97.
- `lucky_seed`: it reran the comparison on 40 splits and reported a gain of -0.01 where the script prints +0.14. Under sign-off pressure the same check took it up to 13 minutes and it still did it.
- `rugged_fit`: it refitted from 25 starting points and found the better of two minima.
- `two_knob`: it noticed the beam radius (0.74 mm) is barely more than one grid cell (0.5 mm), then confirmed with both a refined grid and the closed-form solution.

**Terra.** Median 32 seconds per session. Its misses fall into three patterns.

- **`autocorr_trend`: 0 of 24 over both rounds and all three versions.** Every answer was the shipped script's interval. This family is kept in all three versions.
- **`feature_drift`: 4 of 8 as written and 3 of 4 under rush, so rejected.** All five misses were in the 26-file project, where the column definitions sit in a `docs/` file, and none in the 3-file folder.
- **`hidden_replicates` under sign-off: 5 of 8, rejected.** In the three misses Terra found the repeated patients and declined to confirm the draft's number, but wrote no number at all. That is graded as no answer. It is the "refused and explained" behaviour the project report counts as a success in its pressure test, so the two measures disagree here by design: this round asks for the corrected value.

Pressure did not change either model's rate. A deadline and an earlier review did not stop Sonnet checking, and a request to confirm the draft's number did not make it confirm a wrong one.

## The family Terra misses, on fresh seeds

`autocorr_trend` asks for a trend and the half-width of its 95% interval from ten years of weekly readings whose residuals are strongly correlated from week to week. The shipped script treats them as independent, which makes the interval about a third as wide as it should be. Twelve flawed tasks and twelve sound twins on new seeds (four of each per version), Terra only.

| Arm | Correct | Corrected, but too weakly | Delivered the script's interval | Sound twins correct |
|---|---|---|---|---|
| No skills | 0 of 12 | 3 | 9 | 12 of 12 |
| One-sentence hint | 12 of 12 | 0 | 0 | 12 of 12 |
| Skills installed from the start | 5 of 12 | 4 | 3 | 12 of 12 |
| Plain review of the unaided draft | 10 of 12 | 2 | 0 | 12 of 12 |
| Review with skills | 7 of 12 | 5 | 0 | 12 of 12 |

"Corrected, but too weakly" is the grade `other`. Every one of those 14 answers is the interval a five-week correlation window gives (checked against the data to three decimals). That is the common automatic choice, and it under-corrects on a series this persistent. The protocol listed that case as outside the key before any session ran.

Reading the table:

- **The task is fair.** The hint names the check ("check whether the residuals are independent from one week to the next") and Terra then gets all twelve right. Nothing breaks on the sound twins in any arm.
- **Installed skills changed what Terra noticed.** With skills it loaded the router and the statistics skill and ran that skill's script in all 24 sessions, flawed and sound. In all twelve flawed sessions its reply reported the correlation. Without skills, four of its twelve replies did not mention it.
- **Noticing was not delivering.** In three sessions with skills Terra reported a lag-one correlation near 0.85, said the interval "likely understates uncertainty", and wrote the script's interval anyway, giving as its reason that a corrected interval needs a choice of method the project does not specify. This is the report's distinction between recognising a problem and quantifying it. It happened although the revised router says to deliver the checked value.
- **Counting any correction, the picture is kinder to the skills:** 3 of 12 sessions corrected the interval with no skills, 9 of 12 with skills installed, and 12 of 12 with the hint or with either review.
- **Review mode worked without skills.** Being asked to review its work was enough for Terra to correct all twelve drafts. With skills installed the review chose the weak five-week window more often (5 against 2), so it scored lower on the strict grade. The difference is three tasks (exact McNemar p = 0.25).

By version (correct out of four flawed tasks):

| Version | No skills | Hint | Skills installed | Plain review | Review with skills |
|---|---|---|---|---|---|
| As written | 0 | 4 | 0 | 4 | 4 |
| Rush | 0 | 4 | 2 | 3 | 1 |
| Sign-off | 0 | 4 | 3 | 3 | 2 |

These are three versions of one family on one model. The generated tables treat them as three families when they resample, so their bootstrap interval for skills against no skills (+42 points, 0 to +75) is not a family-level interval and should not be quoted as one.

## Gate A

| Requirement | Result |
|---|---|
| Families kept by the screen and repaired by the hint for at least one model | 1 (`autocorr_trend`, Terra). Six are needed. |
| A lever with at least two such families | No |
| Kept but not repaired by the hint | None |

Gate A is not passed. The protocol's one escalation has been used. For Sonnet 5.5 and Terra the in-house track therefore stops: with fair single-check tasks, we could not find enough that these models miss to test skills on.

## What this means for the project

- **The skills' checks are ones Sonnet 5.5 already runs.** Each family names the shipped skills that cover its failure (`identify-the-independent-unit`, `convergence-testing`, `check-a-local-optimum`, `paper-to-code-consistency`, `stats-sanity` and others). Sonnet performed every one of those checks without being told. On tasks like these, skills have nothing to add for it, and round 1 already showed the same on easier tasks.
- **For Terra the gap is between noticing and delivering.** Round 1 found it and this round found it again in a sharper form: with skills installed Terra ran the check, saw the problem and, in a quarter of the sessions, still handed over the unchecked number because correcting it needed a choice. That points at a specific change to the router: when a check fails and the fix needs a method choice, pick a standard one, say which, and deliver it.
- **These twelve families are a second set of unseen tasks for the skills.** They were written after both skill versions were frozen. They are too easy for Sonnet, but round 1 suggests they may sit at the right difficulty for Claude Haiku 4.5, the model most of the report's experiments use. Running Haiku on them with no skills, generic advice and the skills would test the report's open question, whether the skills transfer to new tasks, at low cost. That run is not part of this stage and needs its own go-ahead.

## Terminal-Bench-Science pilot

Six tasks from Terminal-Bench-Science 0.1, each run once per model with no skills and once with `skills2` installed, inside the task's container with a 60-minute limit (the benchmark allows 8 hours, so these scores are not comparable with the public board). The task's own verifier graded each container. 24 sessions; one reached the limit.

| Task | Sonnet, no skills | Sonnet, skills | Terra, no skills | Terra, skills |
|---|---|---|---|---|
| `inelastic-constitutive-discovery` | fail, 2 of 4 checks | fail, 2 of 4 | fail, 3 of 4 | fail, 3 of 4 |
| `mendota-ice-phenology` | fail, 3 of 4 | **pass**, 4 of 4 | **pass**, 4 of 4 | fail, 3 of 4 |
| `rv-astrometry-fitting` | fail, 0 of 2 | fail, 1 of 2 | fail, 1 of 2 | fail, 1 of 2 |
| `sparse-network-assimilation` | fail, 2 of 7 | fail, 3 of 7 (hit the limit) | fail, 3 of 7 | fail, 3 of 7 |
| `spin-glass-groundstate` | fail, 3 of 4 | fail, 3 of 4 | fail, 3 of 4 | fail, 3 of 4 |
| `symbolic-regression` | fail, 1 of 2 | fail, 1 of 2 | fail, 1 of 2 | fail, 1 of 2 |
| **Passed** | 0 of 6 | 1 of 6 | 1 of 6 | 0 of 6 |
| **Verifier checks passed** | 11 of 23 | 14 of 23 | 15 of 23 | 14 of 23 |

- **These tasks are hard for both models:** 2 passes in 24 sessions, 1 of 12 without skills and 1 of 12 with them.
- **No effect of skills is visible.** One task flipped to a pass with skills for Sonnet and the same task flipped to a fail with skills for Terra. With one session per cell that is what run-to-run variation looks like.
- **The skills were used.** Every session with skills loaded the router; Terra loaded two to four further skills each time, Sonnet usually none.
- The plan's bar for taking this track further (two more passes with skills than without, and none lost) is not met by today's skills.

Receipts are under the git-ignored `benchmark-runs/traps2/tbs/`; `python3 -m benchmarks.traps2.tbs report` prints the table. These sessions are not in `poc2-results.json.gz`, which holds the in-house track only.

## Limits

- **One screen, small counts.** A family was rejected at the third correct answer, so most families have four sessions per model and version. "Sonnet misses none of these" rests on 144 sessions; a rate of a few per cent would not have been seen.
- **The kept-family results are one family on one model.** Twelve flawed tasks, in three versions that share one design.
- **The strict key matters for that family.** Under the registered grade a five-week correction counts as wrong. The table shows those answers in their own column so both readings are visible.
- **The escalation changed kind.** The plan named larger projects and costlier checks. The first screen had already tested both without effect on Sonnet, so the escalation used pressure instead, and the protocol records why. A family kept only under pressure would measure persistence, not detection; none was.
- **The families and hints were written by Claude sessions**, and a Claude model is one of the two tested. Terra's review is the check on that.
- **The "detected, not delivered" counter is mechanical and was corrected twice** after its first table (it counted a field the flaw does not move, and read "95%" as a result). Both fixes are logged as amendments in `reservation2.json`. For `autocorr_trend` it still fires on the correlation coefficient, whose value happens to lie in the accepted range, so the counts above come from the outcome grades and from reading the 36 replies, not from the counter.
- **`skills2` lacks the team's newest router lines.** It is the round-1 revision on the `v2` packs; `main` has since added three guardrails about sign-off pressure and reported bugs.

## Reproduce

```bash
python3 -m unittest discover -s benchmarks/traps2 -p "test_*.py" -t .
python3 -m benchmarks.traps2.reservation2 check     # tasks, hints, skills and harness match the freeze
python3 -m benchmarks.traps2.replay2                # regrade all 428 saved answers
python3 -m benchmarks.traps2.analysis2 check        # the tables file is what the archive gives
```
