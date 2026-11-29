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
