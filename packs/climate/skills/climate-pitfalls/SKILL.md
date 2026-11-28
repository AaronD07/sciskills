---
name: climate-pitfalls
description: Catch the gridded-data mistakes common in climate, weather, ocean and Earth-science analyses, such as unweighted global means, model calendars (noleap, 360_day), longitude conventions, flux and precipitation units, anomaly baselines, fill values and grid orientation. Use when working with NetCDF, GRIB or Zarr data, xarray, climate model output (CMIP), reanalyses or satellite products, or when computing global or regional averages, anomalies, trends or time means.
---

# Climate and Earth-science pitfalls

Use whenever gridded geophysical data is averaged, compared, regridded or converted. These mistakes produce smooth, plausible maps and time series that are quantitatively wrong.

## Workflow

1. **Read the metadata first.** For every variable, read its attributes:
   - `units`, `standard_name`, `cell_methods`
   - the coordinate ranges and order (is latitude north to south? is longitude 0–360?)
   - the calendar of the time axis
   - `_FillValue` and `missing_value`

   `ncdump -h` or `print(ds)` in xarray shows all of them.
2. **Scan.** Run `python3 scripts/climate_scan.py PATH` from this skill's folder. It reports:
   - means over latitude without area weights
   - bare 86400 factors on precipitation or fluxes
   - inline longitude wrapping
   - bare 273.15 offsets
   - arithmetic or comparisons with typical fill values

   Also run `units-and-dimensions`.
3. **Weight by area.**
   - On a regular latitude–longitude grid, cells shrink toward the poles, so global and zonal-band means need weights proportional to cos(latitude): `da.weighted(np.cos(np.deg2rad(da.lat))).mean(("lat", "lon"))`.
   - Use the model's cell areas (`areacella`, `areacello`) when they are available, always for ocean or irregular grids.
   - Mask land or sea explicitly.
4. **Respect the calendar.** Model output often uses `noleap` (365-day) or `360_day` calendars. Monthly means must be weighted by the days in each month when forming seasonal or annual means. Never convert model dates to real-world dates by assuming a standard calendar. xarray with `cftime` handles these calendars.
5. **Convert units once and explicitly.**
   - Precipitation in kg m⁻² s⁻¹ × 86400 is mm/day.
   - Temperatures may be K or °C.
   - Pressure may be Pa or hPa.
   - Heat fluxes have sign conventions (positive downward or upward).

   See [the conventions guide](references/conventions.md).
6. **Define anomalies and trends carefully.** State the baseline period (for example 1991–2020), and compute anomalies against a climatology for each calendar month. State the trend method and its units (per decade), and treat autocorrelation when quoting significance.
7. **Check against a known number.** Examples:
   - global mean near-surface temperature, about 288 K (15 °C)
   - global mean precipitation, about 2.7–3 mm/day
   - the observed warming since pre-industrial, about 1.2–1.3 °C by the early 2020s

   A result off by a large factor points at units or weighting (`order-of-magnitude`).
8. **Report** the variables and their units, the grid and calendar, the weighting, the baseline, the conversions, and the known-number check.

## Guardrails

- Do not regrid or interpolate without saying how (bilinear, conservative), and use a conservative method for fluxes and other extensive quantities.
- Do not compare model and observations without matching their time periods, grids and masks.
- Do not average across ensemble members or models without saying how they are weighted.
- Fill values must be masked before any arithmetic. Check that the data's minimum and maximum are physically plausible.

## Completion checklist

- [ ] Units, coordinates, calendar and fill values read from metadata
- [ ] `climate_scan.py` and `unit_scan.py` run; findings resolved
- [ ] Spatial means area-weighted; land/sea masks explicit
- [ ] Calendar-aware time means
- [ ] Anomaly baseline and trend method stated
- [ ] Result checked against a known magnitude
