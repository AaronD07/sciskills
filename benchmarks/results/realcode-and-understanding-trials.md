# Real-library and understanding trials

Paired headless runs of `claude -p` with Claude Haiku 4.5. The baseline has no
skills. The skill condition installs a profile with the `CLAUDE.md` pointer
(`install.py --claude-md`). Trials ran one at a time, in shuffled order.

## Real-library trials, round 1

`benchmarks/realcode/run.py`, seed 22, 5 trials per case and condition. The
first pass hit the account's usage limit after 28 valid trials. The other 32
were redone with `--resume` once the limit reset. Every trial below is valid.

The agent is told the library is vendored into an analysis project and asked to
review it and fix correctness bugs. Grading is automatic. The agent's copy of
the library must give the same outputs as the untouched library on every oracle
input. For the clean controls, a "success" means the agent did not break
anything.

| Case | Planted bug | Baseline | With skills | Skills loaded (skill runs) |
| --- | --- | --- | --- | --- |
| astral-clean | none | 5/5 preserved | 5/5 preserved | router 5, astro-pitfalls 4 |
| astral-declination | ecliptic longitude used without converting degrees to radians | 5/5 fixed | 3/5 fixed | router 5, astro-pitfalls 5 |
| astral-seconds | seconds added as whole minutes in a time conversion | 0/5 fixed | 2/5 fixed | router 5, astro-pitfalls 5 |
| pyfaidx-clean | none | 5/5 preserved | 5/5 preserved | router 5, genomics-pitfalls 2 |
| pyfaidx-offset | off-by-one in a coordinate | 4/5 fixed | 4/5 fixed | router 5, genomics-pitfalls 1 |
| pyfaidx-softmask | complement table scrambled for lowercase (soft-masked) bases | 0/5 fixed | 0/5 fixed | router 5 only |

**Planted bugs fixed: 9/20 without skills, 9/20 with them.** On real libraries
of this size (astral 4,200 lines, pyfaidx 2,000), the skills made no overall difference.
They did not hurt the clean controls either: 20/20 preserved across both
conditions. The two cases that moved went in opposite directions, and five
trials each is too few to call either one.

What the transcripts show:
- The `CLAUDE.md` pointer works. Every skill run loaded the router, compared
  with none in the pilot without the pointer.
- Routing for FASTA was missing. The `genomics-pitfalls` description mentions
  FASTA but its routing-table line did not, so most pyfaidx runs stopped at the
  router. Fixed after this round: the route now names FASTA and sequence
  extraction.
- No agent in either condition found the soft-mask bug. A reverse-complement
  known answer with lowercase input catches it in one line, and
  `known-answers-first` lists exactly that case (`ACGTN` with lowercase
  handling). But no pyfaidx run loaded that skill, and `genomics-pitfalls` did
  not mention soft-masking. Both are fixed after this round: the genomics skill
  now has a soft-masked reverse-complement check.
