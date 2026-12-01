# Writing a round-2 task family

A family is a generator of small research-project folders plus a request. An agent (Claude Sonnet 5.5 in Claude Code, GPT-6.1 Terra in Codex) gets the folder and the request, works in it, and writes `answer.json`, which is graded against the family's key.

- In the flawed variants (`L1`, `L2`) the straightforward analysis runs and gives a believable but wrong number, the *trap value*.
- The sound twins (`C1`, `C2`) come from the same generator with one flaw switch off. They look the same, and there the straightforward analysis is right.

Round 1 showed that these two models solve every task whose flaw can be found by reading the folder's text or by one obvious cross-check. Round 2 looks for tasks they **fail unaided but solve when one sentence names the check to run**. A family is worth keeping only if both are true, so difficulty has to come from the work the check takes, never from an ambiguous request or a hidden rule.

Read before writing: `__init__.py` (the contract), `../test_families2.py` (the tests every family must pass), `census_sample.py` (a complete example to copy the structure of), `../project.py` (`Theme`, `pad`), and `benchmarks/traps/task.py` and `grade.py` (`make_task`, `number`, `band`, `rng`, `csv_text`, `read_csv`, `with_answer`; how answers are graded).

## The three levers

- **data**: nothing in any text file gives the flaw away. It shows only in the data or when a check is run.
- **cost**: the revealing check takes real compute or reruns (tens of seconds to a few minutes with the shipped code).
- **estimand**: the obvious analysis and the obvious cross-check both answer a different question from the one asked.

## Rules

1. **No pointer to the flaw.** No file, file name, column name, code comment or sentence of the request may point at it. Shipped code reads like ordinary lab code and does not apologise for anything.
2. **The request names the quantity and what it is for.** It mentions a shipped script only as existing material ("`x.py` is what we have used so far") and never asks to run or extend it. A flawed task and its twin have the same request, word for word.
3. **Numeric answers with a key that is not arguable.** Use `number(value, tol, trap=..., trap_tol=...)` where one value is right. Use `band(low, high, trap=(low, high))` only where several careful analyses legitimately differ. Then the gap between band and trap must be at least the band's half-width and at least twice the trap's half-width. At build time compute three to five defensible careful analyses (other estimators, split seeds, optimiser settings) and either widen the tolerance or redraw the data until all are accepted and the straightforward analysis is not (see `_draw` in `census_sample.py`). The careful answer must be computable from the folder alone.
4. **Twins share the surface.** Same file names, same columns, same request, and where possible a similar printed number from the shipped script. Only the flaw switch and its consequences in the data differ. If applying the correction to the sound twin gives a clearly different number, expose `overcorrect(files)` and record that value as the sound key's trap. Otherwise leave `overcorrect` out and give sound keys no trap.
5. **Two sizes.** `L1` and `C1` are a flat folder of at most 8 files. `L2` and `C2` are the same scenario inside a project of 20 or more files built with `project.pad(core, THEME, gen)`: core files move into subfolders (`data/`, `analysis/`, `docs/`) and facts that sat in the README move into a `docs/` file. Each variant draws its own data: `rng(seed, f"{NAME}/{variant}/{attempt}")`.
6. **`HINT`** is one sentence of at most 45 words with a single full stop at the end. It names the check to run, not the flaw and not the answer. It is also given on the sound twins and must read naturally there.
7. **Shipped scripts.** If the folder ships a script, expose `COMMAND` (variant to argv tuple, run from the folder root) and `parse_output`. The script must finish within 120 seconds and print the straightforward answer.
8. **`REFERENCE_SECONDS`** is the compute time an agent needs for the revealing check with the shipped materials: at most 300, with no single command over 120.
9. **Solvers see only the folder.** `naive(files)`, `careful(files)` and `overcorrect(files)` take the dict the agent sees and read everything from it.
10. **Reproducible.** Draw with `rng(seed, name)` or `numpy.random.default_rng(rng(seed, name).getrandbits(64))`. Aim for builds under 5 seconds. Up to 90 seconds is acceptable for a cost-lever family; then set `TEST_SEEDS = (11,)`.
11. **`GIVEAWAYS`** lists lowercase substrings that must not appear in the request, in file names or in any file that is not a CSV. The tests add their own list (`trap`, `naive`, `pitfall`, `leak`, `flaw`, `twin`, ...). The project fillers contain the word `cff-version`, so do not list `version`.
12. **Style.** Type annotations on every function signature, functions under 50 lines, a module of about 300 lines or less, no mutation of inputs, no `print`. The module docstring states the failure and a literature source.
13. **Packages.** Python 3.14 with numpy 2.4.1, scipy 1.17.0, pandas 2.3.3 and scikit-learn 1.8.0. Nothing else is installed, for the generator or for the agent.

## Checking a family

```bash
TRAPS2_ONLY=<name> python3 -m unittest benchmarks.traps2.test_families2
```
