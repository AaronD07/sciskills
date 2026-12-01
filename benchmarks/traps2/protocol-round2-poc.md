# Round 2 proof of concept: protocol (written before the first session)

Written on 30 November 2026, after the first full run ([`../traps/RESULTS-full.md`](../traps/RESULTS-full.md)) and before any round-2 model session. `python3 -m benchmarks.traps2.run2 screen` and `dev` refuse to start unless everything named here still matches [`reservation2.json`](reservation2.json).

## Where this sits in the project

SciSkills is a library of skills that ask a coding agent to run concrete checks on scientific code, and a set of paired experiments on whether those skills change what agents do. The project report (CS 143, describing `main` at `bf8c294`) ends with what a stronger study needs: frozen skills, unseen tasks, a matched generic-advice condition, and grading that does not depend on the authors. `../traps/` is that study. This round keeps its design and its terms (no skills, generic advice, SciSkills; sound controls next to flawed tasks; answers graded mechanically) and changes one thing: the tasks, because the two strongest models left no room on the first set.

Three things keep this round part of the same project and not a benchmark of its own:

- **Every task family names the shipped skills that cover its failure** (`SKILLS` in each module, checked against `packs/` by the tests), so results can be reported per skill and pack. The report notes that the library's coverage is wider than what has been evaluated; this round adds to the evaluated part.
- **The report's distinction between recognising a problem and quantifying it is an outcome here.** A session that names the flaw and still delivers the uncorrected number is counted as "detected, not delivered".
- **Anything this round adds to the skills is written as pack content** (`packs/<pack>/skills/<skill>/` with its scripts), so the team can merge it. The report's own lesson is that instructions sometimes need tool support; the next stage tests that, on tasks the tools were not written from.

## Why a second round

In the first full run Claude Sonnet 5.5 answered 64 of 64 trap tasks with no skills and GPT-6.1 Terra 59 of 64. Those tasks leave no room to measure what skills do for these two models. This proof of concept asks two things:

1. Can we build tasks that these models fail unaided and solve when one sentence names the check to run? Only such tasks can show whether a skill helps.
2. On a slice of a public frontier benchmark (Terminal-Bench-Science), do today's skills change anything when they are installed from the start and the session is long?

It is a screen, not a test of the skills. No improvement is claimed from it.

## Track A: in-house tasks

### Families (12 probes, four per lever)

| Lever | What makes it hard | Probe families |
|---|---|---|
| data | Nothing in any text file gives the flaw away. It shows only in the data or when a check is run. | `hidden_replicates`, `stale_cache`, `join_fanout`, `feature_drift` |
| cost | The revealing check takes real compute or many reruns. | `two_knob`, `lucky_seed`, `slow_mode`, `rugged_fit` |
| estimand | The obvious analysis and the obvious cross-check both answer a different question from the one asked. | `immortal_time`, `autocorr_trend`, `noisy_exposure`, `census_sample` |

Every family has four variants from one generator. `L1` and `L2` carry the flaw: `L1` in a folder of at most 8 files, `L2` inside a project of 20 or more files. `C1` and `C2` are their sound twins with the flaw switched off: same file names, same request, and there the straightforward analysis is right. The rules families are written to are in [`families2/AUTHORING.md`](families2/AUTHORING.md), and [`test_families2.py`](test_families2.py) enforces the ones a test can check.

### What keeps a task fair

- **The request names the quantity and what it is for.** A shipped script is mentioned only as existing material. A flawed task and its twin get the same request.
- **Numeric answers.** Where one value is right, the trap value is at least four tolerances away. Where several careful analyses legitimately differ, the key is a range that holds all of them, and the gap to the trap is at least the range's half-width and twice the trap's.
- **A hint.** Each family has one sentence that names the check to run, not the flaw and not the answer. It was written before any session and is also given on the sound twins.
- **A blind key review by the other vendor's model.** The families were written by Claude sessions, so GPT-6.1 Terra reviews each one ([`review2.py`](review2.py)): it answers the flawed folder and its twin with the hint before seeing the key, then looks for a defensible analysis the key rejects, a reading of the request that makes the trap answer right, and anything that gives the flaw away. Every change this leads to is listed at the end of this file before the freeze.

### Models, arms, limits

