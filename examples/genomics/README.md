# Genomics example: three files that quietly disagree

## The situation

A biologist wants to know which genetic variants fall inside regions of DNA
where a protein binds. They have three ordinary files:

- `peaks.bed`: the binding regions
- `variants.vcf`: the genetic variants
- `genes.gtf`: gene locations

Each file is small, opens fine and looks normal. The natural next step is to
overlap them: which variants sit inside which binding regions?

## What is wrong

These files describe positions on the genome, and genomics has several
conventions that differ between file types and between labs. Nothing warns
you when two files use different ones.

- **Different genome versions.** Coordinates refer to a reference genome, and
  the reference has been revised over the years: hg19 is an older version,
  hg38 a newer one. The same gene sits at different coordinates in each. Our
  variants file says, in a header line nobody reads, that it uses hg38. The
  analysis assumes hg19, so every variant would be compared with the wrong
  place.
- **Different chromosome names.** One file calls chromosome 1 `chr1`, another
  calls it `1`. To a computer these are different names, so an overlap
  between the files finds nothing at all, with no error message.
- **Counting from 0 or from 1.** Some formats number the first DNA letter 0,
  others number it 1. Mixing them shifts every position by one letter, which
  is enough to move a variant in or out of a region.
- **Simple data errors**: a region whose end comes before its start, a
  position beyond the end of the chromosome, a DNA strand written as `*`
  instead of `+` or `-`, and a gene that starts at position 0 in a format
  that counts from 1.

## What the check caught

The genomics skill's checker read all three files and reported every one of
these problems, including the genome version mismatch and the naming
mismatch. Put together, they mean:

- As they are, the files would give an empty overlap.
- Renaming the chromosomes alone would not fix that. The positions would still
  come from two genome versions and be off by one letter.

## Why it matters

An empty or wrong overlap does not look like an error. It looks like a
biological result: "none of these variants fall in binding sites." A
researcher could publish that, or drop a promising lead, because of a file
convention. The checker takes a second to run, and it is the kind of thing an
AI assistant writing the analysis will not think to check unless told to.

## Try it yourself

From the top folder of this repository:

```bash
python3 packs/bio/skills/genomics-pitfalls/scripts/genomics_check.py \
  examples/genomics/peaks.bed examples/genomics/variants.vcf examples/genomics/genes.gtf --build hg19
```

Each problem appears as one line, for example
`[naming-mismatch] chromosome names differ (chr1 versus 1), so joins match nothing`
and `[build-mismatch] examples/genomics/variants.vcf looks like hg38, but --build is hg19`.
