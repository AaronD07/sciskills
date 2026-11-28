import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "packs/lean/hooks"
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("install", ROOT / "scripts/install.py")
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)


def run_hook(script, event):
    done = subprocess.run([sys.executable, str(script)], input=json.dumps(event), capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


class ScanHookTests(unittest.TestCase):
    def test_flags_sorry_in_solution_but_not_in_challenge(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "lakefile.toml").write_text('name = "p"\n')
            (root / "comparator.json").write_text(json.dumps({"challenge_module": "Challenge", "solution_module": "Main",
                                                               "theorem_names": ["t"], "permitted_axioms": []}))
            (root / "Challenge.lean").write_text("theorem t : True := sorry\n")
            (root / "Main.lean").write_text("-- sorry in a comment is fine\ntheorem t : True := by\n  sorry\n")
            code, _, err = run_hook(HOOKS / "lean_scan_hook.py", {"tool_input": {"file_path": str(root / "Main.lean")}})
            self.assertEqual(code, 2)
            self.assertIn("Main.lean:3 [sorry]", err)
            code, _, _ = run_hook(HOOKS / "lean_scan_hook.py", {"tool_input": {"file_path": str(root / "Challenge.lean")}})
            self.assertEqual(code, 0)
            code, _, _ = run_hook(HOOKS / "lean_scan_hook.py", {"tool_input": {"file_path": str(root / "notes.md")}})
            self.assertEqual(code, 0)


class ProofClaimHookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "comparator.json").write_text("{}")
        (self.root / "Main.lean").write_text("theorem t : True := trivial\n")
        self.transcript = self.root / "transcript.jsonl"

    def tearDown(self):
        self.temp.cleanup()

    def say(self, text, stop_hook_active=False):
        lines = [{"type": "user", "message": {"role": "user", "content": "check it"}},
                 {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}]
        self.transcript.write_text("\n".join(json.dumps(l) for l in lines) + "\n")
        _, out, _ = run_hook(HOOKS / "proof_claim_hook.py", {"cwd": str(self.root), "transcript_path": str(self.transcript),
                                                              "stop_hook_active": stop_hook_active})
        return json.loads(out) if out.strip() else None

    def write_report(self, verdict="PASSED", level="standard", when=None):
        path = self.root / ".lake/sciskills/last-audit.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"verdict": verdict, "level": level, "finished_at": when or time.time() + 5}))

    def test_claim_without_audit_is_blocked(self):
        decision = self.say("Done: the proof is verified and both theorems are proved.")
        self.assertEqual(decision["decision"], "block")
        self.assertIn("no lean_audit.py report", decision["reason"])

    def test_passing_fresh_audit_allows_claim(self):
        self.write_report()
        self.assertIsNone(self.say("The proof is verified."))

    def test_stale_failed_or_quick_audit_blocks(self):
        self.write_report(when=1.0)
        self.assertIn("changed after", self.say("It is proved.")["reason"])
        self.write_report(verdict="REJECTED")
        self.assertIn("REJECTED", self.say("It is proved.")["reason"])
        self.write_report(level="quick")
        self.assertIn("quick", self.say("It is proved.")["reason"])

    def test_negated_or_no_claim_and_loop_guard(self):
        self.assertIsNone(self.say("The proof is not verified yet; the comparator rejected it."))
        self.assertIsNone(self.say("I added a lemma about sumTo."))
        self.assertIsNone(self.say("The proof is verified.", stop_hook_active=True))

    def test_outside_lean_projects_does_nothing(self):
        (self.root / "comparator.json").unlink()
        self.assertIsNone(self.say("The proof is verified."))


class InstallHooksTests(unittest.TestCase):
    def test_merge_and_clean_removal(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            settings = project / ".claude/settings.json"
            settings.parent.mkdir()
            mine = {"permissions": {"allow": ["Bash(ls:*)"]},
                    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}}
            settings.write_text(json.dumps(mine))
            install.install(ROOT, project, ["lean"], hooks=True)
            merged = json.loads(settings.read_text())
            commands = [h["command"] for g in merged["hooks"]["Stop"] for h in g["hooks"]]
            self.assertEqual(commands[0], "echo mine")
            self.assertTrue(any("proof_claim_hook.py" in c for c in commands))
            self.assertEqual(merged["hooks"]["PostToolUse"][0]["matcher"], "Edit|Write|MultiEdit")
            self.assertTrue((project / ".claude/sciskills-hooks/lean/lean_scan_hook.py").is_file())
            install.install(ROOT, project, ["lean"], hooks=True)  # reinstall does not duplicate
            again = json.loads(settings.read_text())
            self.assertEqual(len(again["hooks"]["Stop"]), 2)
            install.uninstall(project)
            self.assertEqual(json.loads(settings.read_text()), mine)
            self.assertFalse((project / ".claude/sciskills-hooks").exists())

    def test_installed_scan_hook_finds_installed_audit(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            install.install(ROOT, project, ["lean"], hooks=True)
            (project / "lakefile.toml").write_text('name = "p"\n')
            (project / "Main.lean").write_text("axiom cheat : False\n")
            code, _, err = run_hook(project / ".claude/sciskills-hooks/lean/lean_scan_hook.py",
                                    {"tool_input": {"file_path": str(project / "Main.lean")}})
            self.assertEqual(code, 2)
            self.assertIn("[axiom]", err)

    def test_hooks_need_claude_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                install.install(ROOT, Path(temp), ["lean"], skills_dir=".agents/skills", hooks=True)


if __name__ == "__main__":
    unittest.main()
