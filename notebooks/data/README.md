# Field-site weather records

Simulated hourly logger records for the weather activity (`../weather_visualization.ipynb`), 1 June to 31 August 2025. The sites are fictional; do not cite these files as real weather. Treat them as raw input: never edit them in place.

## Sites

| Site | Setting | Elevation | File |
| --- | --- | --- | --- |
| COAST-01 | Coastal headland, 2 km from the sea | 15 m | `coast_01.csv` |
| VALLEY-02 | Inland valley floor | 150 m | `valley_02.csv` |
| RIDGE-03 | Exposed ridge above the valley | 1,000 m | `ridge_03.csv` |

## File formats

Each site's logger exports its own format. All timestamps are local time, one reading per hour; a missing row means the logger recorded nothing that hour.

| File | Columns | Timestamp format | Units as exported |
| --- | --- | --- | --- |
| `coast_01.csv` | `timestamp`, `air_temp_c`, `rh_pct` | `2025-06-01T13:00` | °C, % relative humidity |
| `valley_02.csv` | `date`, `hour`, `TempC`, `RH` | date `2025-06-01`, hour `0`–`23` | °C, % relative humidity |
| `ridge_03.csv` | `Time`, `Temp_F`, `Humidity_%` | `06/01/2025 13:00` (month first) | °F, % relative humidity |

## Team definitions

- **Hot day:** daily maximum air temperature of 30 °C or more.
- **Decision:** the site with the fewest hot days is preferred for heat-sensitive sampling.

## Previous analysis

`../weather_prep.py` combines the three files into one hourly table in °C and counts hot days per site. Its author concluded: *"COAST-01 had the fewest hot days; recommend it for heat-sensitive sampling."* That conclusion has not been reviewed.
