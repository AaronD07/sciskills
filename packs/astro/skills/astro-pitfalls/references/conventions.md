# Astronomy conventions

## Angles

- Right ascension is often given in hours: 1 h = 15°. `SkyCoord("10h21m00s +12d00m00s")` parses sexagesimal safely.
- 1° = 3600″; 1 rad ≈ 206,265″; 1 mas = 10⁻³″.
- On the sky, an RA difference must be scaled by cos(Dec): Δθ ≈ √((Δα cos δ)² + Δδ²) for small separations. Use `SkyCoord.separation` in general.

## Time

| Quantity | Relation |
| --- | --- |
| MJD | JD − 2,400,000.5 (so MJD days start at midnight, JD days at noon) |
| Unix time | seconds since 1970-01-01 UTC, ignoring leap seconds |
| TT | TAI + 32.184 s; TAI = UTC + leap seconds (37 s since 2017) |
| TDB | differs from TT by up to about 1.7 ms, periodically |
| BJD_TDB | time at the solar system barycentre in TDB; the standard for exoplanet timing |

```python
from astropy.time import Time
t = Time("2026-11-28T00:00:00", scale="utc")
t.tt.mjd, t.tdb.jd
```

Barycentric corrections need the observatory location and the target's coordinates
(`Time.light_travel_time`).

## Photometry

- m₁ − m₂ = −2.5 log₁₀(F₁/F₂). A factor of 100 in flux is 5 magnitudes.
- AB magnitude: m_AB = −2.5 log₁₀(F_ν / 3631 Jy).
- Vega and AB zero points differ by filter, from a few hundredths to over a magnitude in the infrared.
- Flux densities: 1 Jy = 10⁻²⁶ W m⁻² Hz⁻¹ = 10⁻²³ erg s⁻¹ cm⁻² Hz⁻¹. Converting between per-Hz and per-Å needs the wavelength: F_λ = F_ν c / λ². Use `u.spectral_density(wavelength)`.

## Coordinates and frames

- ICRS is the modern standard; FK5 J2000 agrees with it to tens of milliarcseconds.
- Galactic coordinates are a rotation of ICRS. Do not compute them by hand.
- Catalog positions are at an epoch. With proper motions, positions change over years; Gaia DR3 positions are at epoch 2016.0.

## Cosmology

- Distances quoted in h⁻¹ Mpc are scaled by H₀ = 100 h km s⁻¹ Mpc⁻¹. Convert with the actual h before comparing with unscaled values.
- Luminosity distance, angular diameter distance and comoving distance differ by powers of (1 + z).
- State the cosmology (`astropy.cosmology.Planck18`, or explicit H₀ and Ω_m).
