# Real-library trials: results

Paired headless runs of `claude -p` with Claude Haiku 4.5. The baseline has no
skills. The skill condition installs a profile with the `CLAUDE.md` pointer
(`install.py --claude-md`). Trials ran one at a time, in shuffled order.

## Real-library trials, round 1

`benchmarks/real_libraries/run.py`, seed 22, 5 trials per case and condition. The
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

### Placebo: generic advice to be careful, no skills

Seed 41, 10 trials, run later on the same skills. The project's `CLAUDE.md` holds
about 200 words of generic advice (`benchmarks/placebo.md`): be careful and
rigorous, double-check, don't overstate. It says nothing about genomics.

| | Baseline | Placebo | With skills |
| --- | --- | --- | --- |
| Soft-mask bug fixed | 0/20 | 3/10 | 9/20 |

The nudge alone found the bug sometimes, where the bare model never had, but the
skills, which name the soft-masked reverse-complement check, did better. This is
the opposite of the leaky-evaluation placebo, where generic advice did most of
what the skills did: there the job was effort, here it needs knowledge the
model doesn't bring.
