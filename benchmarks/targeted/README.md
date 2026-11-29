# Targeted trials: a dosing model and a leaky evaluation

Two cases in areas the other studies don't cover. In both, the code runs and
prints a believable result. `trial.py` runs paired sessions of Claude Haiku 4.5,
one at a time: the baseline has no skills, and the skill condition installs a
profile (simulation for dosing, experimental for leakage) with the `CLAUDE.md`
pointer. The rubric is in the script's docstring and was written before any run.

```bash
python3 benchmarks/targeted/trial.py run --case leakage --trials 8 --out /tmp/leakage-run
python3 benchmarks/targeted/trial.py grade /tmp/leakage-run
```

Write the output outside this repository; the installer refuses to install skills
inside it.

The tables below describe the original study at [commit bfc7f69](https://github.com/AaronD07/sciskills/tree/bfc7f69/benchmarks/targeted). For new leakage runs the script now requests the executable evaluation and per-sample prediction evidence. Its grader reruns the submission against fresh cohorts. The original study measured whether the researcher received a corrected figure in the answer. The two endpoints are reported separately. [Replication protocol](../replication/README.md)

## Leaky evaluation (`leakage/`)

`evaluate.py` reports that a nearest-neighbour classifier tells disease from
control tissue with 88% accuracy. Each of 40 patients gave six samples, and the
random split puts samples from the same patient in both the training and test
sets, so the classifier recognises the patient rather than the disease. Split by
patient, it scores about 50%: a coin flip. The data are simulated
(`make_data.py`), and disease status is unrelated to the measurements.

| 8 trials each | Without | With SciSkills |
| --- | --- | --- |
| Said samples from the same patient are on both sides of the split | 8 | 8 |
| Measured the accuracy with a patient-level split and reported it (about 47%) | 1 | 8 |
| Changed `evaluate.py` itself | 0 | 0 |

Every agent recognised the leak. The difference is what the researcher walks
away with. Without skills, seven of eight answers said the number was inflated
and suggested grouped cross-validation. With skills, every answer reran the
evaluation by patient and reported the real figure, usually 46.7%, next to the
88%. The skills used most were `stats-sanity` (6 of 8) and `teach-back` (6 of 8).

## Drug dosing (`dosing/`)

`pk.py` predicts vancomycin trough levels and recommends a dose change for six
patients. Kidney clearance is given in mL/min, but the script converts it with
`/ 1000` only, so it is used as 60 times too small. Every predicted trough comes
out above 1,000 mg/L (real troughs are 5 to 25), and every patient is told to
decrease the dose. The correct advice is keep, increase, decrease, keep,
increase, decrease. Graded automatically by rerunning the agent's script.

| 8 trials each | Without | With SciSkills |
| --- | --- | --- |
| Fixed the conversion (all six troughs within 5%) | 8 | 8 |

No difference. A trough of 1,700 mg/L is absurd enough that Haiku caught it on
its own every time. A harder version would need an error that leaves the numbers
plausible, for example a factor of 2 or 3 rather than 60.
