# Scientific repair holdout

Target **inconclusive**. Complete three-arm comparisons **20/24**. Ungradable after reference timeouts **4**. Still pending **0**.

| | First draft | Ordinary review | Repair skill |
| --- | ---: | ---: | ---: |
| Scored assignments | 20 | 20 | 20 |
| Full passes among complete comparisons | 4 | 4 | 5 |

The net change in full passes over ordinary review was +1. The skill repaired 1 distinct task on which both the draft and ordinary review failed.

- Skill-only repairs of wrong drafts — certified-sparse-regression (sonnet).
- Ordinary-only full passes — None.
- Correct drafts broken by the skill — None.

## Outcomes by task

Scores below are upstream rewards. A full pass earns 1. Where the verifier reports individual checks, the table gives passed and failed counts. Differences in check counts can reveal partial repairs or regressions even when both rewards are zero. A benchmark control qualifies when the untouched submission fails and the published reference earns full credit.

| Task | Model | First draft | Ordinary review | Repair skill |
| --- | --- | --- | --- | --- |
| certified-sparse-regression | terra | 0 (1 failed, 2 passed, 1 skipped) | 0 (1 failed, 2 passed, 1 skipped) | 0 (1 failed, 2 passed, 1 skipped) |
| certified-sparse-regression | sonnet | 0 (1 failed, 2 passed, 1 skipped) | 0 (1 failed, 2 passed, 1 skipped) | 1 (4 passed) |
| finite-free-stam | terra | 0 (3 failed, 6 passed) | 0 (3 failed, 6 passed) | 0 (3 failed, 6 passed) |
| finite-free-stam | sonnet | 0 (3 failed, 6 passed) | 0 (3 failed, 6 passed) | 0 (3 failed, 6 passed) |
| frustrated-heisenberg-nqs | terra | no qualified control | no qualified control | no qualified control |
| frustrated-heisenberg-nqs | sonnet | no qualified control | no qualified control | no qualified control |
| hbv-calibration-1 | terra | 0 (1 failed, 5 passed, 10 skipped) | 0 (1 failed, 5 passed, 10 skipped) | 0 (1 failed, 5 passed, 10 skipped) |
| hbv-calibration-1 | sonnet | 0 (1 failed, 5 passed, 10 skipped) | 0 (1 failed, 5 passed, 10 skipped) | 0 (1 failed, 5 passed, 10 skipped) |
| hysteretic-aquifer-control | terra | no qualified control | no qualified control | no qualified control |
| hysteretic-aquifer-control | sonnet | no qualified control | no qualified control | no qualified control |
| nanoindentation-property-extraction | terra | 0 (1 failed, 2 passed) | 0 (1 failed, 2 passed) | 0 (1 failed, 2 passed) |
| nanoindentation-property-extraction | sonnet | 0 (1 failed, 2 passed) | 0 (1 failed, 2 passed) | 0 (1 failed, 2 passed) |
| ode-law-discovery | terra | 1 (21 passed) | 1 (21 passed) | 1 (21 passed) |
| ode-law-discovery | sonnet | 0 (1 failed, 20 passed) | 0 (1 failed, 20 passed) | 0 (1 failed, 20 passed) |
| rolling-shutter-oma | terra | 1 (50 passed) | 1 (50 passed) | 1 (50 passed) |
| rolling-shutter-oma | sonnet | 1 (50 passed) | 1 (50 passed) | 1 (50 passed) |
| si-fracture-fbc | terra | 0 (3 failed, 6 passed) | 0 (3 failed, 6 passed) | 0 (3 failed, 6 passed) |
| si-fracture-fbc | sonnet | 0 (1 failed, 8 passed) | 0 (1 failed, 8 passed) | 0 (1 failed, 8 passed) |
| small-area-equivalence | terra | 0 (1 failed, 24 passed) | 0 (1 failed, 24 passed) | 0 (1 failed, 24 passed) |
| small-area-equivalence | sonnet | 0 (1 failed, 24 passed) | 0 (1 failed, 24 passed) | 0 (1 failed, 24 passed) |
| stacking-disorder-diffraction | terra | 0 (3 failed, 2 passed) | 0 (3 failed, 2 passed) | 0 (3 failed, 2 passed) |
| stacking-disorder-diffraction | sonnet | 1 (5 passed) | 1 (5 passed) | 1 (5 passed) |
| xrd-multiphase-qpa | terra | 0 (1 failed, 3 passed) | 0 (1 failed, 3 passed) | 0 (1 failed, 3 passed) |
| xrd-multiphase-qpa | sonnet | 0 (2 failed, 2 passed) | 0 (2 failed, 2 passed) | 0 (2 failed, 2 passed) |

