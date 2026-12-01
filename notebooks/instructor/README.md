# Weather activity: instructor notes

Answer key for `../weather_visualization.ipynb`. Do not copy this folder into a learner's practice project.

- `make_weather_data.py` regenerates `../data/*.csv` byte for byte (seed 2411).
- `weather_solution.py` fills every TODO cell; `tests/test_weather_activity.py` runs the notebook with it.

## What is planted

| Problem | Where | How learners should catch it |
| --- | --- | --- |
| Conversion drops the −32 offset (`temp_f / (9/5)`), so RIDGE-03 reads 17.8 °C too warm | `weather_prep.py` | Known answers fail (32 °F → 17.8 °C). Physically, RIDGE-03 should be about 5.5 °C cooler than VALLEY-02 (850 m × 6.5 °C/km), but the analyst's data put it 11.8 °C warmer. The units scanner finds nothing. |
| COAST-01 logger outage from 22 July 09:00 to 30 July 08:00, during the heatwave | `coast_01.csv` | Figure 1. COAST-01 looks cool partly because it was not recording during the hottest week. |
| Partial days: COAST-01 on 22 and 30 July, VALLEY-02 afternoons (10:00–16:00) on 9 June, 14 July and 19 August | data files | The analyst's daily max uses whatever hours exist. A `MIN_HOURS` rule anywhere from 18 to 23 gives the same answer. |
| Real downslope-wind event at RIDGE-03, 18 June 13:00–16:00: +4.2 °C jump, humidity 47 % → 13 % | `ridge_03.csv` | It is real: humidity moves with it and it lasts four hours. Keep it. Removing it only strengthens the RIDGE-03 result, which is not a reason to remove it. |

## Expected results

| Hot days (daily max ≥ 30 °C) | COAST-01 | RIDGE-03 | VALLEY-02 |
| --- | --- | --- | --- |
| Analyst (bug, no coverage rule) | 4 of 85 days | 92 of 92 | 48 of 92 |
| Fixed conversion, all valid days (`MIN_HOURS = 20`) | 4 | 9 | 46 |
| Fixed conversion, 80 shared valid dates | **4** | **1** | **37** |

- **Recommendation:** RIDGE-03. It has the fewest hot days on dates all sites recorded, at 28, 30 and 32 °C (5/2/73, 4/1/37 and 2/0/13 for COAST/RIDGE/VALLEY).
- **Fixing only the conversion still points to COAST-01.** Both fixes are needed.
- **Mean daily max** after the fix: COAST-01 23.4 °C, RIDGE-03 24.7 °C, VALLEY-02 30.7 °C. Ranking by mean would favour COAST-01. The team's metric is hot days, which is worth discussing.
- **Limitation:** COAST-01's behaviour during the late-July heatwave is unknown. In the early-July hot spell, COAST-01 reached 30 °C on 4 days and RIDGE-03 on none.

## Bonus answers

- **Heat index:** the reference matches the NWS chart within 1.5 °F; the regression's stated error is ±1.3 °F. On shared dates, peak heat index ≥ 32 °C occurs on COAST-01 5 days, RIDGE-03 0 and VALLEY-02 6. Humidity makes COAST-01 nearly as stressful as VALLEY-02, so RIDGE-03 still wins.
- **Sensitivity:** RIDGE-03 has the fewest hot days in all 24 combinations of `MIN_HOURS` (12/18/20/24), threshold (28/30/32 °C) and keeping or dropping the 18 June event.

## What to look for

A complete answer points to checks, not just a plot. It should include failing then passing known answers, the elevation check, the coverage figure, a `MIN_HOURS` rule with a reason, the decision on the 18 June event with its evidence, the shared-dates table, and a caption that says the data are simulated and names the COAST-01 gap.
