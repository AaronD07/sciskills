# Harder trap tasks: is there room for skills on the strongest models?

Round 1 ([`../traps/`](../traps/)) showed that Claude Sonnet 5.5 and GPT-6.1 Terra solve its trap tasks with nothing installed, so those tasks cannot show what SciSkills does for them. This folder is the follow-up: a search for tasks these two models fail unaided but solve when one sentence names the check to run. Only tasks like that can test a skill.

It keeps round 1's design and terms: the same agent with no skills, with a hint or generic advice, and with SciSkills installed; sound controls next to flawed tasks; answers graded by a script.

**Results.** [`RESULTS-poc.md`](RESULTS-poc.md) is the proof of concept (428 sessions, 30 November 2026), run under [`protocol-round2-poc.md`](protocol-round2-poc.md). In short:

- **Sonnet 5.5** answered 144 of 144 screening tasks correctly with nothing installed, including under deadline and sign-off pressure. We could not build a fair task of this kind that it misses.
- **Terra** misses one family every time (a trend interval that ignores correlated residuals). There a one-sentence hint fixed 12 of 12 tasks, skills installed from the start fixed 5 of 12, a plain review of its own draft fixed 10 of 12, and a review with skills 7 of 12.
- **With skills installed Terra noticed the problem in every session and still delivered the unchecked number in a quarter of them.** That is the report's gap between recognising a problem and quantifying it.
- **On six Terminal-Bench-Science tasks** both models passed 1 of 12 sessions without skills and 1 of 12 with them.
- The gate for going on to skill development (six families kept and repaired by the hint) was not passed.

## What is in a task

Twelve families, four on each of three kinds of difficulty. Every family names the shipped skills that cover its failure (`SKILLS` in the module, checked against `packs/`).

| Family | Difficulty | What goes wrong |
|---|---|---|
| `hidden_replicates` | data only | the same patients assayed several times under new sample IDs, so cross-validation sees near-copies |
| `stale_cache` | data only | the analysis reads a derived table built from an earlier copy of the raw data |
| `join_fanout` | data only | a registry with repeated IDs doubles some patients' visits in a merge |
| `feature_drift` | data only | a feature column is a centred average although the data dictionary says trailing |
| `two_knob` | costly check | a simulation converged in its time step but not in its grid |
| `lucky_seed` | costly check | "B beats A" rests on the one split that favours B |
| `slow_mode` | costly check | a simulation stopped at a plateau that is not the steady state |
| `rugged_fit` | costly check | a fit that settles in the worse of two minima |
| `immortal_time` | wrong question | follow-up before the drug was started counted as treated |
| `autocorr_trend` | wrong question | a trend interval that treats correlated weekly readings as independent |
| `noisy_exposure` | wrong question | a slope on a noisy single-shift reading, not on long-term exposure |
| `census_sample` | wrong question | stays collected by a bed census, where long stays are over-represented |

- **Four variants per family.** `L1` and `L2` carry the flaw, in a folder of at most 8 files and inside a project of 20 or more. `C1` and `C2` are their sound twins: same file names, same request, straightforward analysis correct.
- **A hint per family:** one sentence that names the check, not the flaw. It shows whether a missed task is fair.
- **Two pressure framings** of every family ([`families2/pressured.py`](families2/pressured.py)): a deadline with an earlier review, and a request to confirm the draft's number. These follow the project report's pressure test.
- [`families2/AUTHORING.md`](families2/AUTHORING.md) has the rules families are written to; [`test_families2.py`](test_families2.py) enforces them.

## How a run goes

1. **Key review** ([`review2.py`](review2.py)): the other vendor's model answers each family blind with the hint, then tries to break the key.
2. **Freeze** ([`reservation2.py`](reservation2.py)): tasks, hints, skills, models and harness, before any scored session. Later harness changes are recorded as amendments with reasons.
3. **Unaided screen** ([`run2.py`](run2.py) `screen`): up to eight sessions per model and family; three correct answers reject the family, six misses keep it.
4. **Kept families on fresh seeds** (`dev`): no skills, the hint, skills installed.
5. **Review mode** (`review`): every unaided draft reviewed by a fresh session, plainly and with skills.
6. **Tables and replay** ([`analysis2.py`](analysis2.py), [`replay2.py`](replay2.py)).

[`tbs.py`](tbs.py) runs the separate pilot on Terminal-Bench-Science tasks, where the model works inside the task's container and the task's own verifier grades it.

## Commands

```bash
python3 -m unittest discover -s benchmarks/traps2 -p "test_*.py" -t .
python3 -m benchmarks.traps2.reservation2 check
python3 -m benchmarks.traps2.replay2
python3 -m benchmarks.traps2.analysis2 check
```

`reservation2 check` passes in full at commit `96fcdb4`, the skills these sessions ran on. The shipped skills were edited after that, so later commits report `skills: shipped_packs changed` and `run2` will not start a scored stage until the skills are frozen again. The replay and the tables check are unaffected.

Sessions run only through signed-in Claude Code and Codex subscriptions (`../traps/native_client.py`); receipts go to the git-ignored `benchmark-runs/traps2/`.
