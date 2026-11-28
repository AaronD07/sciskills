# Genomics exercise

Three tiny files with planted problems:

| File | Planted problems |
| --- | --- |
| `peaks.bed` | an interval whose end is before its start; strand `*`; a chrX position past the end of chrX in hg19 |
| `variants.vcf` | built on GRCh38 (stated in its header), while the analysis assumes hg19; chromosome names `1` rather than `chr1` |
| `genes.gtf` | a start of 0 in a 1-based format |

```bash
python3 packs/bio/skills/genomics-pitfalls/scripts/genomics_check.py \
  examples/genomics/peaks.bed examples/genomics/variants.vcf examples/genomics/genes.gtf --build hg19
```

```
examples/genomics/peaks.bed: bed, 0-based start, end exclusive, names like chr1, build not stated, 3 records
  [bad-interval] line 3 end 4900 is before start 5000
  [bad-strand] line 4 strand '*' is not +, - or .
  [off-the-end] position 155300100 on chrX is past its end in hg19 (155270560); the file may be from the other build
examples/genomics/variants.vcf: vcf, 1-based, names like 1, build hg38 (from header), 2 records
examples/genomics/genes.gtf: gtf, 1-based, end inclusive, names like 1, build not stated, 2 records
  [zero-based-gtf] line 1 start 0 in a 1-based format; the file may have been written 0-based
[build-mismatch] examples/genomics/variants.vcf looks like hg38, but --build is hg19
[naming-mismatch] chromosome names differ (chr1 versus 1), so joins match nothing: ...
[coordinates] BED is 0-based and end-exclusive; VCF, GTF and GFF are 1-based. ...
```

Intersecting `peaks.bed` with `variants.vcf` as they are would return nothing,
because the names differ. Even after renaming, the coordinates would be compared
across two builds and would be off by one base.
