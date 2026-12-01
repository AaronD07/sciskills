"""Write genome.fa and regions.bed for the false-alarm case (seeded, so the files never change)."""
import random

rng = random.Random(5)
with open("genome.fa", "w") as out:
    for name, size in (("chr1", 1200), ("chr2", 900)):
        seq = "".join(rng.choice("ACGT") for _ in range(size))
        out.write(f">{name}\n")
        for i in range(0, size, 60):
            out.write(seq[i:i + 60] + "\n")
regions = [("chr1", 0, 150, "exon1"), ("chr1", 300, 420, "exon2"), ("chr1", 700, 1000, "exon3"),
           ("chr2", 50, 125, "exon4"), ("chr2", 400, 640, "exon5"), ("chr2", 800, 900, "exon6")]
with open("regions.bed", "w") as out:
    for chrom, start, end, name in regions:
        out.write(f"{chrom}\t{start}\t{end}\t{name}\n")
