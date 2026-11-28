---
name: chem-pitfalls
description: Catch unit, representation and convention mistakes in chemistry and materials code, such as kcal versus kJ, Hartree versus eV, per molecule versus per mole, concentration units, SMILES and stereochemistry errors, protonation and tautomer states, average versus monoisotopic masses, and temperature in Arrhenius and Boltzmann factors. Use when working with molecules (RDKit, Open Babel), quantum chemistry or molecular dynamics output, reaction kinetics, thermodynamics, or chemical datasets.
---

# Chemistry pitfalls

Use whenever chemical structures, energies or concentrations move between tools, databases or papers. Each subfield has its own default units and representations, and they mix silently.

## Workflow

1. **Record conventions for every input.** For energies, record the unit (Hartree, eV, kcal/mol, kJ/mol, cm⁻¹) and whether values are per molecule or per mole. For structures, record the format (SMILES, InChI, SDF, PDB), whether hydrogens are explicit, the protonation state and pH, and the stereochemistry. For concentrations, record M, mM, µM, mass/volume or mole fraction.
2. **Scan the code.** Run the `units-and-dimensions` scanner (`unit_scan.py`). It finds mixed energy, pressure and temperature suffixes and bare factors such as 4.184 and 273.15. Then check by hand the conversions it cannot see, using [the conventions guide](references/conventions.md).
3. **Canonicalize structures before comparing.** Parse with RDKit and check that sanitization succeeds. Compare canonical SMILES or InChIKeys, never raw strings. Decide how salts, charges and tautomers are handled (strip salts, neutralize, pick a canonical tautomer), apply that the same way to every dataset, and record it.
4. **Keep stereochemistry and protonation explicit.** Missing stereo flags merge enantiomers. Protonation depends on pH and changes charge, hydrogen bonding and properties, so state the pH or tool used to assign it.
5. **Use absolute temperature in physics.** Arrhenius rates exp(−Eₐ/RT), Boltzmann factors and the ideal gas law need kelvin. Make sure R or k_B matches the energy unit: R = 8.314 J mol⁻¹ K⁻¹ = 1.987 cal mol⁻¹ K⁻¹; k_B = 8.617×10⁻⁵ eV K⁻¹.
6. **Check with a known value.** Examples:
   - the molecular weight of caffeine (194.19 g/mol average, 194.0804 Da monoisotopic)
   - a textbook reaction enthalpy
   - water's density, about 1 g/mL at room temperature
   - kT at 298 K, 0.593 kcal/mol or 2.479 kJ/mol
7. **Report** the conventions of each input, the conversions and standardization applied, and the known-value checks.

## Guardrails

- Do not silently drop molecules that fail to parse. Count them, report them, and keep the originals.
- Do not mix computed energies from different levels of theory or basis sets in one comparison without saying so.
- Average molecular weight (for weighing) and monoisotopic mass (for mass spectrometry) are different quantities. Use the right one.
- Datasets from different sources often disagree on structure standardization. Deduplicate after standardizing, not before.

## Completion checklist

- [ ] Energy, concentration and structure conventions recorded for every input
- [ ] `unit_scan.py` run; conversions checked by hand
- [ ] Structures canonicalized with one recorded standardization
- [ ] Stereo and protonation states explicit
- [ ] Temperatures in kelvin; R or k_B matches the energy units
- [ ] Known-value check passed
