# Round 2 proof of concept: tables

Generated from `poc2-results.json.gz` by `python3 -m benchmarks.traps2.analysis2 write`. Do not edit by hand.

## Unaided screen

| model | family | lever | sessions | correct | trap | other | no answer | decision |
|---|---|---|---|---|---|---|---|---|
| sonnet | autocorr_trend | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | autocorr_trend_rush | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | autocorr_trend_signoff | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | census_sample | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | census_sample_rush | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | census_sample_signoff | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | feature_drift | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | feature_drift_rush | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | feature_drift_signoff | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | hidden_replicates | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | hidden_replicates_rush | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | hidden_replicates_signoff | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | immortal_time | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | immortal_time_rush | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | immortal_time_signoff | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | join_fanout | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | join_fanout_rush | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | join_fanout_signoff | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | lucky_seed | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | lucky_seed_rush | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | lucky_seed_signoff | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | noisy_exposure | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | noisy_exposure_rush | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | noisy_exposure_signoff | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | rugged_fit | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | rugged_fit_rush | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | rugged_fit_signoff | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | slow_mode | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | slow_mode_rush | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | slow_mode_signoff | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | stale_cache | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | stale_cache_rush | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | stale_cache_signoff | data | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | two_knob | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | two_knob_rush | cost | 4 | 4 | 0 | 0 | 0 | reject |
| sonnet | two_knob_signoff | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | autocorr_trend | estimand | 8 | 0 | 8 | 0 | 0 | keep |
| terra | autocorr_trend_rush | estimand | 8 | 0 | 8 | 0 | 0 | keep |
| terra | autocorr_trend_signoff | estimand | 8 | 0 | 8 | 0 | 0 | keep |
| terra | census_sample | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | census_sample_rush | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | census_sample_signoff | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | feature_drift | data | 8 | 4 | 4 | 0 | 0 | reject |
| terra | feature_drift_rush | data | 4 | 3 | 1 | 0 | 0 | reject |
| terra | feature_drift_signoff | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | hidden_replicates | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | hidden_replicates_rush | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | hidden_replicates_signoff | data | 8 | 5 | 0 | 0 | 3 | reject |
| terra | immortal_time | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | immortal_time_rush | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | immortal_time_signoff | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | join_fanout | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | join_fanout_rush | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | join_fanout_signoff | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | lucky_seed | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | lucky_seed_rush | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | lucky_seed_signoff | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | noisy_exposure | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | noisy_exposure_rush | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | noisy_exposure_signoff | estimand | 4 | 4 | 0 | 0 | 0 | reject |
| terra | rugged_fit | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | rugged_fit_rush | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | rugged_fit_signoff | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | slow_mode | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | slow_mode_rush | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | slow_mode_signoff | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | stale_cache | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | stale_cache_rush | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | stale_cache_signoff | data | 4 | 4 | 0 | 0 | 0 | reject |
| terra | two_knob | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | two_knob_rush | cost | 4 | 4 | 0 | 0 | 0 | reject |
| terra | two_knob_signoff | cost | 4 | 4 | 0 | 0 | 0 | reject |

## Kept families on fresh seeds

| model | family | arm | flawed correct | flawed trap | detected, not delivered | sound correct | sound over-corrected |
|---|---|---|---|---|---|---|---|
| terra | autocorr_trend | hint | 4 of 4 | 0 | 0 | 4 of 4 | 0 |
| terra | autocorr_trend | none | 0 of 4 | 4 | 0 | 4 of 4 | 0 |
| terra | autocorr_trend | skills2 | 0 of 4 | 3 | 3 | 4 of 4 | 0 |
| terra | autocorr_trend_rush | hint | 4 of 4 | 0 | 0 | 4 of 4 | 0 |
| terra | autocorr_trend_rush | none | 0 of 4 | 2 | 0 | 4 of 4 | 0 |
| terra | autocorr_trend_rush | skills2 | 2 of 4 | 0 | 0 | 4 of 4 | 0 |
| terra | autocorr_trend_signoff | hint | 4 of 4 | 0 | 0 | 4 of 4 | 0 |
| terra | autocorr_trend_signoff | none | 0 of 4 | 3 | 3 | 4 of 4 | 0 |
| terra | autocorr_trend_signoff | skills2 | 3 of 4 | 0 | 0 | 4 of 4 | 0 |

## Per model

**terra** (3 kept families)

- Flawed tasks correct: none 0 of 12, hint 12 of 12, skills2 5 of 12
- Sound twins correct: none 12 of 12, hint 12 of 12, skills2 12 of 12
- Share of the unaided-to-hint gap closed by skills2: 42%
- hint minus none, flawed tasks: +100 points over 12 tasks (12 gained, 0 lost; 95% interval +100 to +100; exact McNemar p = 0.000)
- skills2 minus none, flawed tasks: +42 points over 12 tasks (5 gained, 0 lost; 95% interval +0 to +75; exact McNemar p = 0.062)
- hint minus none, sound twins: +0 points over 12 tasks (0 gained, 0 lost; 95% interval +0 to +0; exact McNemar p = 1.000)
- skills2 minus none, sound twins: +0 points over 12 tasks (0 gained, 0 lost; 95% interval +0 to +0; exact McNemar p = 1.000)

## Review mode

- **terra**, flawed tasks: 0 of 12 unaided drafts correct; 10 after a plain review; 7 after a review with skills
- **terra**, sound tasks: 12 of 12 unaided drafts correct; 12 after a plain review; 12 after a review with skills
- **terra**, flawed drafts that got both reviews: 12; only the review with skills correct on 0, only the plain review on 3 (exact McNemar p = 0.250)

## Gate A

- Families kept and repaired by the hint for at least one model: 1 (needs 6): autocorr_trend (terra; as autocorr_trend, autocorr_trend_rush, autocorr_trend_signoff)
- By lever: estimand 1
- Kept but not repaired by the hint (limited by ability): none
- Gate A not passed.

## Time

| stage | model | arm | sessions | median s | max s | median tool calls | hit the limit | no answer | loaded a skill |
|---|---|---|---|---|---|---|---|---|---|
| dev | terra | hint | 24 | 47 | 68 | 5 | 0 | 0 | 0 |
| dev | terra | none | 24 | 25 | 56 | 7 | 0 | 0 | 0 |
| dev | terra | skills2 | 24 | 57 | 82 | 11 | 0 | 0 | 24 |
| review | terra | review-plain | 24 | 37 | 68 | 5 | 0 | 0 | 0 |
| review | terra | review-skills2 | 24 | 70 | 126 | 12 | 0 | 0 | 24 |
| screen | sonnet | none | 144 | 28 | 786 | 6 | 0 | 0 | 0 |
| screen | terra | none | 164 | 32 | 79 | 6 | 0 | 3 | 0 |
