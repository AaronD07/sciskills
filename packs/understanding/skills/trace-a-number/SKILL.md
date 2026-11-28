---
name: trace-a-number
description: Explain exactly where a number in a result came from, meaning which input files, data fields, parameters and lines of code produced it, as a step-by-step recipe in execution order, and which code is irrelevant to it. Use when a researcher, co-author or reviewer asks "how did you get this value?", when checking a figure or table before publication, when onboarding someone to an analysis, or when a result looks wrong and you need to know what could have caused it.
---

# Trace a number

Use whenever someone needs to understand or defend a specific number. A paper's figure 3 might be produced by 4,000 lines of code, of which perhaps 60 matter for that one value. This skill finds those 60 and lays them out as a recipe.

## Workflow

1. **Name the number.** Find where it is printed or saved. For a printed `name=value` line or a variable, run `python3 scripts/trace.py SCRIPT.py NAME` from this skill's folder. It produces:
   - the input files
   - the named fields (data columns or dictionary keys) read along the way
   - every parameter the number depends on, with its value
   - the contributing lines grouped by function, in the order they run
   - the functions that play no part
2. **Read the recipe with the researcher.** Translate each step into the science: "reads OD600 for each well", "drops points that differ 1.5× from their neighbours", "fits a line to log OD between 0.05 and 0.4". Ask whether each step is what they intended.
3. **Check the inputs and parameters.** Confirm that each input file is the right version (`data-provenance`), and that each parameter has a reason (`decision-ledger`).
4. **Spot-check one step with a concrete case.** Pick one step that matters, give it a small input whose answer you can work out by hand, and run it (`teach-back` does this systematically).
5. **Write it up.** For a paper, the recipe becomes the methods description of that number (`code-to-methods`). For a reviewer, attach the recipe with line references.

## Guardrails

- The tracer is static. It follows the code as written within one script, and does not follow `eval`, computed attribute names, data-dependent dispatch or other scripts the code runs. Say what it could not see.
- Do not claim a line is irrelevant without checking it by eye when it modifies shared state (globals, mutable arguments).
- If the number is produced by several scripts in sequence, trace each one, and connect them through the files they write and read.

## Completion checklist

- [ ] Recipe produced for the number in question
- [ ] Each step explained in the science's terms and confirmed by the researcher
- [ ] Inputs and parameters accounted for
- [ ] At least one step spot-checked on a hand-computable case
- [ ] Limitations of the static trace stated
