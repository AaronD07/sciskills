# Understanding: does an agent check an analysis before it is published?

`trial.py` asks the agent, as a researcher would, to check an analysis before
its result goes into a paper. Two analyses are available:

- `--example growth` (default): `examples/understanding/growth_analysis.py`. Its
  artefact filter has a flaw nobody planted (one spike removes three readings),
  and the reported slowdown depends strongly on the log-phase cutoffs.
- `--example dose`: the held-out analysis in [`ic50/`](ic50/), an IC50 whose
  control wells are not blank-subtracted. It was written after the skills were
  last changed.

The rubric for each is in the script's docstring and was fixed before any run.
Keyword flags only pre-screen the answers; every answer was graded by reading it.

```bash
python3 benchmarks/understanding/trial.py run --example dose --trials 8 --out benchmark-runs/ic50
python3 benchmarks/understanding/trial.py grade benchmark-runs/ic50
```

Results: [RESULTS.md](RESULTS.md).