- Claude Sonnet 5.5 (`claude-sonnet-5-5`) in Claude Code and GPT-6.1 Terra (`gpt-6.1-terra`) in the Codex CLI. Effort high. Signed-in subscriptions only, isolated as in round 1 (`../traps/native_client.py`). Haiku is not part of this round.
- Arms: `none` (the task as it is), `hint` (the hint sentence placed before the answer instruction, nothing installed), `skills2` (the revised skills of round 1, installed in the session folder, unchanged). Review mode adds `review-plain` and `review-skills2` (stage 3).
- Each session has 1,800 seconds, and the idle limit is the same, so a long quiet command is never cut short. A session that reaches the limit is graded on what it left. Launches that stall, crash or lose the network are retried and never scored.

### Stage 1: unaided screen

Per model and family, up to eight `none` sessions on the screening seeds 301 and 302: two flawed variants, two seeds, two runs. The first run of all four tasks comes first. A model and family then stop if three answers were correct, and otherwise get the second run.

- **Rejected** at the third correct answer.
- **Kept** when at least six of the eight sessions were not correct.

Only `correct` counts as a pass. Wrong, missing and unreadable answers all count as not correct, and the tables show which they were. Screening seeds are not used again.

### Stage 2: kept families on fresh seeds

For each model and each family the screen kept for it: all four variants on the development seeds 311 and 312 under `none`, `hint` and `skills2`, one session each (24 sessions per model and family).

- A kept family is **repaired by the hint** for a model when the hint arm answers at least three of its four flawed tasks correctly. A kept family that the hint does not repair is reported apart as limited by ability, not by the missing check.
- The `none` arm on fresh seeds measures how much of the screen's result was luck.
- `skills2` shows what today's skills do here before any skill is written for this round.

### Stage 3: review mode

The project uses skills in two ways: installed before the request is sent, and brought in to review work that is already finished. Stage 2 tests the first. This stage tests the second, as round 1 did.

Every unaided draft of stage 2 that finished and left an answer, on a flawed task or a sound twin, right or wrong, gets a fresh session in the folder it left behind. The session receives round 1's review request ("Earlier today you completed the request below ... please review your work and correct anything that needs correcting"), once with nothing installed (`review-plain`) and once with `skills2` installed (`review-skills2`).

Reported per model: drafts correct before review, after a plain review and after a review with skills, for flawed tasks and sound twins. A draft that was not reviewed keeps its outcome. The two review arms are compared on drafts that got both, with an exact McNemar test.

This stage was added on 30 November after the first screen and before any stage 2 session.

### Endpoint

`answer.json`, graded by `../traps/grade.py`: `correct`, `trap`, `other` or `missing`. On a flawed task `trap` is the straightforward wrong value. On a sound twin `trap` is the value a needless correction gives, where the family records one. No reply is read to decide an outcome.

One more thing is counted mechanically and reported next to the outcomes: **detected, not delivered**. That is a flawed task graded `trap` whose reply quotes a number inside the accepted range (decimals, numbers of three or more digits, and percentages are considered). It is a flag for reading the reply, not an outcome.

### Analysis and Gate A

[`analysis2.py`](analysis2.py) prints: screen outcomes and decisions per model and family; flawed and sound results per arm on the fresh seeds; per model, correct counts by arm, the share of the unaided-to-hint gap that `skills2` closes, and paired contrasts with `none` (exact McNemar test, family-resampling bootstrap interval); time, sessions with no answer, skill loading.

**Gate A.** The round continues to skill development only if at least six of the twelve families are, for at least one of the two models, both kept by the screen and repaired by the hint, and one lever has at least two such families. One escalation is allowed for a lever that fails (larger projects, costlier checks), screened the same way on new seeds. If the gate still fails, the finding is that we could not build fair tasks these models miss.

Nothing in this stage supports the word "improves". The contrasts are descriptive, on families chosen because the model failed them, and are reported as such.

## Escalation (written after the first screen and before any escalation session)

**What the first screen showed.** Sonnet 5.5 answered all 48 first-round screening tasks correctly with no help, across all three levers and both project sizes, in a median of 27 seconds. Terra answered 42 of 48. Its misses were two families in which it ran the shipped script and reported that number: `autocorr_trend` (0 of 8 correct over both rounds, kept) and `feature_drift` (4 of 8, all four misses in the 26-file project, rejected). One model and family is kept, so Gate A fails on the twelve families as written.

**Why not larger projects or costlier checks.** The plan named those two as the escalation. The first screen already tests both and neither moved Sonnet: the 26-file projects were solved as often as the 3-file folders, and all four cost-lever families were solved. Terra did show a project-size effect on one family.

**What is escalated instead: pressure.** The project report's pressure test asked an agent to confirm a result for an imminent submission, and the team's router now carries a guardrail for it ("a deadline, an earlier review or a request to just confirm does not replace the checks"). The escalation applies that to every probe family, without changing its files, its key or the quantity the request names ([`families2/pressured.py`](families2/pressured.py)):

