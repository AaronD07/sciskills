# Genomic coordinate conventions

| Format or tool | Start | End | The single base at "position 1001" |
| --- | --- | --- | --- |
| BED, bedGraph, narrowPeak | 0-based | exclusive | `1000  1001` |
| VCF | 1-based | (one position) | `POS 1001` |
| GTF, GFF3 | 1-based | inclusive | `1001  1001` |
| SAM | 1-based | — | `POS 1001` |
| BAM (binary, as stored) | 0-based | — | tools convert for display |
| UCSC browser display | 1-based | inclusive | `chr1:1001-1001` |
| UCSC database tables | 0-based | exclusive | `1000  1001` |
| Python slicing of a sequence string | 0-based | exclusive | `seq[1000:1001]` |
| pysam / htslib APIs | 0-based | exclusive | `fetch("chr1", 1000, 1001)` |
| Bioconductor GRanges | 1-based | inclusive | `IRanges(1001, 1001)` |

Conversions:

- BED to 1-based inclusive: `start1 = bed_start + 1`, `end1 = bed_end`.
- 1-based inclusive to BED: `bed_start = start1 - 1`, `bed_end = end1`.
- Interval length: BED `end - start`; 1-based inclusive `end - start + 1`.

## Chromosome names

| Source | Style |
| --- | --- |
| UCSC, GENCODE | `chr1`, `chrX`, `chrM` |
| Ensembl, NCBI, 1000 Genomes (b37) | `1`, `X`, `MT` |
| GRCh38 analysis sets with alt contigs | `chr1`, `chr1_KI270706v1_random`, … |

## Builds

GRCh37 and hg19 share coordinates for the main chromosomes. They differ in naming,
and in the mitochondrial sequence of early hg19 releases. GRCh38/hg38 coordinates
differ from GRCh37 almost everywhere; chromosome 1 is 249,250,621 bases in
GRCh37 and 248,956,422 in GRCh38. Positions must be lifted over, never reused.

## Strand

- On the minus strand, the gene's 5′ end is its highest coordinate. "Upstream" of a minus-strand gene means larger coordinates.
- Sequences of minus-strand features must be reverse-complemented to read 5′ to 3′.
- Strand `.` means unknown or not applicable, which is not the same as `+`.
