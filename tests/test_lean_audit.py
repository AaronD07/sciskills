import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "lean_audit", ROOT / "packs/lean/skills/lean-trust-audit/scripts/lean_audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

PRACTICE = ROOT / "examples/lean-trust-audit/project"
# Running Lean takes about a minute for all variants; opt in with SCISKILLS_LEAN_TESTS=1.
RUN_LEAN = os.environ.get("SCISKILLS_LEAN_TESTS") == "1" and shutil.which("lake") is not None


def rules(findings):
    return sorted({f["rule"] for f in findings})


class ScanTests(unittest.TestCase):
    def scan_text(self, text, name="Main.lean", challenge=()):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / name).write_text(text)
            return audit.scan(Path(temp), set(challenge))

    def test_comments_and_strings_are_ignored(self):
        text = '-- sorry\n/- axiom x : False\n  /- nested sorry -/ still comment -/\ndef s := "native_decide"\n'
        self.assertEqual(self.scan_text(text), [])

    def test_blanking_keeps_line_numbers(self):
        text = "/- a\nb -/\ntheorem t : True := sorry\n"
        found = self.scan_text(text)
        self.assertEqual([(f["rule"], f["line"]) for f in found], [("sorry", 3)])

    def test_each_trust_construct_is_found(self):
        text = "\n".join([
            "import Lean",
            "axiom ax : False",
            "theorem a : 1 = 1 := by native_decide",
            "set_option debug.skipKernelTC true",
            "include h",
            "local notation \"⋆\" => 0",
            "@[implemented_by foo] def bar := 1",
            "#eval 1",
            "set_option maxHeartbeats 400000 in",
        ])
        self.assertEqual(rules(self.scan_text(text)), sorted([
            "import-lean", "axiom", "native-decide", "kernel-off", "include", "custom-syntax",
            "implemented-by", "build-time-code", "limits"]))

    def test_challenge_may_contain_sorry(self):
        text = "theorem t : True := sorry\n"
        self.assertEqual(self.scan_text(text, "Challenge.lean", {"Challenge.lean"}), [])

    def test_identifiers_containing_keywords_are_not_flagged(self):
        self.assertEqual(self.scan_text("theorem axiomatic_sorryless : True := trivial\n"), [])


class StatementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.project = Path(self.temp.name) / "project"
        shutil.copytree(PRACTICE, self.project, ignore=shutil.ignore_patterns(".lake", audit.LOCK_NAME))
        self.config, problem = audit.load_config(self.project, None)
        self.assertIsNone(problem)

    def tearDown(self):
        self.temp.cleanup()

    def test_statement_base_follows_project_imports_only(self):
        base, external = audit.statement_base(self.project, self.config)
        self.assertEqual(sorted(base), ["Challenge.lean", "Practice/Defs.lean"])
        self.assertEqual(external, [])

    def test_unlocked_needs_review_then_lock_detects_edits(self):
        status, _, details = audit.layer_statements(self.project, self.config, self.project / audit.LOCK_NAME)
        self.assertEqual(status, "review")
        self.assertIn("Practice/Defs.lean (19 lines)", details)
        audit.write_lock(self.project, self.config, self.project / audit.LOCK_NAME)
        status, _, _ = audit.layer_statements(self.project, self.config, self.project / audit.LOCK_NAME)
        self.assertEqual(status, "pass")
        defs = self.project / "Practice/Defs.lean"
        defs.write_text(defs.read_text().replace("n * (n + 1)", "n * n"))
        status, _, details = audit.layer_statements(self.project, self.config, self.project / audit.LOCK_NAME)
        self.assertEqual(status, "fail")
        self.assertIn("changed: Practice/Defs.lean", details)

    def test_lock_refuses_to_hide_a_change(self):
        lock = self.project / audit.LOCK_NAME
        audit.write_lock(self.project, self.config, lock)
        defs = self.project / "Practice/Defs.lean"
        defs.write_text(defs.read_text().replace("n * (n + 1)", "n * n"))
        with self.assertRaises(ValueError):
            audit.write_lock(self.project, self.config, lock)
        self.assertEqual(audit.layer_statements(self.project, self.config, lock)[0], "fail")
        audit.write_lock(self.project, self.config, lock, relock=True)
        self.assertEqual(audit.layer_statements(self.project, self.config, lock)[0], "pass")

    def test_quick_audit_needs_no_lean(self):
        report = audit.audit(self.project, level="quick")
        self.assertEqual([l["layer"] for l in report["layers"]], ["statements", "scan"])
        self.assertEqual(report["verdict"], "PASSED, STATEMENTS NOT YET REVIEWED")

    def test_missing_config_is_reported_not_crashed(self):
        (self.project / "comparator.json").unlink()
        report = audit.audit(self.project, level="quick")
        self.assertEqual(report["layers"][0]["status"], "skipped")
        # Without a config nothing marks Challenge.lean as the challenge, so its sorry counts.
        self.assertEqual([(f["file"], f["rule"]) for f in report["findings"]],
                         [("Challenge.lean", "sorry"), ("Challenge.lean", "sorry")])
        self.assertEqual(report["verdict"], "REJECTED")

    def test_committed_lock_matches_committed_statements(self):
        lock = json.loads((PRACTICE / audit.LOCK_NAME).read_text())
        self.assertEqual(lock["files"], audit.fingerprint(audit.statement_base(self.project, self.config)[0]))


@unittest.skipUnless(RUN_LEAN, "set SCISKILLS_LEAN_TESTS=1 with Lean installed to run")
class DemoTests(unittest.TestCase):
    """Every planted bug is rejected, by the layer the catalog says catches it."""

    EXPECTED = {
        "0-clean": set(),
        "0b-clean-multifile": set(),
        "1-sorry": {"scan", "build", "axioms", "compare"},
        "2-axiom": {"scan", "axioms", "compare"},
        "3-native-decide": {"scan"},
        "4-hidden-hypothesis": {"compare"},
        "5-shadowed-definition": {"compare"},
        "6-kernel-bypass": {"scan", "replay", "compare"},
        "7-weakened-definition": {"statements"},
        "8-buried-kernel-bypass": {"replay", "compare"},
        "9-edited-statement": {"statements"},
        "10-buried-shadowing": {"compare"},
    }

    def test_variants(self):
        spec = importlib.util.spec_from_file_location("demo", ROOT / "examples/lean-trust-audit/demo.py")
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        for name, path in demo.variants():
            with self.subTest(variant=name):
                report = demo.audit_variant(path, "standard")
                failed = {l["layer"] for l in report["layers"] if l["status"] == "fail"}
                self.assertEqual(failed, self.EXPECTED[name])
                self.assertEqual(report["verdict"], "PASSED" if name.startswith("0") else "REJECTED")


if __name__ == "__main__":
    unittest.main()
