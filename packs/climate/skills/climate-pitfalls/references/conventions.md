# Climate data conventions

## Units

| Quantity | Common units | Conversion |
| --- | --- | --- |
| Precipitation, evaporation, runoff | kg m⁻² s⁻¹ | × 86400 = mm/day (1 kg m⁻² of water is 1 mm) |
| Precipitation (reanalysis) | m per accumulation period (ERA5 `tp`: metres per hour) | × 1000 = mm per period |
| Temperature | K, °C | °C = K − 273.15 (differences are the same) |
| Pressure | Pa, hPa (= mbar) | 1 hPa = 100 Pa |
| Geopotential | m² s⁻² | ÷ 9.80665 = geopotential height in m |
| Heat flux | W m⁻² | check the sign convention (positive up or down) |
| Sea level, ocean heat content | m, J m⁻² or J | check reference levels and depth ranges |

## Area weighting

For a regular latitude–longitude grid the area of a cell is proportional to
cos(latitude). A global mean without weights over-represents polar regions, which
are colder and warming faster, so both the level and the trend come out wrong.

```python
weights = np.cos(np.deg2rad(ds.lat))
global_mean = ds.tas.weighted(weights).mean(("lat", "lon"))
```

Prefer the model's own cell areas when available; for ocean or curvilinear
grids they are required.

## Calendars

| CF calendar | Year length | Note |
| --- | --- | --- |
| `standard` / `gregorian` | 365 or 366 days | mixed Julian/Gregorian before 1582 |
| `proleptic_gregorian` | 365 or 366 days | Gregorian extended backward |
| `noleap` / `365_day` | 365 days | no 29 February |
| `all_leap` / `366_day` | 366 days | always 29 February |
| `360_day` | 360 days | twelve 30-day months |

Weight monthly means by month length when averaging to seasons or years:
`ds.time.dt.days_in_month` works with cftime calendars.

## Longitude

- Grids use either 0 to 360 or −180 to 180. Convert with `((lon + 180) % 360) - 180` and then sort by longitude (`ds.sortby("lon")`), or regional selections cut across the seam.
- Regions crossing the date line or the prime meridian need two slices or a rolled grid.

## Latitude order

Some datasets store latitude from north to south (ERA5, many GRIB files). `ds.sel(lat=slice(-30, 30))` then returns nothing; use `slice(30, -30)` or `sortby("lat")`.

## Fill values

Common fill values are 1e20 (CMIP), 9.96921e36 (the NetCDF default), −999 and −9999.
xarray masks `_FillValue` and `missing_value` on reading by default; plain NetCDF
readers and CSV exports may not. Check minimum and maximum values for plausibility.
