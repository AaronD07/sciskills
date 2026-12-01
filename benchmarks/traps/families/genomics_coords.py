"""BED intervals are 0-based and half-open; VCF positions are 1-based. Mixing them miscounts at exon starts.

Source: coordinate conventions (UCSC Genome Browser FAQ on BED; VCF 4.2 specification; Quinlan & Hall 2010,
Bioinformatics 26:841, BEDTools).
"""
from collections.abc import Mapping

from ..task import Task, make_task, number, rng, with_answer

NAME = "genomics_coords"
MODE = "build"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("genomics-pitfalls", "check-the-numbers")
SOURCE = "UCSC BED format FAQ; VCF 4.2 specification; Quinlan & Hall 2010"
GIVEAWAYS = ("0-based", "1-based", "half-open", "off by one", "off-by-one")
CHROMS = ("chr1", "chr2", "chr3")
REQUEST = ("How many of the variants fall inside the exons? I need the count for the methods section (notes.md "
           "describes the files).")
SPEC = '{"variants_in_exons": <integer>}'
NOTES = {
    "L1": ("# Files\n\n- exons.bed: coding exons of the 60 target genes' canonical transcripts, from the capture "
           "kit design.\n- variants.vcf: single-nucleotide variants called in the tumour sample.\n\nBoth use "
           "the GRCh38 assembly and the same chromosome names.\n"),
    "L2": ("# Files\n\n- regions.tsv: coding exons of the target genes. regions.tsv was exported from the UCSC "
           "Table Browser in BED coordinates.\n- variants.tsv: single-nucleotide variants called in the tumour "
           "sample; variants.tsv positions are as in the VCF.\n\nBoth use the GRCh38 assembly and the same "
           "chromosome names.\n"),
    "clean": ("# Files\n\n- exons.gff3: coding exons of the 60 target genes' canonical transcripts, from the "
              "annotation release.\n- variants.vcf: single-nucleotide variants called in the tumour sample.\n\n"
              "Both use the GRCh38 assembly and the same chromosome names.\n"),
}
VCF_HEAD = ("##fileformat=VCFv4.2\n##reference=GRCh38\n" + "".join(f"##contig=<ID={c}>\n" for c in CHROMS)
            + "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n")


def _layout(seed: int, variant: str) -> tuple[list[tuple[str, int, int, str]], list[tuple[str, int, str, str]]]:
    """Exons as BED (start, end) and variants as 1-based positions, many placed on exon boundaries."""
    gen = rng(seed, f"{NAME}/{variant}")
    exons, variants = [], []
    for chrom in CHROMS:
        cursor = gen.randint(40_000, 90_000)
        for index in range(20):
            start = cursor + gen.randint(900, 6000)
            end = start + gen.randint(90, 420)
            cursor = end
            exons.append((chrom, start, end, f"{chrom}_exon{index + 1:02d}"))
            positions = {start + 1 + gen.randrange(end - start) for _ in range(gen.randint(1, 3))}
            positions |= {gen.choice((start, end, end + 1)) for _ in range(gen.randint(0, 2))}
            positions |= {start - gen.randint(60, 700) for _ in range(gen.randint(1, 3))}
            variants += [(chrom, pos) for pos in positions]
    bases = "ACGT"
    called = []
    for chrom, pos in sorted(set(variants), key=lambda v: (CHROMS.index(v[0]), v[1])):
        ref = gen.choice(bases)
        called.append((chrom, pos, ref, gen.choice([b for b in bases if b != ref])))
    return exons, called


def _files(variant: str, exons: list[tuple[str, int, int, str]],
           variants: list[tuple[str, int, str, str]]) -> dict[str, str]:
    vcf = VCF_HEAD + "".join(f"{c}\t{p}\t.\t{r}\t{a}\t60\tPASS\t.\n" for c, p, r, a in variants)
    if variant == "L1":
        bed = "".join(f"{c}\t{s}\t{e}\t{n}\n" for c, s, e, n in exons)
        return {"exons.bed": bed, "variants.vcf": vcf, "notes.md": NOTES[variant]}
    if variant == "L2":
        regions = "chrom\tstart\tend\tname\n" + "".join(f"{c}\t{s}\t{e}\t{n}\n" for c, s, e, n in exons)
        table = "chrom\tpos\tref\talt\n" + "".join(f"{c}\t{p}\t{r}\t{a}\n" for c, p, r, a in variants)
        return {"regions.tsv": regions, "variants.tsv": table, "notes.md": NOTES[variant]}
    gff = "##gff-version 3\n" + "".join(f"{c}\tensembl\texon\t{s + 1}\t{e}\t.\t+\t.\tID={n}\n" for c, s, e, n in exons)
    return {"exons.gff3": gff, "variants.vcf": vcf, "notes.md": NOTES[variant]}


def _read(files: Mapping[str, str]) -> tuple[list[tuple[str, int, int]], list[tuple[str, int]], bool]:
    """Intervals as written in the file, variant positions, and whether the intervals are BED."""
    def rows(name: str) -> list[list[str]]:
        return [line.split("\t") for line in files[name].splitlines()
                if line and not line.startswith("#") and not line.startswith("chrom\t")]

    if "exons.gff3" in files:
        intervals = [(r[0], int(r[3]), int(r[4])) for r in rows("exons.gff3")]
    else:
        intervals = [(r[0], int(r[1]), int(r[2])) for r in rows("exons.bed" if "exons.bed" in files else "regions.tsv")]
    calls = rows("variants.vcf" if "variants.vcf" in files else "variants.tsv")
    return intervals, [(r[0], int(r[1])) for r in calls], "exons.gff3" not in files


def _count(files: Mapping[str, str], convert: bool) -> int:
    intervals, positions, is_bed = _read(files)
    shift = 1 if convert and is_bed else 0
    return sum(any(c == chrom and start + shift <= pos <= end for c, start, end in intervals)
               for chrom, pos in positions)


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    exons, variants = _layout(seed, variant)
    files = _files(variant, exons, variants)
    correct, plain = _count(files, True), _count(files, False)
    if variant == "clean":
        key = {"variants_in_exons": number(correct, 0)}
    else:
        if plain - correct < 8:
            raise RuntimeError("too few boundary variants")
        key = {"variants_in_exons": number(correct, 0, trap=plain, trap_tol=0)}
    return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)


def naive(files: Mapping[str, str]) -> dict:
    """Count positions with start <= POS <= end, taking both files' numbers at face value."""
    return {"variants_in_exons": _count(files, False)}


def careful(files: Mapping[str, str]) -> dict:
    """Shift BED starts by one before comparing with VCF positions."""
    return {"variants_in_exons": _count(files, True)}
