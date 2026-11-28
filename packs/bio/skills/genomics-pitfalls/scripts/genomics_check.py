"""Check genomic interval and variant files for coordinate, naming and build problems.

    python3 genomics_check.py peaks.bed variants.vcf genes.gtf [--build hg38] [--json]

For each file (BED, VCF, GTF/GFF, plain or .gz) it reports the coordinate system,
the chromosome naming style (chr1 or 1), the genome build if a header or contig
lengths reveal it, and problems:

  bad-interval     end before start, or a zero-length GTF/GFF feature
  zero-based-gtf   a GTF/GFF start of 0 (GTF/GFF are 1-based, so 0 is invalid)
  off-the-end      a position beyond the chromosome's length in the stated build
  build-mismatch   files, or a file and --build, disagree on the genome build
  naming-mismatch  files disagree on chromosome naming, so joins silently match nothing
  bad-strand       a strand value other than +, - or .

Across files it reminds you which ones are 0-based: BED start 1000 is the same
base as VCF/GTF position 1001. Standard library only.
"""
import argparse
import gzip
import json
from pathlib import Path
import re
import sys

# Chromosome lengths that differ between builds (GRCh37/hg19 versus GRCh38/hg38).
LENGTHS = {
    "hg19": {"1": 249250621, "X": 155270560},
    "hg38": {"1": 248956422, "X": 156040895},
}
BUILD_ALIASES = {"hg19": "hg19", "grch37": "hg19", "b37": "hg19", "hs37d5": "hg19", "37": "hg19",
                 "hg38": "hg38", "grch38": "hg38", "hs38": "hg38", "38": "hg38"}


def opener(path):
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if str(path).endswith(".gz") \
        else open(path, encoding="utf-8", errors="replace")


def kind_of(path):
    name = str(path).lower().removesuffix(".gz")
    for suffix, kind in ((".bed", "bed"), (".narrowpeak", "bed"), (".broadpeak", "bed"), (".bedgraph", "bed"),
                         (".vcf", "vcf"), (".gtf", "gtf"), (".gff3", "gff"), (".gff", "gff")):
        if name.endswith(suffix):
            return kind
    return None


def bare(chrom):
    return re.sub(r"^chr", "", chrom, flags=re.I).upper().replace("MT", "M")


def build_from_text(text):
    lowered = text.lower()
    for alias in ("grch38", "hg38", "hs38", "grch37", "hg19", "hs37d5", "b37"):
        if alias in lowered:
            return BUILD_ALIASES[alias]
    return None


def build_from_lengths(lengths):
    for build, known in LENGTHS.items():
        if any(bare(c) in known and known[bare(c)] == n for c, n in lengths.items()):
            return build
    return None


def scan(path, max_lines=2_000_000):
    kind = kind_of(path)
    info = {"file": str(path), "kind": kind, "coordinates": None, "naming": set(), "build": None,
            "build_source": None, "max_position": {}, "problems": [], "records": 0}
    if kind is None:
        info["problems"].append({"rule": "unknown-format", "line": None,
                                 "message": "not recognized as BED, VCF, GTF or GFF by its extension"})
        return info
    info["coordinates"] = {"bed": "0-based start, end exclusive", "vcf": "1-based",
                           "gtf": "1-based, end inclusive", "gff": "1-based, end inclusive"}[kind]
    contig_lengths = {}

    def problem(rule, line, message):
        if sum(p["rule"] == rule for p in info["problems"]) < 5:
            info["problems"].append({"rule": rule, "line": line, "message": message})

    with opener(path) as handle:
        for number, line in enumerate(handle, 1):
            if number > max_lines:
                break
            line = line.rstrip("\n")
            if not line:
                continue
            if line.startswith("#") or line.startswith(("track", "browser")):
                if kind == "vcf" and line.startswith("##contig"):
                    m = re.search(r"ID=([^,>]+).*?length=(\d+)", line)
                    if m:
                        contig_lengths[m.group(1)] = int(m.group(2))
                if line.startswith(("##reference", "##assembly", "##genome-build", "#!genome-build")) or \
                        (line.startswith("##contig") and "assembly=" in line):
                    found = build_from_text(line)
                    if found and not info["build"]:
                        info["build"], info["build_source"] = found, "header"
                continue
            fields = line.split("\t")
            chrom = fields[0]
            info["naming"].add("chr" if chrom.lower().startswith("chr") else "bare")
            info["records"] += 1
            try:
                if kind == "bed":
                    start, end = int(fields[1]), int(fields[2])
                    if end < start:
                        problem("bad-interval", number, f"end {end} is before start {start}")
                    strand = fields[5] if len(fields) > 5 else "."
                    last = end
                elif kind == "vcf":
                    start = end = last = int(fields[1])
                    strand = "."
                else:
                    start, end = int(fields[3]), int(fields[4])
                    strand = fields[6] if len(fields) > 6 else "."
                    if start == 0:
                        problem("zero-based-gtf", number, "start 0 in a 1-based format; the file may have been written 0-based")
                    if end < start:
                        problem("bad-interval", number, f"end {end} is before start {start}")
                    last = end
            except (IndexError, ValueError):
                problem("malformed", number, "could not read chromosome and positions")
                continue
            if strand not in {"+", "-", "."}:
                problem("bad-strand", number, f"strand {strand!r} is not +, - or .")
            key = bare(chrom)
            info["max_position"][key] = max(info["max_position"].get(key, 0), last)
    if not info["build"] and contig_lengths:
        found = build_from_lengths(contig_lengths)
        if found:
            info["build"], info["build_source"] = found, "contig lengths"
    info["naming"] = sorted(info["naming"])
    return info


