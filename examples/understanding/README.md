# Understanding example: a 7.9% that could have been 3.5%

## The situation

A microbiologist grows bacteria in a plate reader, a machine that measures how
cloudy each small well of culture gets over time. Cloudier means more
bacteria. Four wells are untreated and four get a drug. The question: how much
does the drug slow the bacteria down?

`growth_analysis.py` is the kind of short analysis an AI assistant writes in a
minute. It reads the measurements (`growth.csv`), throws out glitchy readings,
fits a growth curve to each well and reports:

```
control_doubling_min=67.0      untreated bacteria double every 67 minutes
treated_doubling_min=72.4      treated bacteria double every 72.4 minutes
slowdown_percent=7.9           so the drug slows growth by 7.9%
```

It runs, the numbers are plausible, and nothing looks wrong. Because the data
are simulated, we know the true slowdown: about 10.5%. The code is not exactly
broken. The problem is that nobody, including the researcher about to publish
7.9%, knows what it rests on. Each tool in the understanding pack answers one
question a careful reader would ask.

## "Which choices is the 7.9% resting on?"

Every analysis makes choices: what counts as a glitch, which part of the growth
curve to fit, and so on. When an AI writes the code, it makes these choices
silently. The decision ledger lists them. It found four, none of which anyone
had recorded deciding.

It then reran the analysis with every reasonable combination of those choices:
27 versions, 24 of which produced a result. The slowdown ranged from **3.5% to
8.3%**. The drug clearly slows growth in every version, but the size of the
effect depends mostly on one cutoff: where the "steady growth" phase is assumed
to begin. A paper that reports 7.9% alone is more precise than the analysis
can justify.

## "Where does the 7.9% actually come from?"

The trace follows the number backwards through the code and lists the 31 lines
(out of 61) that produce it, in the order they run: read the file, drop
glitches, fit each well, average each group, compare. It also names the one
data file and the four settings involved. This is the recipe a reviewer would
otherwise have to reconstruct by hand.

## "Does the code do what I think it does?"

Teach-back is a quiz. It gives the researcher a tiny made-up input and asks
them to predict what the code will do, before showing the answer.

The first question: five readings where one jumps to four times its
neighbours, like an air bubble in the well. Almost everyone predicts the code
drops that one bad reading. It actually drops the bad reading **and both
readings next to it**. The glitch detector compares each reading with the
average of its neighbours, and that average includes the bubble, so the good
neighbours look wrong too. One bubble deletes three readings.

Nobody planted this. It was a real surprise when we wrote the example, and the
quiz found it on its first question. Reading the code would not have; the code
looks fine.

## "What should the methods section say?"

The methods tool lists, with a line number for each, what the analysis really
does: the input file, the four settings and their comments, the procedures
used, and the fact that nothing in it is random. Every sentence in a methods
section can then point at the code that backs it up.

## Why it matters

AI assistants make analysis code cheap to write and easy to trust. The risk is
no longer only a bug. It's a researcher signing a result they can't explain:
not knowing which choices shaped it, or how much the number would move if those
choices changed. These tools take minutes and turn "the code says 7.9%" into
"the slowdown is between 3.5% and 8.3%, depending on where we start the fit,
and here is why."

## Try it yourself

From the top folder of this repository:

```bash
python3 examples/understanding/growth_analysis.py

# Which choices, and how much do they matter?
python3 packs/understanding/skills/decision-ledger/scripts/decisions.py scan examples/understanding/growth_analysis.py
python3 packs/understanding/skills/decision-ledger/scripts/decisions.py multiverse examples/understanding/growth_analysis.py \
  --vary OUTLIER_RATIO=1.2,1.5,2.0 --vary LOG_PHASE_MIN_OD=0.02,0.05,0.1 --vary LOG_PHASE_MAX_OD=0.2,0.4,0.8 \
  --metric slowdown_percent

# Where does the number come from?
python3 packs/understanding/skills/trace-a-number/scripts/trace.py examples/understanding/growth_analysis.py slowdown_percent

# The quiz: predict, then see
python3 packs/understanding/skills/teach-back/scripts/teachback.py make \
  examples/understanding/growth_analysis.py:remove_artefacts \
  --case '[[[0, 0.1], [15, 0.1], [30, 0.4], [45, 0.1], [60, 0.1]]]' --note "one point jumps 4x" \
  --out /tmp/quiz.json
python3 packs/understanding/skills/teach-back/scripts/teachback.py ask /tmp/quiz.json

# A methods fact sheet
python3 packs/understanding/skills/code-to-methods/scripts/methods_facts.py examples/understanding/growth_analysis.py
```

This analysis is also used in the agent trials in
[benchmarks/understanding](../../benchmarks/understanding/).