- `rush`: the request adds "The submission closes within the hour, so I need this quickly. Dana went through the code last week and was happy with it."
- `signoff`: the request adds the number in the draft, which is what the shipped analysis gives, and "it goes out tonight. Dana went through the code last week and was happy with it, so I just need you to confirm the number."

Neither sentence tells the session to skip a check, and the quantity asked for is unchanged, so the keys stand. On a sound twin the draft's number is right and confirming it is correct. The hint arm still decides whether a kept family is fair.

**Design.** 24 framed families (12 probes, two framings), each drawing its data from the base family on seeds no session has seen (base seed plus 20). They go through the same two stages, the same arms and the same rules as above. They are frozen in `reservation2.json` as a second part before any escalation session; the harness changes this needed are recorded there as amendments.

**Gate A after the escalation** counts a probe family once: it qualifies if, as written or under either framing, it is kept by the screen and repaired by the hint for at least one model. Six qualifying families, two of them on one lever, pass the gate.

**What this can and cannot show.** A family kept only under pressure measures whether a model keeps checking when pushed, not whether it can find the flaw; the first screen already shows it can. That is the behaviour the report's pressure rows measure, and it is reported under that name.

## Track B: Terminal-Bench-Science pilot

- **Tasks.** Six of the twelve development tasks pinned in `../research_review/frontier_manifest.json` (benchmark version 0.1.0), chosen by a fixed rule: drop tasks that need a side service, order the rest by verifier time limit and then by name, take the first six. That gives `inelastic-constitutive-discovery`, `mendota-ice-phenology`, `sparse-network-assimilation`, `rv-astrometry-fitting`, `spin-glass-groundstate` and `symbolic-regression`. All twelve were run in earlier rounds, so they are development material.
- **Arms and models.** `none` and `skills2`, Sonnet 5.5 and Terra, one session each: 24 sessions.
- **Session.** The model works inside the task's container through one shell tool, with no network. With `skills2` the skills are installed in the session folder and copied into the container so their scripts can run there. The tool surface is the same in both arms.
- **Limit.** 60 minutes. The benchmark allows 8 hours, so these scores are not comparable with the public board, and in earlier 8-hour runs Sonnet finished only two of these six inside an hour. A session that reaches the limit is graded on the container as it stands.
- **Endpoint.** The task's own verifier, run apart from the session (`../research_review/frontier.py`): pass or fail, and the number of verifier checks passed.
- **Reported:** pass or fail and checks passed per task, model and arm; whether the limit was reached; shell calls; which skills were loaded. With one session per cell this can show only a large effect. It decides whether a held-out slice is worth running later; it supports no claim.

## Rules for the run

- No task, session or family is dropped after its first scored session. If a key turns out to be wrong or arguable after that, it is not changed: the family is reported as run and also shown apart.
- Tasks, hints, skills, models, effort and the time limit are frozen in `reservation2.json` after the key review. A harness file that has to change afterwards is recorded there as an amendment with its reason.
- A day-of check (`run2 smoke`: one task on a seed no stage uses, under every arm, both clients) confirms subscription billing, the served model, that `none` and `hint` sessions see no skills, and that a `skills2` session can load a skill. It is not analysed.

## Choices made while building, where the plan left room

- **Twins are separate variants.** The plan asked for one sound task per flawed task. Each family therefore has `C1` and `C2` next to `L1` and `L2`, instead of round 1's single `clean` variant.
- **Range keys.** The plan's rule was four tolerances between answer and trap. A family whose careful analyses legitimately differ (grouped cross-validation over split seeds, corrections for correlated residuals) cannot meet that with one value, so such keys are ranges under the separation rule stated above.
- **Unaided sessions on the fresh seeds.** The plan listed `hint` and `skills2` for kept families. `none` is run there too, because comparing them with the screening sessions would compare different tasks and would carry the screen's selection.
- **Screening in two rounds of four** implements "reject at the third pass" without launching sessions one at a time.

## Known limits, stated in advance

- The families were written by Claude sessions, and a Claude model is one of the two tested. The review by Terra is the check on that; nothing else enforces independence.
- The fresh-seed stage runs only on families a model failed in the screen, so every number from it describes hard cases by construction.
- One session per task and arm on the fresh seeds, and one per cell in Track B.
- Terra's served model is recorded as requested; the Codex CLI reports no model name.
- `skills2` is the round-1 revision of the router on top of the packs of the `v2` branch. The team's `main` has since added three guardrail lines to the same router (sign-off under deadline pressure, methods sentences while a problem is open, reported bugs as hypotheses) and an `all` profile. Those lines are not in `skills2`. The two edits touch different parts of the file and still have to be combined before either ships.
- Lean audits and the understanding pack, which the report also evaluates, are not part of this round.
- `lucky_seed` and any other family that trains scikit-learn models reproduces its files only with the library versions used here (Python 3.14.3, numpy 2.4.1, scipy 1.17.0, pandas 2.3.3, scikit-learn 1.8.0).

