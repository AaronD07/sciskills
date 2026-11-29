# Environment example: getting the same answer twice

## The situation

`experiment.py` estimates the number pi by a classic trick: scatter random
points over a square and count how many land inside a circle drawn in it. The
more points, the closer the answer gets to 3.14159.

The program uses randomness, like many real simulations and statistical
methods. That raises a basic question for any published result: if someone
reruns this next year, on another computer, will they get the same number?

## What this example shows

Two things decide whether a result can be repeated exactly:

- **The random numbers.** Computers generate "random" numbers from a starting
  value called a seed. With the same seed you get the same sequence, and
  therefore the same answer. This script takes the seed as an input
  (`--seed 42`), so rerunning with the same seed gives the same estimate to
  the last digit (3.126 with seed 42), and a different seed gives a slightly
  different one (3.1496 with seed 7). The included tests check that the same
  seed repeats exactly and that the estimate is close to pi.
- **The software.** The same code can give different answers on a different
  version of Python or of the libraries it uses. This example deliberately uses
  nothing beyond Python itself, so there is little to pin down: just the Python
  version, which you should write down.

## What the skill does in a real project

Real projects depend on outside packages (NumPy, pandas and so on), and their
behaviour changes between versions. The `pin-the-environment` skill has the
agent record the exact versions in a lockfile, fix and record every seed, and
then check that the project rebuilds and gives the same results from a clean
start. It also tells the agent not to invent a lockfile or change dependencies
without asking.

This example is too small to need a lockfile, and that is its limit. Its job is
to show the seed habit in a form small enough to read in a minute.

## Why it matters

"I can't reproduce your result" is one of the most common problems in
computational science, and it often comes down to an unrecorded seed or a
package that changed underneath the code. Both are cheap to record at the time
and almost impossible to recover later.

## Try it yourself

```bash
cd examples/pin-the-environment
python3 --version
python3 experiment.py --seed 42
python3 experiment.py --seed 42     # same number again
python3 experiment.py --seed 7      # a slightly different number
python3 -m unittest discover -s . -p 'test_*.py'
```

To try the skill with an agent, ask it:

> Follow the `pin-the-environment` skill for this example. Identify what is already reproducible, what metadata is missing, and what would change if we introduced NumPy. Do not invent a lockfile or modify dependencies without asking.
