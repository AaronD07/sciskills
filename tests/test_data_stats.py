import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "packs/data-stats/skills"
EXAMPLE = ROOT / "examples/data-stats"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


stats = load("stats_scan", SKILLS / "stats-sanity/scripts/stats_scan.py")
nb = load("nb_check", SKILLS / "notebook-hygiene/scripts/nb_check.py")
prov = load("provenance", SKILLS / "data-provenance/scripts/provenance.py")


def rules(findings):
    return [f["rule"] for f in findings]


class StatsScanTests(unittest.TestCase):
    def test_example_findings(self):
        findings, unparsed = stats.scan(EXAMPLE)
        self.assertEqual(unparsed, [])
        self.assertEqual(rules(findings), ["multiple-tests", "fit-before-split", "ddof"])

    def test_correction_and_correct_order_are_not_flagged(self):
        source = "\n".join([
            "from statsmodels.stats.multitest import multipletests",
            "from scipy import stats",
            "def f(pairs, X, y):",
            "    ps = [stats.ttest_ind(a, b).pvalue for a, b in pairs]",
            "    multipletests(ps, method='fdr_bh')",
            "    X_train, X_test, y_train, y_test = train_test_split(X, y)",
            "    scaler = StandardScaler().fit(X_train)",
            "    return np.std(y, ddof=1)",
        ])
        self.assertEqual(stats.scan_source("x.py", source), [])

    def test_fit_on_test_and_one_finding_per_scope(self):
        source = "\n".join([
            "def f(X, y, X_test):",
            "    s = StandardScaler()",
            "    s.fit(X)",
            "    a, b, c, d = train_test_split(X, y)",
            "    StandardScaler().fit(X_test)",
        ])
        self.assertEqual(rules(stats.scan_source("x.py", source)), ["fit-before-split", "fit-on-test"])


class NotebookTests(unittest.TestCase):
    def test_example_findings(self):
        found = nb.check_notebook(EXAMPLE / "exploration.ipynb")
        self.assertEqual(sorted(rules(found)), sorted(
            ["out-of-order", "use-before-def", "absolute-path", "error-output", "no-seed"]))

    def test_clean_notebook_passes(self):
        cells = [{"cell_type": "code", "execution_count": i + 1, "metadata": {}, "outputs": [], "source": s}
                 for i, s in enumerate(["import numpy as np\nrng = np.random.default_rng(0)\n",
                                        "x = rng.normal(size=10)\nsq = [v * v for v in x]\n",
                                        "f = lambda q: q + 1\nprint(f(x.mean()))\n",
                                        "%matplotlib inline\n"])]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "clean.ipynb"
            path.write_text(json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": cells}))
            self.assertEqual(nb.check_notebook(path), [])


class ProvenanceTests(unittest.TestCase):
    def test_record_then_detect_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "data/sub").mkdir(parents=True)
            (root / "data/a.csv").write_text("1,2\n")
            (root / "data/sub/b.txt").write_text("x\n")
            record_path = root / "results/provenance.json"
            entry = prov.record([root / "data"], record_path, packages=["pip"], seed="7")
            self.assertEqual(len(entry["data"]), 2)
            self.assertEqual(entry["seed"], "7")
            self.assertTrue(prov.verify(record_path)["data_ok"])
            (root / "data/a.csv").write_text("1,3\n")
            (root / "data/sub/b.txt").unlink()
            (root / "data/sub/c.txt").write_text("new\n")
            report = prov.verify(record_path)
            self.assertFalse(report["data_ok"])
            self.assertEqual(report["changed"], ["../data/a.csv"])
            self.assertEqual(report["missing"], ["../data/sub/b.txt"])
            self.assertEqual(report["added"], ["../data/sub/c.txt"])

    def test_missing_input_is_an_error(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                prov.record([Path(temp) / "nope.csv"], Path(temp) / "p.json")


if __name__ == "__main__":
    unittest.main()
