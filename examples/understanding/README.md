# Understanding exercise: a growth-curve analysis

`growth_analysis.py` is a short, realistic analysis of the kind an AI assistant
writes in a minute. It reads plate-reader OD600 curves (`growth.csv`, simulated:
4 control and 4 treated wells), removes artefacts, fits exponential growth in the
log phase, and reports the doubling time of each condition and the treatment's
slowdown. It runs and prints a plausible answer:

```
control_doubling_min=67.0
treated_doubling_min=72.4
slowdown_percent=7.9
```

The simulation's true slowdown is about 10.5%. Each tool in the understanding pack
shows something the researcher would otherwise not know. Run from the repository root.

## Which choices is the 7.9% resting on?

```bash
python3 packs/understanding/skills/decision-ledger/scripts/decisions.py scan examples/understanding/growth_analysis.py
python3 packs/understanding/skills/decision-ledger/scripts/decisions.py multiverse examples/understanding/growth_analysis.py \
  --vary OUTLIER_RATIO=1.2,1.5,2.0 --vary LOG_PHASE_MIN_OD=0.02,0.05,0.1 --vary LOG_PHASE_MAX_OD=0.2,0.4,0.8 \
  --metric slowdown_percent
```

Four decisions, none recorded as made by anyone. Across 27 reasonable combinations
(24 that produce a result), the slowdown ranges from **3.5% to 8.3%**, and the lower
log-phase cutoff matters most. The direction is stable; the size is not. A paper
should report the range or justify the cutoff, not quote 7.9% alone.

## Where does the 7.9% come from?

```bash
python3 packs/understanding/skills/trace-a-number/scripts/trace.py examples/understanding/growth_analysis.py slowdown_percent
```

The trace lists 31 of the 61 lines, in the order they run: read the CSV, drop
artefacts, fit the log phase of each well, average by condition, compare. It also
shows the one input file and the four parameters involved.

## Does the researcher's picture match the code?

```bash
python3 packs/understanding/skills/teach-back/scripts/teachback.py make \
  examples/understanding/growth_analysis.py:remove_artefacts \
  --case '[[[0, 0.1], [15, 0.1], [30, 0.4], [45, 0.1], [60, 0.1]]]' --note "one point jumps 4x" \
  --out /tmp/quiz.json
python3 packs/understanding/skills/teach-back/scripts/teachback.py ask /tmp/quiz.json
```

Most people predict that the spike at minute 30 is dropped. The code drops the spike
**and both of its neighbours**, because each neighbour is compared with an average
that includes the spike. One bubble removes three good readings. This was a real
surprise when the example was written, not a planted bug. Teach-back found it on
its first case.

## What should the methods section say?

```bash
python3 packs/understanding/skills/code-to-methods/scripts/methods_facts.py examples/understanding/growth_analysis.py
```

The fact sheet lists the input, the four parameters with their comments, every
library procedure with its line, the absence of any randomness, and the three outputs.
A methods paragraph can cite a line for each of its claims.