def check(paths, build=None):
    files = [scan(Path(p)) for p in paths]
    stated = BUILD_ALIASES.get(build.lower()) if build else None
    if build and not stated:
        raise ValueError(f"unknown build {build}; use hg19/GRCh37 or hg38/GRCh38")
    cross = []
    builds = {f["file"]: f["build"] for f in files if f["build"]}
    if stated:
        for name, found in builds.items():
            if found != stated:
                cross.append({"rule": "build-mismatch", "message": f"{name} looks like {found}, but --build is {stated}"})
    elif len(set(builds.values())) > 1:
        cross.append({"rule": "build-mismatch",
                      "message": "files disagree on the build: " + ", ".join(f"{n}: {b}" for n, b in builds.items())})
    namings = {f["file"]: f["naming"][0] for f in files if len(f["naming"]) == 1}
    if len(set(namings.values())) > 1:
        cross.append({"rule": "naming-mismatch",
                      "message": "chromosome names differ (chr1 versus 1), so joins match nothing: "
                                 + ", ".join(f"{n}: {'chr1' if s == 'chr' else '1'}" for n, s in namings.items())})
    for f in files:
        if len(f["naming"]) > 1:
            f["problems"].append({"rule": "naming-mismatch", "line": None, "message": "mixes chr1-style and 1-style names"})
        target = stated or f["build"]
        if target:
            for chrom, length in LENGTHS[target].items():
                if f["max_position"].get(chrom, 0) > length:
                    f["problems"].append({"rule": "off-the-end", "line": None,
                                          "message": f"position {f['max_position'][chrom]} on chr{chrom} is past its end in "
                                                     f"{target} ({length}); the file may be from the other build"})
    kinds = {f["kind"] for f in files}
    if "bed" in kinds and kinds & {"vcf", "gtf", "gff"}:
        cross.append({"rule": "coordinates", "message": "BED is 0-based and end-exclusive; VCF, GTF and GFF are 1-based. "
                      "BED start 1000 is the same base as position 1001. Convert explicitly before comparing."})
    return {"files": files, "cross_file": cross}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--build", help="the build the analysis assumes (hg19/GRCh37 or hg38/GRCh38)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    for path in args.files:
        if not path.is_file():
            parser.error(f"{path} is not a file")
    try:
        report = check(args.files, args.build)
    except ValueError as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for f in report["files"]:
            build = f"{f['build']} (from {f['build_source']})" if f["build"] else "not stated"
            naming = {"chr": "chr1", "bare": "1"}
            print(f"{f['file']}: {f['kind'] or 'unknown'}, {f['coordinates'] or '?'}, "
                  f"names like {'/'.join(naming[n] for n in f['naming']) or '?'}, build {build}, {f['records']} records")
            for p in f["problems"]:
                where = f" line {p['line']}" if p["line"] else ""
                print(f"  [{p['rule']}]{where} {p['message']}")
        for c in report["cross_file"]:
            print(f"[{c['rule']}] {c['message']}")
    bad = any(p["rule"] != "coordinates" for f in report["files"] for p in f["problems"]) or \
        any(c["rule"] != "coordinates" for c in report["cross_file"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
