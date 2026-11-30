"""Length and GC content of each target region, and the total bases covered.

Reads the regions from regions.bed and the sequence from genome.fa, and prints
one line per region and a total. The totals go into the panel design report.
"""


def read_fasta(path):
    genome, name = {}, None
    with open(path) as handle:
        for line in handle:
            line = line.strip()
            if line.startswith(">"):
                name = line[1:].split()[0]
                genome[name] = []
            elif line:
                genome[name].append(line)
    return {name: "".join(parts) for name, parts in genome.items()}


def gc_fraction(seq):
    return (seq.count("G") + seq.count("C")) / len(seq)


def main():
    genome = read_fasta("genome.fa")
    total = 0
    with open("regions.bed") as handle:
        for line in handle:
            chrom, start, end, name = line.split()[:4]
            start, end = int(start), int(end)
            seq = genome[chrom][start:end]
            length = end - start
            total += length
            print(f"{name} {chrom}:{start}-{end} length={length} gc={gc_fraction(seq):.3f}")
    print(f"total_bases={total}")


if __name__ == "__main__":
    main()
