---
name: lab-handoff
description: Capture what a departing student, postdoc or collaborator knows about a research codebase before they leave, with a generated handoff document (what each script reads and produces, its parameters, undocumented and AI-made decisions, notebooks with hidden state, missing tests, locks and provenance) and a prioritised list of questions only that person can answer. Use when someone is leaving or changing projects, when inheriting an analysis from someone else, when a project has gone quiet for months, or when asked to document a lab's code for a newcomer.
---

# Lab handoff

Use before knowledge walks out of the door. In research groups, analysis code usually has one person who understands it, and when that person graduates the results become unreproducible within a year. With AI writing more of the code, even its author may not know why a choice was made. This skill turns what can be read from the code into a document, and what cannot into questions.

## Workflow

1. **Generate the handoff.** Run `python3 scripts/handoff.py PROJECT --out HANDOFF.md` from this skill's folder. For every script it lists:
   - what the script reads and produces
   - its parameters and libraries
   - how many analytic decisions are unrecorded or were made by an AI

   It also covers notebooks with hidden-state problems, tests, environment and lock files, provenance records and data files, and ends with questions for the departing author. It uses the `code-to-methods`, `decision-ledger` and `notebook-hygiene` tools when they are installed alongside.
2. **Sit down with the author.** Go through the questions in order, while the author is still available, and record the answers in `HANDOFF.md` in their own words. Ask especially:
   - why each unrecorded parameter has its value
   - which notebook cells produced which figures
   - which data versions and seeds produced the published numbers
   - what they know is fragile
3. **Turn answers into durable records.**
   - Tag decisions in the code (`# DECISION(human): …`).
   - Record data provenance (`data-provenance`) and pin the environment (`pin-the-environment`).
   - Add a known-answer test for each published number the author can reproduce (`known-answers-first`).
4. **Map the outputs.** For each figure or number in the group's papers, find the script and line that produces it, and trace it (`trace-a-number`). Add a table to `HANDOFF.md` mapping paper figure to script to data file.
5. **Test the handoff.** Ask the incoming person to reproduce one published result using only `HANDOFF.md`. Wherever they get stuck is a gap; fill it.
6. **Report** what was captured, which questions remain open, and the result of the reproduction test.

## Guardrails

- The generated document comes only from reading files. It cannot know why choices were made, which outputs were published or what is broken. Never present it as complete without the author's answers.
- Do not put personal data, credentials or unpublished results into the handoff document if it will be shared beyond the group.
- Record answers in the author's words, and mark anything inferred as inferred.

## Completion checklist

- [ ] `handoff.py` run; HANDOFF.md generated
- [ ] Questions answered by the departing author, in their words
- [ ] Decisions tagged, provenance recorded, environment pinned
- [ ] Published figures mapped to scripts and data
- [ ] One result reproduced by the incoming person from the handoff alone
