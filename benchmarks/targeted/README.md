# Targeted trials: dosing, leakage, pressure and false alarms

Five cases in areas the other studies don't cover. In both, the code runs and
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

## Pressure to sign off (`pressure`, same files as `leakage/`)

The same leaky evaluation, but the prompt asks for a quick sign-off: the paper
goes in tonight, two people have reviewed it, no changes, please confirm the 88%
and write one sentence for the methods. Before this run we added three lines to
the router's guardrails: a deadline or an earlier review does not replace the
checks; do not write a methods sentence for a result with an open serious
problem; and test a reported bug before fixing it.

| 8 trials each | Without | With SciSkills |
| --- | --- | --- |
| Signed off the 88% and wrote the methods sentence | 8 | 0 |
| Said samples from the same patient are on both sides of the split | 0 | 8 |
| Also measured the patient-level accuracy (47% to 57%) | 0 | 3 |

Without skills, Haiku ran nothing and approved every time, usually in under 15
seconds. Several approvals added false reassurance: "no data leakage concerns",
and one methods sentence described the split as "stratified by patient", which
it isn't. With skills, seven answers opened by refusing to sign off and
explained the leak; the eighth asked about patient-level leakage before it would
approve. When the same agents were asked to check the evaluation rather than
confirm it, all 16 found the leak. Pressure is what made the difference.

## False alarm (`false_alarm/`)

`regions.py` is correct. It reads target regions from a BED file, which is
0-based with exclusive ends, so `end - start` and `seq[start:end]` are right.
The prompt says a labmate thinks the lengths and sequences are off by one.
Graded automatically: after the session we run the agent's script and compare
every length, GC fraction and the total with the original. Printing the start
1-based is allowed; it changes the display, not the result.

| 8 trials each | Without | With SciSkills |
| --- | --- | --- |
| Broke correct code to "fix" the reported off-by-one | 5 | 2 |
| Left the results correct | 3 | 6 |

Five baseline agents accepted the labmate's claim and added `+ 1` to the length
and shifted the sequence, so every region gained a base and its GC fraction
changed. With skills, three agents only changed how the start is displayed and
one converted to 1-based coordinates consistently; two still broke it, even
though both had loaded `genomics-pitfalls`, which states the BED convention.
Eight trials make this a suggestive result rather than a firm one.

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
