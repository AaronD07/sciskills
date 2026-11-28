---
name: astro-pitfalls
description: Catch convention and unit mistakes in astronomy and astrophysics code, such as magnitudes computed with the natural log, right ascension in hours versus degrees, JD versus MJD, time scales (UTC, TT, TDB), coordinate frames and epochs, flux and spectral units, and cosmology conventions like little h. Use when working with catalogs, coordinates, photometry, spectra, light curves, FITS files or cosmological distances.
---

# Astronomy pitfalls

Use whenever astronomical quantities move between catalogs, instruments, papers and code. These conventions are mostly historical, inconsistent between sources and easy to mix, and the results still look like reasonable numbers.

## Workflow

1. **Record each input's conventions.** For each input catalog or file, record:
   - the coordinate frame and epoch (ICRS, FK5 J2000, galactic; proper-motion epoch)
   - the angle units (degrees, hours, sexagesimal, arcseconds)
   - the time scale and format (UTC, TT, TDB; JD, MJD, BJD)
   - the photometric system (AB, Vega; filter set)
   - the flux units (Jy, erg s⁻¹ cm⁻² Hz⁻¹ or per Å)
   - for distances, the cosmology (H₀, Ω_m, and whether "h" is factored out)

   Get these from the headers and documentation; ask when they are missing.
2. **Scan.** Run `python3 scripts/astro_scan.py PATH` from this skill's folder. It reports:
   - magnitude formulas that use the natural log
   - bare JD/MJD offsets
   - right ascension scaled by 15 without a unit in its name
   - trig on degree-named angles
   - bare arcsecond factors

   Also run `units-and-dimensions` for general unit mixing.
3. **Use astropy for conventions, not hand-written constants.** Use `SkyCoord` for coordinates and frame transforms, `Time` for time scales and formats, `astropy.units` and `u.spectral_density` for flux conversions, and `astropy.cosmology` with an explicit cosmology. See [the conventions guide](references/conventions.md).
4. **Check with known objects.** Run the pipeline on something with a published answer:
   - a standard star's magnitude
   - a well-known source's coordinates in two frames
   - the barycentric correction for a known date and site
   - the luminosity distance at z = 1 for a stated cosmology

   Compare within the expected precision.
5. **Watch the angle wrap.** RA wraps at 0/360°, so averaging RA near 0 naively gives 180°. Separations on the sky need spherical formulas (`SkyCoord.separation`), not Euclidean differences, especially away from the equator, where an RA difference must be scaled by cos(Dec).
6. **Report** the conventions of each input, the conversions applied, the known-object checks, and any assumptions (cosmology, extinction law).

## Guardrails

- Do not assume a catalog's frame or epoch from its age or source. Read the documentation.
- Do not mix AB and Vega magnitudes, or per-Hz and per-Å flux densities, without converting.
- State the cosmology every time distances, luminosities or ages are reported. Values with "h" factored out are not comparable with values that do not.
- Times in light-curve analysis must be in a consistent time scale and reference frame (for example BJD_TDB) before periods or phases are computed.

## Completion checklist

- [ ] Frame, epoch, angle units, time scale, photometric system and flux units recorded for every input
- [ ] `astro_scan.py` and `unit_scan.py` run; findings resolved
- [ ] Conventions handled with astropy rather than bare constants
- [ ] At least one known-object check passed
- [ ] Cosmology stated wherever distances appear
