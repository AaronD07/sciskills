---
name: review-an-analysis-program
description: Test delivered analysis code the way its next user will run it: through its real entry point, on a small input with a known answer and on a changed input. Use when another scientist will run the delivered code on their own data.
---

# Review an analysis program

Use when another scientist will run the delivered code on their own data.

## Workflow

1. Find the promised file and entry point. Load the saved implementation as a caller would. A code block in a conversation cannot satisfy a file-based interface.
2. Construct a small valid input with a result you can calculate independently. Predict the result before running the program. Follow what it reads from its arguments, files or configuration.
3. Change one meaningful input. Predict what should change and what should stay the same. Run both cases against the saved code and compare actual outputs with those predictions.
4. If a case fails, trace the first disagreement, make the smallest justified repair and rerun both cases. Deliver the implementation at the requested location.

Choose input changes the scientific method permits. Reordering observations is meaningful for some analyses. Record the test in working notes when the requested output is code only.

## Guardrails

- Choose input changes the scientific method permits; reordering observations matters for some analyses and not others.
- Make the smallest justified repair, and keep the implementation at the requested location.
- Record the test in working notes when the requested output is code only.

## Completion checklist

- [ ] Promised file and entry point loaded as a caller would
- [ ] Known-answer input predicted, then run
- [ ] One meaningful input changed, with what should and should not change predicted
- [ ] Any failure traced, repaired and both cases rerun

## Exercise

Use the [seeded simulation](../../../../examples/pin-the-environment/). Run its existing entry point with a fixed seed, then change a caller-supplied parameter and check the expected behavior.
