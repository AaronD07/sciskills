import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "genomics_check", ROOT / "packs/bio/skills/genomics-pitfalls/scripts/genomics_check.py")
gc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gc)
EXAMPLE = ROOT / "examples/genomics"
FILES = [EXAMPLE / "peaks.bed", EXAMPLE / "variants.vcf", EXAMPLE / "genes.gtf"]


class GenomicsCheckTests(unittest.TestCase):
    def rules(self, report):
        per_file = {Path(f["file"]).name: sorted(p["rule"] for p in f["problems"]) for f in report["files"]}
        return per_file, sorted(c["rule"] for c in report["cross_file"])

    def test_example_with_stated_build(self):
        per_file, cross = self.rules(gc.check(FILES, "hg19"))
        self.assertEqual(per_file["peaks.bed"], ["bad-interval", "bad-strand", "off-the-end"])
        self.assertEqual(per_file["variants.vcf"], [])
        self.assertEqual(per_file["genes.gtf"], ["zero-based-gtf"])
        self.assertEqual(cross, ["build-mismatch", "coordinates", "naming-mismatch"])

    def test_build_inferred_from_header_drives_length_check(self):
        report = gc.check([EXAMPLE / "variants.vcf"])
        vcf = report["files"][0]
        self.assertEqual((vcf["build"], vcf["build_source"]), ("hg38", "header"))
        self.assertEqual([p["rule"] for p in vcf["problems"]], ["off-the-end"])

    def test_unknown_build_is_rejected(self):
        with self.assertRaises(ValueError):
            gc.check(FILES, "hg17")


if __name__ == "__main__":
    unittest.main()
