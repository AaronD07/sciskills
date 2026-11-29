---
name: test-the-deployment-claim
description: Check whether a model comparison measures performance on the population and at the time the model will actually be used. Use when a predictive model is validated for new patients, sites, units or future visits, or when a reported gain may come from overlap between fitting and evaluation data.
---

# Test the deployment claim

## Workflow

1. Describe the prediction event. Who or what should be new, what can legitimately have been seen, and what information exists at prediction time?
2. Inspect actual membership and feature provenance for fitting, selection and evaluation. Compare identities, related observations, and time boundaries as the use case requires. Check an example on either side of the boundary.
3. Reconstruct the candidate and baseline on a common admissible evaluation. Keep the metric and eligible inputs comparable. Verify the fitted artifact can produce the predictions being claimed.
4. Preserve gains that survive this test. Repair the comparison or narrow its conclusion when the evidence covers a different deployment setting. Confirm the released artifact reflects that choice.

## Guardrails

- Do not report a gain measured on data the deployed model could not have seen apart from the evaluation itself.
- Keep the metric and eligible inputs the same for the candidate and the baseline.

## Completion checklist

- [ ] Prediction event described: what is new, what can have been seen
- [ ] Membership and feature provenance checked across fitting, selection and evaluation
- [ ] Candidate and baseline compared on a common admissible evaluation
- [ ] Conclusion narrowed or repaired where the evidence covers a different setting

## Exercise

Review the [prediction task](../../../../benchmarks/tasks/prediction/). State what the validation population establishes about the proposed use.