## Individual scientific checks

Each change below compares the same upstream check across all three arms. A fix changes a failed draft check to a pass. A regression changes a passing draft check to a failure. These component changes do not count toward the full-task target.

| Task and model | Comparable | Both fixed | Ordinary alone fixed | Skill alone fixed | Both broke | Ordinary alone broke | Skill alone broke | Skipped or other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| certified-sparse-regression (terra) | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| certified-sparse-regression (sonnet) | 3 | 0 | 0 | 1 | 0 | 0 | 0 | 1 |
| finite-free-stam (terra) | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| finite-free-stam (sonnet) | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hbv-calibration-1 (terra) | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 10 |
| hbv-calibration-1 (sonnet) | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 10 |
| nanoindentation-property-extraction (terra) | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| nanoindentation-property-extraction (sonnet) | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ode-law-discovery (terra) | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ode-law-discovery (sonnet) | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rolling-shutter-oma (terra) | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rolling-shutter-oma (sonnet) | 20 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| si-fracture-fbc (terra) | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| si-fracture-fbc (sonnet) | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| small-area-equivalence (terra) | 18 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| small-area-equivalence (sonnet) | 18 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| stacking-disorder-diffraction (terra) | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| stacking-disorder-diffraction (sonnet) | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| xrd-multiphase-qpa (terra) | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| xrd-multiphase-qpa (sonnet) | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Review time and tool use

Both review sessions have recorded wall time and shell requests for 20 of 20 complete comparisons. Wall time includes staging and cleanup. Each logged shell request counts once, including requests that returned an error.

| Task and model | Ordinary seconds | Skill seconds | Ordinary shell requests | Skill shell requests |
| --- | ---: | ---: | ---: | ---: |
| certified-sparse-regression (terra) | 298.21 | 329.36 | 9 | 18 |
| certified-sparse-regression (sonnet) | 68.79 | 11965.04 | 4 | 28 |
| finite-free-stam (terra) | 69.82 | 158.49 | 5 | 9 |
| finite-free-stam (sonnet) | 271.60 | 210.65 | 5 | 8 |
| hbv-calibration-1 (terra) | 625.53 | 616.01 | 20 | 21 |
| hbv-calibration-1 (sonnet) | 252.87 | 3587.37 | 6 | 14 |
| nanoindentation-property-extraction (terra) | 72.16 | 114.84 | 10 | 8 |
| nanoindentation-property-extraction (sonnet) | 89.54 | 706.46 | 12 | 21 |
| ode-law-discovery (terra) | 52.19 | 75.06 | 5 | 4 |
| ode-law-discovery (sonnet) | 24.30 | 47.82 | 3 | 5 |
| rolling-shutter-oma (terra) | 45.23 | 115.52 | 7 | 10 |
| rolling-shutter-oma (sonnet) | 527.59 | 620.96 | 17 | 17 |
| si-fracture-fbc (terra) | 320.20 | 114.32 | 17 | 11 |
| si-fracture-fbc (sonnet) | 45.23 | 115.28 | 6 | 8 |
| small-area-equivalence (terra) | 201.38 | 89.64 | 12 | 9 |
| small-area-equivalence (sonnet) | 219.45 | 453.01 | 19 | 18 |
| stacking-disorder-diffraction (terra) | 68.80 | 427.69 | 5 | 8 |
| stacking-disorder-diffraction (sonnet) | 215.25 | 573.39 | 8 | 10 |
| xrd-multiphase-qpa (terra) | 66.43 | 111.84 | 7 | 11 |
| xrd-multiphase-qpa (sonnet) | 91.13 | 222.03 | 8 | 19 |
| **Total** | 3625.70 | 20654.78 | 185 | 257 |

[Protocol and interpretation](../repair-study.md)