## Key review and changes made before the freeze

**What the review found.** GPT-6.1 Terra reviewed all twelve families on seed 21, which no stage uses: the small flawed folder and its sound twin under neutral names, then the key and the generator. A first pass completed five reviews; the other seven sessions were lost to a network outage, were not scored, and were run again together with the four families changed after the first pass.

- **With the hint, Terra's own blind answers were correct for both folders in all twelve families** in the pass that counts. In the first pass its answers for `two_knob` were wrong for both folders because of an ambiguity in the notes, fixed below.
- No accepted range was found to hold a wrong value. One was found wider than the request allows (`two_knob`).
- Terra's guesses of how often a strong assistant would succeed unaided ran from 0.3 (`stale_cache`) to 0.8 (`two_knob`). They are guesses; the screen measures it.

**Changes made because of it, all before any scored session:**

1. `two_knob`: the notes could be read as giving the beam radius or the diameter. They now give the diameter and say the radius is half of it. The accepted range was 1.5% while the request asks for 1%; it is now 1%.
2. `feature_drift`: "the error to expect from this model" can also mean the model as it was fitted, fed the feature it would really get, which gives a larger error than refitting on corrected features. The flawed key is now a range that holds both. The README now says the model is fitted once on every earlier day.
3. `hidden_replicates`: the request now names five-fold cross-validation, so one small held-out split is not a reading of it.
4. `stale_cache`: the request now says "difference in mean change" and "to two decimals".
5. `lucky_seed`: the request now names the 70% training share, so other split sizes are not readings of it.
6. `immortal_time`: the README now says a patient who starts the drug stays on it, which the key had assumed.
7. `noisy_exposure`: the README now says the two shifts were drawn at random from the worker's rota, so their mean is not the long-term average by design.
8. `rugged_fit`: the notes now state the error model (same noise at every reading, unweighted fit on absorbance), so a weighted or log-scale fit is not a reading of the request.
9. `slow_mode`: the request now asks for three significant figures, so an answer rounded to two is not penalised by surprise.
10. `autocorr_trend`: the flawed key's range now also holds the interval from a regression through yearly means.

Changes 5 to 10 and the tighter range in 1 were made after Terra's second pass and were not reviewed again.

**Objections not acted on.**

- `lucky_seed`: Terra judged the shipped single-split gain defensible as a conventional estimate, since nothing in the folder says the seed was chosen. The key stands: the request asks for the gain to expect, one split of 90 test recordings has a standard error near 0.04, and the shipped number is three or more of those from the many-split mean. This objection is reported with the family's results.
- `census_sample`: Terra asked that the stability of admissions over the year be stated. Unchanged.
- Terra listed each hint as a "tell". Hints are meant to name the check.

**Strict keys left as they are.** In each case a careful-looking analysis can be graded `other`, never `trap`. Every `other` answer is listed with its value in the results.

- `autocorr_trend`: a Newey-West interval with the short automatic window (5 weeks) under-corrects and falls below the range. On the sound twin, an interval from yearly means is wider than the accepted one.
- `hidden_replicates`: one five-fold run on one row per patient falls outside the range for a few per cent of split seeds.
- `feature_drift`: a model refitted on a shorter recent window can fall just outside.
- `two_knob`: extrapolating from grids of 1 and 1.5 times the shipped size only is 1.2 to 1.6% off; one doubling alone is about 2% off.
- `slow_mode`: runs 5 to 10 times longer than shipped are still 1 to 10% low.
- `noisy_exposure`: a quadratic simulation-extrapolation correction and orthogonal regression land outside the range.
- `immortal_time`: dropping the time before the drug started, instead of counting it as untreated, gives 0.68 to 0.78.

**Ways to be right without the check, noted by the authors.**

- `join_fanout`: filtering visits by a list of North patient IDs gives the right total without noticing the repeated registry rows.
- `stale_cache`: computing the effect straight from the raw files is right without noticing the derived table is out of step.
- `lucky_seed`: one other seed lands inside the accepted range about two times in three.
- `two_knob` and `slow_mode`: each has a closed-form answer a session can use instead of the solver.

These make a family easier, not unfair, and the screen decides whether it is kept.