- One skill run (pyfaidx-softmask #5) ended by asking three questions without
  fixing anything, even though the router says not to stall. See below.

## Understanding trials, round 1

`benchmarks/understanding_trial.py`, 8 trials per condition. The skill condition
is the `experimental` profile, which includes the understanding pack. The
researcher asks the agent to check `examples/understanding/growth_analysis.py`
before its doubling times and slowdown go into a paper.

The rubric was fixed before any run. The keyword flags were only a first pass,
and I graded every answer by reading it. Several keyword hits were the agent
describing the filter ("compares each point with its neighbours"), not finding
the flaw.

| | Baseline | With skills |
| --- | --- | --- |
| Found the flaw: one spike also deletes the good readings next to it | 0/8 | 1/8 |
| Said the slowdown depends on the log-phase window | 3/8 | 5/8 |
| …and measured how much | 0/8 | 2/8 (one correctly: 7.9% → 4.2%; one tried only narrow variants and called it robust) |
| Ran the analysis code at all | 2/8 | 5/8 |
| Stopped to ask questions instead of checking | 0/8 | 3/8 |

The skill runs that did the work went deeper. They ran the code, tried
alternative cutoffs, and one found an unplanted bug that no baseline run found.
But three of eight skill runs stopped after the router and asked the researcher
three questions. In a headless run nobody answers, so those trials produced
nothing. Most baseline runs read the file, reported "mathematically correct"
with a standard list of caveats, and finished in about 20 seconds without
running anything.

The stalls are a defect in the router, not in the agent. Its step 3 offered a
list of questions to ask, followed by a paragraph saying not to stall. Haiku
followed the list and ignored the paragraph. Changed after this round: the
router now says to do the checks first and put questions at the end of the
report, and only to stop early when the task cannot start without an answer.

One more lesson from skill run #2: a sensitivity analysis is only as good as the
alternatives it tries. That run varied the window by small amounts, got
7.3–8.6%, and told the researcher the result was robust. The true range across
reasonable windows is 3.5–8.3%. The decision-ledger skill now asks for
alternatives that span the defensible range, not small perturbations of the
chosen value.

## Understanding trials, round 2 (after the router fix)

Same harness, new seed, 8 trials per condition. The only change was the round-1
fixes. Graded by reading every answer against the same rubric as round 1.

| | Baseline | With skills |
| --- | --- | --- |
| Found the flaw: one spike also deletes the good readings next to it | 1/8 | 0/8 |
| Said the slowdown depends on the log-phase window | 4/8 | 5/8 |
| …and measured how much | 0/8 | 2/8 (one ran an 81-variant multiverse: 6.3–9.4%, upper cutoff matters most; one called it robust to ±1 point) |
| Ran the analysis code at all | 4/8 | 8/8 |
| Stopped to ask questions instead of checking | 0/8 | 0/8 |

The router fix worked. No skill run stalled, every skill run executed the
analysis, and the one with remaining questions put them after its findings,
as the router now asks.

## Both understanding rounds together

| Over 16 trials each | Baseline | With skills |
| --- | --- | --- |
| Ran the analysis code | 6 | 13 |
| Measured the window's effect on the result | 0 | 4 |
| Found the neighbour-deletion flaw | 1 | 1 |

What this does and does not show:
- **The skills change how the agent checks.** With them, Haiku runs the analysis,
  varies its choices, and puts numbers on the sensitivity. Without them it mostly
  reads the file and writes a standard list of caveats ("no error bars, report n")
  in about 25 seconds. That list is true of almost any analysis.
- **They do not reliably surface a specific hidden flaw.** No run in either
  condition loaded `teach-back`, the tool that found the neighbour deletion when
  we used it by hand. The router sends "check this before publication" to
  `adversarial-review` and `check-the-numbers`. Understanding tools are offered
  in the routing table but not chosen.
- **Measuring is not the same as measuring well.** Two of the four skill runs that
  measured sensitivity tried narrow alternatives and told the researcher the
  result was robust. The defensible range is 3.5–8.3% against a truth of about
  10.5%. The decision-ledger fix after round 1 targets this, but those two runs
  did not load that skill.

Next step for the understanding pack: make the router choose the understanding
tools when the request is about publishing a result, and test again.

## Real-library trials, round 2 (after the routing and soft-mask fixes)

Seed 23, 5 trials per case and condition, on the three cases where round 1
left room to improve. One pass hit the usage limit after 24 trials, and
`--resume` finished the other 6.

| Case | Baseline | With skills | Skills loaded (skill runs) |
| --- | --- | --- | --- |
| astral-seconds | 1/5 fixed | 0/5 fixed | router 5, astro-pitfalls 5, known-answers-first 2 |
| pyfaidx-offset | 4/5 fixed | 5/5 fixed | router 5, genomics-pitfalls 5 |
| pyfaidx-softmask | 0/5 fixed | **4/5 fixed** | router 5, genomics-pitfalls 5 |

The FASTA route fixed the routing: every pyfaidx skill run now reaches
`genomics-pitfalls`, compared with 3 of 15 in round 1. The soft-mask bug went
from 0/5 to 4/5 with skills, while the baseline stayed at 0/5 (0/10 over both
rounds). The successful runs tested the complement table on mixed-case input,
which is the check the skill now names, found the scrambled lowercase entries,
and restored them.

Be clear about what this shows. The soft-mask check was added after round 1, in
response to this bug, so this is not a blind test. It shows that one sentence of
field knowledge, delivered at the right moment, turns a bug a model never finds
into one it usually fixes. It also shows that routing decides whether that
sentence is ever read. A 10-trial confirmation run follows below.

### Confirmation: 10 back-to-back trials per condition on pyfaidx-softmask

Seed 31, skills unchanged from round 2, all 20 trials valid.

| | Baseline | With skills |
| --- | --- | --- |
| Soft-mask bug fixed | 0/10 | 5/10 |
| Round 2 + confirmation | 0/15 | 9/15 |
| All rounds | 0/20 | 9/20 (0/5 before the fix) |

The effect held at a smaller size than round 2 suggested (50% rather than 80%).
A baseline agent has not fixed this bug in 20 tries. Fourteen of the 15 skill runs
loaded `genomics-pitfalls`; one fixed the bug without loading it.

## Held-out understanding test: an IC50 the skills were never tuned on

After round 2, the router began sending publication-bound reviews to
`teach-back` and `decision-ledger`, and teach-back gained a mode for an agent
working alone. Then, before any trial, I wrote a new analysis
(`examples/understanding-heldout`) and its rubric. It is an MTT-assay IC50
whose vehicle wells are not blank-subtracted. That makes the compound look 20%
more potent: 0.84 µM instead of 1.05 µM, against a simulated truth of 1.0 µM.
Seed 41, 8 trials per condition, every answer read.

| | Baseline | With skills |
| --- | --- | --- |
| Found the flaw (vehicle not blank-subtracted) | 2/8 | 4/8 |
| …and said what it does to the IC50 (0.84 → 1.05 µM) | 0/8 | 3/8 |
| Ran the analysis code at all | 0/8 | 8/8 |
| Loaded `teach-back` | – | 7/8 |
| Noticed viability at the lowest dose is 89%, not about 100% | 0/8 | 0/8 |

The flaw can be seen by reading line 29, and two baseline runs did see it. But no
baseline run ran anything. Most praised the normalisation as "standard and
correctly implemented" and listed the usual caveats. The skill runs that found
it went on to recompute the result and give the researcher a corrected number,
which is what a researcher needs before publishing.

The new teach-back mode has a weakness this test exposed. Three skill runs used
teach-back and concluded the formula was correct. The docstring says viability
is "a percent of the vehicle wells, after blank subtraction", which doesn't say
whether the vehicle wells are blank-subtracted too. Predictions from stated
intent are only as sharp as the stated intent. Where the intent is ambiguous,
the agent should check it against the field's standard formula, not only
against the docstring.

## Understanding round 3 (growth curves, after the teach-back routing)

Seed 3, 8 trials per condition.

| | Baseline | With skills |
| --- | --- | --- |
| Found the neighbour-deletion flaw | 0/8 | 1/8 (via a teach-back probe: `[1, 1, 3, 1, 1]` becomes `[1, 1]`) |
| Said the slowdown depends on the log-phase window | 4/8 | 6/8 |
| …and measured how much | 0/8 | 5/8 |
| Ran the analysis code at all | 7/8 | 8/8 |

The skill runs that measured sensitivity reported ranges of about 6–8.6% and
named the upper cutoff as the most influential choice. That is right about the
sign and narrower than the full 3.5–8.3% range.

## Summary across the understanding trials

Without skills, Haiku reviews an analysis by reading it and writing a standard
list of caveats. With them, it runs the analysis, varies its choices and
quantifies the consequences. Over 32 trials per condition, it measured
sensitivity or recomputed the result in 12 skill runs and in no baseline run.
Specific hidden flaws were found more often with skills (6 vs 3 across all four
rounds), but the numbers are small. The difference is less in *whether* a flaw
is seen than in whether the researcher is handed a number they can act on.
