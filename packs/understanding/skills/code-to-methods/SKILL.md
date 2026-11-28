---
name: code-to-methods
description: Write or check the methods section of a paper against what the analysis code actually does, using a fact sheet of software versions, inputs, parameters, procedures, randomness and outputs extracted from the code, with a code line cited for every claim. Use when drafting methods, supplementary methods or a data-availability statement, when a reviewer asks how an analysis was done, or when checking that a manuscript still matches code that has changed.
---

# Code to methods

Use when prose about an analysis is written or checked. Methods sections drift from the code: parameters change after the draft, a step is added, a default changes in a library upgrade. Writing methods from facts extracted from the code, with a line cited for every claim, keeps them honest, and it also shows the researcher what their code does.

## Workflow

1. **Extract the facts.** Run `python3 scripts/methods_facts.py ANALYSIS.py [OTHER.py ...] --markdown methods-facts.md` from this skill's folder. It reads the code without running it, and lists:
   - software and versions
   - input files
   - parameters with their comments
   - every library procedure called, grouped by library
   - seeds and random-number generators
   - outputs

   Each item has its file and line.
2. **Write the methods from the sheet only.** Draft one paragraph per analysis step, in the field's usual style. Cite the sheet's line for every quantitative claim, at least in a working draft.
   - Where a sentence needs a fact the sheet does not have, such as an instrument model or the reason for a threshold, ask the researcher. Never invent it.
   - Where the sheet has a fact the prose leaves out, decide with the researcher whether it belongs. Usually it does if it could change the result (see `decision-ledger`).
3. **Check an existing methods section.** Go claim by claim and mark each one:
   - **supported:** a line backs it
   - **contradicted:** the code does something else
   - **unsupported:** nothing in the code says it

   Report contradictions first. They mean either the paper or the code is wrong.
4. **Pin the details reviewers need.** Record:
   - exact package versions, from the lockfile rather than "latest" (`pin-the-environment`)
   - seeds, and what they control
   - the exact statistical procedures (for example "Welch's t-test, two-sided", not just "t-test")
   - how missing values and outliers were handled
5. **Keep them in sync.** Store the fact sheet with the manuscript. Regenerate it before submission and before each revision, and diff it against the previous version.

## Guardrails

- Never describe a procedure the code does not perform, or a parameter value it does not use.
- The sheet comes from static reading. Values computed at run time, defaults inside libraries, and code in other languages need checking by hand. Say which.
- The sheet records which Python made it. Confirm that the same environment produced the published results.

## Completion checklist

- [ ] Fact sheet generated from the code that produced the results
- [ ] Methods drafted or checked claim by claim against it
- [ ] Contradictions resolved; unsupported claims either backed by the researcher or removed
- [ ] Versions, seeds, exact procedures and missing-data handling stated
- [ ] Fact sheet stored with the manuscript for later diffs
