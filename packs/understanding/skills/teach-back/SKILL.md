---
name: teach-back
description: Verify that the researcher, not just the AI, understands what a piece of code does, by having them predict its output on carefully chosen cases before running it, and treating every wrong prediction as either a misunderstanding to fix or a bug to report. Use when code a researcher will rely on has just been written or changed, before results are published, when handing an analysis to a new student or collaborator, or when the researcher says they are not sure what the code does.
---

# Teach-back

Use when code is about to be trusted by someone who did not write it. With AI writing the code, "it runs and the numbers look fine" can replace understanding entirely. Teach-back is borrowed from clinical practice, where a patient explains the instructions back. Here, the researcher predicts what the code will do, then sees what it does.

## Workflow

1. **Pick the functions that carry the science.** Use `trace-a-number` to find the functions a headline result depends on, and choose two or three of them, usually the filters and transformations where intent and implementation can drift apart.
2. **Choose probing cases.** For each function, pick three to six small inputs that test the behaviour the researcher cares about:
   - a typical case
   - an edge: empty, zero, a single point
   - the boundary of every threshold
   - a deliberately awkward case, such as one outlier or a tie

   Write a one-line note for each saying what it probes.
3. **Make the quiz.** Run `python3 scripts/teachback.py make FILE.py:FUNCTION --case '[args]' --note "what it probes" ... --out quiz.json` from this skill's folder. It runs the code and stores the answers without showing them.
4. **Ask before revealing.** Run `python3 scripts/teachback.py ask quiz.json` with the researcher at the keyboard. Or collect their predictions in chat, save them as JSON, and run `check quiz.json --predictions predictions.json`. Do not show the answers first, and do not lead them toward the answer.
5. **Resolve every surprise.** Decide together whether the prediction or the code was wrong:
   - **The prediction was wrong:** explain the behaviour, and record why in a comment or the docs.
   - **The code was wrong:** fix it, add the case as a test (`known-answers-first`), and rerun any affected results.
   **With no researcher at the keyboard** (a review you were asked to do on your own, or before you show the quiz to anyone), run the same check against the code's stated intent. Before reading the function body, write down what its docstring, comments, parameter names, the README or the paper say it should return for each case. Where the stated intent is ambiguous ("normalised to the control" — with or without the blank?), resolve it against the field's standard formula or the paper (`paper-to-code-consistency`) and write the prediction from that. Save those predictions as JSON, labelled as yours, then run `check`. Every surprise is a gap between what the code says it does and what it does. Report each one to the researcher as a likely bug or a missing explanation.
6. **Keep the record.** Save the record (`--record teachback.md`) with the analysis. It is evidence that a person understood the code that produced the results.

## Guardrails

- Never fill in predictions on the researcher's behalf, and never present the quiz as a test of the person. Predictions you make from stated intent are a check on the code, labelled as yours; they do not replace the researcher's own teach-back. It tests the code and the shared understanding of it.
- Choose cases from the science, not from the code's own branches only. A case the code handles "correctly" may still be scientifically wrong.
- A matched quiz does not prove the code correct. It shows the researcher's understanding and the code agree on these cases.

## Completion checklist

- [ ] Functions chosen from what the headline results depend on
- [ ] Probing cases written, each with a note
- [ ] Researcher predicted before seeing answers (or, working alone, predictions written from the stated intent before reading the implementation)
- [ ] Every surprise resolved as a misunderstanding (documented) or a bug (fixed and tested)
- [ ] Record saved with the analysis

## Example

`examples/understanding/` contains a growth-curve analysis. Its first teach-back case, a single 4× spike in an otherwise flat series, reveals that the artefact filter removes the spike and both of its neighbours. That was a real surprise when this example was written, not a planted bug.
