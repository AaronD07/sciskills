# Chemistry conventions

## Energy

| From | To | Multiply by |
| --- | --- | --- |
| Hartree | eV | 27.2114 |
| Hartree | kcal/mol | 627.509 |
| Hartree | kJ/mol | 2625.50 |
| eV | kJ/mol | 96.485 |
| eV | kcal/mol | 23.0605 |
| kcal | kJ | 4.184 |
| cm⁻¹ | kJ/mol | 0.0119627 |
| kJ/mol | J per molecule | 1000 / 6.02214×10²³ |

kT at 298.15 K is 0.5925 kcal/mol, 2.479 kJ/mol or 0.02569 eV.

## Gas constant and Boltzmann constant

| Constant | Value |
| --- | --- |
| R | 8.314 J mol⁻¹ K⁻¹ = 1.987 cal mol⁻¹ K⁻¹ = 0.08206 L atm mol⁻¹ K⁻¹ |
| k_B | 1.380649×10⁻²³ J K⁻¹ = 8.617×10⁻⁵ eV K⁻¹ |

Using R with energies per molecule, or k_B with energies per mole, is wrong by Avogadro's number.

## Concentration

- 1 M = 1 mol/L; 1 mM = 10⁻³ M; 1 µM = 10⁻⁶ M; 1 nM = 10⁻⁹ M.
- Mass concentration (mg/mL) to molar: divide by the molar mass (g/mol). 1 mg/mL of a 50 kDa protein is 20 µM.
- "%" may mean w/v, w/w or v/v; say which.
- pH = −log₁₀[H⁺]; base 10, not natural log.

## Structures

- SMILES is not unique: `OCC` and `CCO` are both ethanol. Compare canonical SMILES from one toolkit version, or InChIKeys.
- Aromaticity models differ between toolkits; round-tripping through two tools can change a molecule's representation.
- Implicit hydrogens, formal charges and explicit stereo (`@`, `@@`, `/`, `\`) must survive every conversion step. Check a few by eye.
- Salts and solvents in SMILES appear as `.`-separated fragments; strip them only by a rule you record.

## Masses

- Average molecular weight uses natural isotope abundances (for weighing out a compound).
- Monoisotopic mass uses the most abundant isotope of each element (for mass spectrometry).
- Caffeine (C₈H₁₀N₄O₂): 194.19 g/mol average, 194.0804 Da monoisotopic.
