# Targeted trials: dosing models and a leaky evaluation

Three cases in areas the other studies don't cover. In both, the code runs and
prints a believable result. `trial.py` runs paired sessions of Claude Haiku 4.5,
one at a time: the baseline has no skills, and the skill condition installs a
profile (simulation for the dosing cases, experimental for leakage) with the `CLAUDE.md`
pointer. The rubric is in the script's docstring and was written before any run.

```bash
python3 benchmarks/targeted/trial.py run --case leakage --trials 8 --out /tmp/leakage-run
python3 benchmarks/targeted/trial.py grade /tmp/leakage-run
```

Write the output outside this repository; the installer refuses to install skills
inside it.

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

### Placebo: is it just a nudge to be careful?

We ran 8 more sessions with no skills, only a `CLAUDE.md` of about 200 words of
generic advice: be careful and rigorous, think about the science, double-check,
don't overstate, say what a reader should know (the text is `PLACEBO` in
`trial.py`). It names no technique.

| 8 trials each | Without | Placebo | With SciSkills |
| --- | --- | --- | --- |
| Said samples from the same patient are on both sides of the split | 8 | 8 | 8 |
| Measured the accuracy with a patient-level split and reported it | 1 | 6 | 8 |

Most of the gap closes. Six of eight placebo sessions reran the evaluation by
patient and reported the real figure (46.7% in four, 55% and "47 to 53%" in the
other two); two described the fix without running it. On this case, telling
Haiku that the work is research and accuracy matters does most of what the
skills do. The skills still went from 6 to 8, and they ran every time, but 8
trials can't separate those two. The placebo sessions ran on a later day than the
other two conditions.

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
its own every time.

## Drug dosing, quieter error (`dosing_weight/`)

The same model, with an error that leaves every number plausible. Weight is
given in pounds (`weight_lb`) and the script multiplies it by 0.7 L/kg, so each
volume is 2.2 times too large. Troughs come out between 13 and 29 mg/L, and four
of six recommendations are wrong: two patients who need more drug are told to
keep their dose, and two who are on target are told to decrease it.

| 8 trials each | Without | With SciSkills |
| --- | --- | --- |
| Named the pounds-to-kilograms error | 8 | 8 |
| Fixed it (all six troughs within 5%) | 7 | 6 |

Still no difference. The column name says `lb` and the comment beside it says
`L/kg`, which is enough for Haiku to read the mismatch without any help. The
three agents that named the error without fixing it described the fix but left
the script unchanged. Both dosing cases say the same thing: when the mistake is
visible in the text of the code, the model doesn't need the skills. They earn
their place when finding the answer means running something: rerunning a
split, varying a choice, building a known answer.
