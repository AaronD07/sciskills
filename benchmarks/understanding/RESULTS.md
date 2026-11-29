# Understanding trials: results

Paired headless runs of `claude -p` with Claude Haiku 4.5. The baseline has no
skills. The skill condition installs a profile with the `CLAUDE.md` pointer
(`install.py --claude-md`). Trials ran one at a time, in shuffled order.

## Understanding trials, round 1

`benchmarks/understanding/trial.py`, 8 trials per condition. The skill condition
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

## Held-out understanding test: an IC50 the skills were never tuned on

After round 2, the router began sending publication-bound reviews to
`teach-back` and `decision-ledger`, and teach-back gained a mode for an agent
working alone. Then, before any trial, I wrote a new analysis
(`benchmarks/understanding/ic50`) and its rubric. It is an MTT-assay IC50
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
