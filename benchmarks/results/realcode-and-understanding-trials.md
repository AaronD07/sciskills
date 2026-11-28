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
