---
name: challenge-the-scientific-result
description: Find consequential errors in a delivered result by locating the assumption that sets its value and trying to falsify it in a scratch copy, then repairing it at its source. Use when reviewing a finished result whose value rests on an assumption, a representation or a discarded alternative that nobody measured.
---

# Challenge the scientific result

## Workflow

1. Read the original request alongside the delivered result. Locate the decisions that actually set its value. In the work history, look for an alternative that was discarded without a measurement, or a check that uses the same assumption as the calculation. Write down what observation would distinguish the alternatives.
2. Try to falsify that assumption in a scratch copy. For a numerical method, express the same physical input in a different valid representation and compare each affected output. For an inference from observations, rerun the decision with the most influential observation set aside and inspect what evidence it represented. Choose the challenge from the scientific claim.
3. Check that the experiment can detect an error of practical size. Repeat it where the original example gave little coverage. If two plausible answers disagree, use the specification or independent measurements to decide between them. A change in the result alone does not settle which answer is better.
4. Apply a supported correction at its source, regenerate the deliverable and repeat the comparison across the affected cases. Check another requirement that could get worse. Record the numerical effect on both. If the evidence cannot support a correction, state which decision remains unresolved.

## Guardrails

- Work in a scratch copy until a correction is supported.
- A change in the result alone does not show which answer is better; use the specification or independent measurements.
- Check that a correction does not make another requirement worse, and record the effect on both.

## Completion checklist

- [ ] Decisions that set the result located, with a distinguishing observation written down
- [ ] Assumption challenged in a scratch copy
- [ ] Experiment shown able to detect an error of practical size
- [ ] Correction applied at its source and compared across affected cases, or the open decision stated

## Exercise

Review a reported population trend after a survey changes how it samples households. Identify which records drive the change and test whether the measurement procedure can explain it.
