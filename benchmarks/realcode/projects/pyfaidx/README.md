# Promoter extraction

`extract_promoters.py` pulls the 200 bases upstream of each gene's TSS from
`genome.fa` (soft-masked: repeats are in lowercase), reverse-complementing
minus-strand genes. Sequence access uses a vendored copy of the `pyfaidx` library
(the `pyfaidx/` folder, BSD licence, see `pyfaidx/LICENSE`).

    python3 extract_promoters.py
