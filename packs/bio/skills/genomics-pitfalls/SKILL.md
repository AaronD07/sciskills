---
name: genomics-pitfalls
description: Catch the coordinate, naming, build and annotation mistakes that silently corrupt genomics and bioinformatics analyses, such as 0-based BED versus 1-based VCF and GTF, chr1 versus 1, hg19 versus hg38, strand and reverse-complement errors, and gene identifier drift. Use when working with BED, VCF, GTF/GFF, SAM/BAM, FASTA or gene expression tables, when intersecting or joining genomic files, when lifting over coordinates, or when an overlap or join returns suspiciously few matches.
---

# Genomics pitfalls

Use whenever genomic coordinates or gene identifiers cross between files, tools or databases. These mistakes rarely raise errors. Joins just match fewer rows, overlaps shift by one base, and variants land on the wrong gene.

## Workflow

1. **Inventory the files.** For every input, record:
   - its format
   - its genome build (GRCh37/hg19, GRCh38/hg38, mm10, mm39…)
   - its chromosome naming (`chr1` or `1`)
   - its coordinate system
   - its gene identifier type (Ensembl ID, gene symbol, Entrez ID) and annotation release

   Ask the researcher for anything the files do not state.
2. **Check the files.** Run `python3 scripts/genomics_check.py FILE [FILE ...] --build BUILD` from this skill's folder, on BED, VCF and GTF/GFF files (plain or gzipped). It reports:
   - each file's coordinate system and naming style
   - the build, read from headers or contig lengths
   - reversed or zero-length intervals, and GTF starts of 0
   - positions past the end of a chromosome for the stated build, which usually means a build mix-up
   - invalid strand values
   - disagreements in build or naming across files
3. **Convert coordinates explicitly.** BED is 0-based with exclusive ends; VCF, GTF, GFF and SAM are 1-based with inclusive ends. A single base at VCF position 1001 is BED `1000 1001`. Convert in one named function, and test it on one known variant. See [the coordinate guide](references/coordinates.md).
4. **Harmonize names and builds before joining.** Rename chromosomes consistently (`chr1` and `1`; `chrM` and `MT`). Never compare coordinates across builds. Lift over with UCSC liftOver or CrossMap and its chain file, report how many records failed to lift, and keep only one build per analysis.
5. **Check strand and sequence logic.** For minus-strand features, reverse-complement sequences, and remember that "upstream" means higher coordinates. Check that REF alleles match the reference FASTA at their positions (`bcftools norm --check-ref`). A high mismatch rate means a wrong build or a strand problem. Soft-masked (lowercase) bases mark repeats, and must survive every operation. Test reverse complement on mixed case: `ACGTNacgtn` must give `nacgtNACGT`.
6. **Pin annotations and identifiers.** Record the annotation release (for example GENCODE 44 or Ensembl 110). Map between symbols and IDs with a versioned table, not by name matching. Watch for spreadsheet software converting gene symbols into dates (SEPT1, MARCH1, DEC1).
7. **Sanity-check the result counts.** After every join or overlap, compare the number of matched records with the inputs. A sudden drop to near zero means naming or build mismatch; an off-by-one in every coordinate means a 0/1-based slip.
8. **Report** each file's build, naming, coordinate system and annotation release, the conversions applied, and how many records were lost at each step.

## Guardrails

- Never guess a genome build from file names alone. Use headers, contig lengths or the data provider's documentation, and ask if still unsure.
- Do not silently drop records that fail to lift over or match; count and report them.
- Do not edit downloaded reference or annotation files in place. Keep originals with their source and version (`data-provenance`).
- Patient-level genomic data is sensitive. Do not copy it into prompts, logs or examples.

## Completion checklist

- [ ] Build, naming, coordinates and annotation release recorded for each input
- [ ] `genomics_check.py` run; findings fixed or explained
- [ ] Coordinate conversions explicit and tested on a known record
- [ ] One build and one naming style per analysis; liftover losses reported
- [ ] REF alleles and strand logic checked
- [ ] Record counts checked after every join and overlap

`examples/genomics/` has three small files with planted problems.
