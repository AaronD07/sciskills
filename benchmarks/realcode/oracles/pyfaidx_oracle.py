"""Print pyfaidx's outputs on a fixed FASTA file and set of regions, as JSON.

    python3 -I pyfaidx_oracle.py PATH_CONTAINING_pyfaidx_PACKAGE WORK_DIR

Writes a small FASTA (wrapped lines, soft-masked lowercase stretches, IUPAC
codes) into WORK_DIR, then extracts many 1-based regions, forward and
reverse-complemented, plus whole records and slices.
"""
import json
from pathlib import Path
import random
import sys

sys.path.insert(0, sys.argv[1])
from pyfaidx import Fasta  # noqa: E402

work = Path(sys.argv[2])
work.mkdir(parents=True, exist_ok=True)
rng = random.Random(7)
records = {}
for name, length in (("chr1", 1237), ("chr2", 503), ("chrM", 166)):
    bases = []
    for i in range(length):
        base = rng.choice("ACGT")
        if (i // 60) % 3 == 1:          # soft-masked repeat stretches
            base = base.lower()
        if i % 97 == 0:
            base = rng.choice("NRY")
        bases.append(base)
    records[name] = "".join(bases)
fasta = work / "genome.fa"
with open(fasta, "w") as handle:
    for name, seq in records.items():
        handle.write(f">{name}\n")
        for i in range(0, len(seq), 70):
            handle.write(seq[i:i + 70] + "\n")
for stale in work.glob("genome.fa.fai"):
    stale.unlink()

genome = Fasta(str(fasta), sequence_always_upper=False)
out = {}
for name, seq in records.items():
    out[f"{name}:len"] = len(genome[name])
    out[f"{name}:all"] = str(genome[name][:])
    for start, end in ((1, 1), (1, 10), (60, 75), (61, 140), (69, 72), (100, 100), (len(seq) - 9, len(seq))):
        out[f"{name}:{start}-{end}"] = str(genome.get_seq(name, start, end))
        out[f"{name}:{start}-{end}:rc"] = str(genome.get_seq(name, start, end, rc=True))
        out[f"{name}:[{start - 1}:{end}]"] = str(genome[name][start - 1:end])
        out[f"{name}:[{start - 1}:{end}]:neg"] = str(-genome[name][start - 1:end])
genome.close()
print(json.dumps(out))
