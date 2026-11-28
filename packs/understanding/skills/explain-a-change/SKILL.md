---
name: explain-a-change
description: Explain what a code change does to the science, beyond the text diff, by reporting which parameters and analytic choices changed, which functions changed behaviour (ignoring comments and formatting), and how much every printed result moved when both versions are run. Use when reviewing changes an AI (or a collaborator) made to analysis or simulation code, before merging a refactor or "cleanup", when results changed and nobody knows why, or when writing a changelog for a new version of an analysis.
---

# Explain a change

Use whenever analysis code changes. An agent's "I refactored the script for clarity" can hide a changed threshold or a new filter. A text diff shows characters; a researcher needs to know whether the science changed, and by how much.

## Workflow

1. **Compare the versions.** Run `python3 scripts/science_diff.py OLD.py NEW.py --run` from this skill's folder, or `python3 scripts/science_diff.py analysis.py --git HEAD~1 --run` against a commit. It reports:
   - parameters added, removed or changed, with their values
   - functions whose behaviour may differ, with comments, docstrings and formatting ignored
   - analytic choices (thresholds, `ddof`, `dropna`, seeds) that appeared or disappeared
   - every `name=value` output of both versions, with absolute and relative change
2. **Account for every scientific change.** For each changed parameter, function or choice, write one sentence: what changed, why, and who decided. If the change was meant to be cosmetic and any output moved, treat it as a bug until explained.
3. **Check that intended changes did what was intended.** Where a change was meant to fix something, check its effect on a known answer (`known-answers-first`) as well as on the outputs.
4. **Look at the size of the movement.** Small movements in the last digit after a library upgrade are expected; say so. Movements larger than the uncertainty the paper reports need the researcher's attention before merging.
5. **Write the changelog.** Record the scientific changes and their effects in the commit message or the analysis's changelog, in the researcher's terms. For example: "artefact threshold 1.5 → 2.0; slowdown 7.9% → 8.1%".

## Guardrails

- `--run` executes both versions. Only use it on code you trust, and on data you are allowed to use.
- The function comparison is structural. It flags any change to code, including harmless renames, so read each flagged function.
- Outputs are read from `name=value` lines. For figures and files, compare them separately (`golden-file-regression`).
- Never merge a change that moves published results without the researcher's explicit agreement.

## Completion checklist

- [ ] `science_diff.py` run on the change, with `--run` where safe
- [ ] Every changed parameter, function and choice explained, with who decided
- [ ] Output movements compared with the expected size of the change
- [ ] Changelog written in scientific terms
