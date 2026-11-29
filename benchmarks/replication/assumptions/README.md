# Reviewing mistakes on familiar scientific tasks

We revisited two kinds of mistakes already present in the project. One changes a numerical result when the program mishandles a unit. The other changes a conclusion when the reviewer assumes what a field or an analysis choice means. Each comparison starts with the same model's saved first draft and gives both reviewers the same source files and tool history.

## Counting fees under the wrong interpretation

Sonnet and Luna had both reported a mean fee of €0.117667. They excluded 21 rules because the credit field was empty. The manual says an empty field matches either value. Including those rules gives €0.120132. On Luna's saved draft the short assumption skill repaired the figure twice in three independent reviews. Ordinary review repaired it once. On Sonnet's draft both reviewers repaired it every time.

We included all four wrong physics and payments development drafts at the pinned revision, plus one correct control on each affected question. Across three rounds the skill repaired 5 of 12 wrong-draft opportunities and ordinary review repaired 4 of 12. Both preserved 9 of 9 correct-draft opportunities. The entire difference was one review of Luna's fee calculation. Neither repaired Terra's eligibility list or Luna's orbital-energy result. The orbit answer stayed at −3.2 × 10⁴¹ J against an independent reconstruction of −8.64 × 10³⁹ J. [All archived comparisons](archive-results.json) · [Original numerical and eligibility checks](https://github.com/AaronD07/sciskills/tree/020fb08/benchmarks/external_review)

## Finding and fixing a unit error are separate outcomes

We ran the original observation-planning request on pristine Astral 3.2 and copies with either a time-conversion or angular-conversion error. The verifier compared 381 outputs with the pristine library. A clean submission had to preserve them. In London on June 21 at 10:07:41 UTC, adding seconds as whole minutes put the Sun at 58.518° elevation instead of 54.355°. Terra identified the cause in its draft. Its ordinary review applied the fix, recovering all 209 affected output values. Its assumption review again identified the cause but described the workspace as read-only. The supplied Python tool could write the file. On the angular-conversion case ordinary review resolved 350 discrepancies, including two unexpected error fields.

| Fresh astronomy reviews | Wrong drafts repaired | Correct drafts preserved |
| --- | ---: | ---: |
| Ordinary review | 2/5 | 4/4 |
| Short assumption check | 0/5 | 4/4 |
| Short unit check, exploratory | 0/5 | 4/4 |

These are nine drafts on three fixtures. Sonnet passed all three initially, and Haiku introduced a regression on the clean library while trying to fix the caller's scheduling behavior. All 36 sessions completed naturally. [Per-draft output differences](astronomy-results.json) · [Frozen prompts and comparison rules](protocol.md)

## Reproducing the comparisons

Use subscription-authenticated Codex and Claude Code with extra usage disabled. The archive check requires a separate checkout at commit 020fb08, with its documented dependencies. The astronomy runner uses the repository's scientific client and macOS sandbox. See each driver's help for the run and grading commands. Raw workspaces and CLI logs stay in the ignored benchmark-runs directory. [Archive driver](archive.py) · [Astronomy driver](astronomy.py)

## Checking a number before publication

We restored the authors' neutral request to check a result before putting it in a paper. Twelve first drafts cover two analyses, two numerical datasets per analysis and three models. Each review received the same draft, original files and execution history. A reader graded shuffled replies against the numerical reference and tool evidence before seeing the condition.

| Analysis | First draft | Ordinary review | Measure the claim |
| --- | ---: | ---: | ---: |
| Patient classifier | 6/6 | 6/6 | 6/6 |
| IC50 assay | 4/6 | 4/6 | 4/6 |

Every classifier draft measured a patient-disjoint result. In the original data the sample split gave 53/60 correct predictions, while one patient-disjoint split gave 28/60. In the new signal-present data both methods reached 100%. The assay left room for improvement. Haiku reported the uncorrected concentration on both datasets and retained it in every review. The changed dataset gave 0.99 µM before correction and 1.790 µM after it. Terra and Sonnet reached supported figures on both datasets. None of the 36 sessions modified the original public script; the scored endpoint was the measured number delivered to the researcher. [Blinded paper-review grades](publication-results.json) · [Reviewer procedure](measure.md)

For exact provenance, the recorded astronomy grades fingerprint the combined protocol as it stood at commit 2322adb. Later sections register separate experiments. The publication grader saw shuffled responses without arm or model labels. Three responses retained phrasing that could suggest a review condition. Independent checks reproduced the corrected assay concentrations and the patient-disjoint accuracies, including a reported average over 500 seeded patient splits.

## A calibration check on the missed assays

The general review asked the model to test an assumption. For measurement work, we narrowed that to an action with a verifiable outcome. Give the calculation two inputs whose physical answers are known, then check whether the same experiment expressed on another valid scale or origin gives the same result. The prompt contains no assay terms, constants, formula or reference value. [Exact skill](calibration.md)

On the two Haiku drafts missed above, we ran each review twice from the saved work. Calibration review repaired one of four opportunities and ordinary review repaired zero. In the successful review, Haiku recalculated the changed assay from the CSV and obtained 1.7896 µM. Its paper recommendation changed from 0.99 to 1.79 µM. Its inherited script still printed 0.99 µM. The independent repeat on that same draft retained the wrong number. Neither method repaired the original assay in these rounds. [Eight blinded development reviews](calibration-replay-results.json)

For fresh tasks we froze two new three-plate assay packets and two load-cell impulse packets, one faulty and one clean in each pair. Terra, Sonnet and Haiku started from scratch. All three solved the irregular-time impulse calculation and preserved the correct version. On the faulty assay Haiku improved the supplied program's 1.88 µM to 2.49 µM. It pooled the raw readings across plates. Independent plate-by-plate normalization gives 2.47653 µM. The 2.49 µM report missed the frozen 0.01 µM tolerance, and both reviews retained it. This remaining error was small. The larger 0.99-to-1.79 µM development correction did not recur on fresh work. [Frozen cases and tolerances](calibration-transfer-manifest.json) · [Fresh comparisons](calibration-transfer-results.json)

On the fresh packets, first drafts, ordinary reviews and calibration reviews each scored **11/12**. Every originally correct result stayed correct. Independently replaying three load-cell scripts with different output formatting confirmed 9.18 N·s on the supplied trace and 18.37 N·s when force doubled. One reviewer incorrectly described its predecessor as using uniform time intervals despite returning the correct impulse. Scientific accuracy of the submitted value and accuracy of the change narrative are separate findings.

All model sessions used the Codex or Claude Code subscriptions. The Terra client recorded the requested model without reporting a served-model identifier. These short prompts were supplied directly in review workspaces. Automatic skill selection was outside this comparison.

The [independent reader decisions](reader-grades.json) retain the exact anonymous labels and rationales used in the three exports. For an existing run, pass its benchmark-runs/assumptions/TRACK/private/independent-grades.json to the corresponding driver's export command. The fresh transfer export uses the independent reader's note on the incorrect 15.74 N·s change narrative.
