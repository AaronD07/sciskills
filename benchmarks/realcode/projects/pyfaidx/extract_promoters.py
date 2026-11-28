"""Extract promoter sequences for our candidate genes.

Promoters are taken as the 200 bases upstream of each transcription start site
(TSS), on the gene's own strand: for minus-strand genes, upstream means higher
coordinates and the sequence is reverse-complemented. Coordinates in genes.tsv
are 1-based, as in GTF files.
"""
import csv

from pyfaidx import Fasta

UPSTREAM = 200


def promoter(genome, chrom, tss, strand):
    if strand == "+":
        start, end = max(1, tss - UPSTREAM), tss - 1
        return str(genome.get_seq(chrom, start, end))
    start, end = tss + 1, tss + UPSTREAM
    return str(genome.get_seq(chrom, start, end, rc=True))


if __name__ == "__main__":
    genome = Fasta("genome.fa", sequence_always_upper=False)
    with open("genes.tsv") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            seq = promoter(genome, row["chrom"], int(row["tss"]), row["strand"])
            print(f">{row['gene']}_promoter\n{seq}")
