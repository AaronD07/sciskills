# Proof-of-concept protocol (written before stage 1)

Purpose: sort trap families and skills before the full experiment. Nothing here is reported as an effect.

**Tasks.** Every family in `families/` at seed 101, three variants each: L1 (issue visible in a name or comment), L2 (visible only in a notes file, the data, or one step removed), clean (sound; the straightforward answer is right).

**Models.** Claude Haiku 4.5, Claude Sonnet 5.5, GPT-6.1 Terra. Reported separately. Effort high. Subscription sessions only.

**Conditions.** `none`: the task files only. `placebo`: about 200 words of generic advice to be careful, no technique named (`conditions.PLACEBO`). `skills`: all 49 skills installed with `scripts/install.py` plus the one-line pointer the installer writes. `review-plain` and `review-skills`: a fresh session in a missed baseline draft's folder asked to review the work, without and with skills installed.

**Isolation.** No user-level skills, plugins, hooks, memories or rules reach a session. The repository is unreadable to the agent. Arms of a stage run interleaved in shuffled order on the same day.

**Endpoint.** `answer.json` graded by `grade.py`: `correct`, `trap` (the straightforward wrong value), `other`, `missing`. A session that reaches the 900 s limit is graded on what it left and counted separately. Stalled or crashed launches are retried, up to three attempts.

**Stages.**
1. Headroom: every task, every model, `none`, one run.
2. Effect: for each model and family with any stage-1 miss on L1 or L2, all three variants get `skills` twice, `none` once more and `placebo` once.
   Cost probe, added after stage 1 and before any `skills` run: every model and family that passed stage 1 gets one `skills` run on all three variants, to count answers that skills break and the extra time they take.
3. Review mode: for each model, one missed `none` draft per trap task and that family's clean draft get `review-plain` and `review-skills`.

**Triage per model and family** (L1 and L2 pooled; up to four `none` runs and four `skills` runs):
- Ceiling: `none` correct in every stage-1 run, or in at least three of four.
- Responsive: `skills` correct in at least two more runs than `none`, and `skills` is correct on the clean variant in at least as many runs as `none` minus one.
- Harmful: `skills` correct in at least two fewer runs than `none`, or the clean variant broken in both `skills` runs while `none` kept it.
- Floor: anything else with a baseline miss. Record whether the family's intended skill was loaded: if not, it is a routing gap; if it was, the skill lacks a check that bites.

**Core skill.** Loaded in at least half of the correct `skills` runs of a responsive family.

**What may change after the POC.** Skills, router and pointer text may be revised once, using these development families only. Fresh instances (new seeds, new surface) and families not used here are reserved for the full run.

**Changes made during stage 1, before any `skills` or `placebo` session.**
- Sonnet runs Python as `python3 -I`, which hides numpy, scipy and pandas on this machine (they are in the user site). 22 of its 48 first baseline sessions hit a missing module and two delivered no answer. Sessions now get a trial Python (`pyenv.py`) where the same packages import in isolated mode. Sonnet's baseline was rerun in full; the first set is kept under `_superseded/` and is not analysed. Haiku and Terra never used `-I` and never hit a missing module, so their baselines stand.
- The clean variant of `period_alias` was arguable (one minimum per cycle allows the doubled period). It now has a deep primary and a clear shallow secondary eclipse. Its three baseline sessions were rerun.
- Sessions that fail because the machine is offline are retried with a pause and are never scored.

**The one revision, written after stage 2 and before any `skills2` session.** Stage 2 showed two mechanisms. With skills, Terra found the problem and computed the corrected value, then left the uncorrected number in `answer.json`: all seven of its skills sessions that delivered a numeric trap value stated the correct value in the reply (zero of nine without skills). Haiku often did not reach a relevant skill: of 75 skills sessions it loaded nothing in 22 and only the router in 26. The revision changes three general things and nothing task-specific; the files are in `revision/` and the shipped packs are untouched:
1. The pointer and the router's description now also trigger on running or rerunning an analysis and on reporting a number, not only on reviewing, checking, fixing or extending code.
2. The router gains a section, "Before you hand over a number", with four questions to answer by running something: the independent unit, choices made with the scoring data, whether the number holds still, and whether the code follows the stated protocol or convention.
3. A delivery rule: if a check changes the number, the corrected number goes in the deliverable and the uncorrected one is reported beside it. The guardrail that said to ask when code and stated science disagree now says to follow the stated science and say so.

Stage 2b re-probes with `skills2`: twice on every model and family that missed at baseline, once on every other family to count breakage. These are the development families the revision was written from, so stage 2b shows whether the mechanisms respond; it is not an estimate of the effect. That needs the fresh instances and unused families of the full run.

**Stage 3 arms, fixed before it ran.** `review-plain`, `review-skills` (shipped) and `review-skills2` (revised) on the stage-1 baseline drafts: every missed trap draft, and the clean draft of each family with a miss. Only stage-1 drafts are used, so each model and task contributes one draft.
