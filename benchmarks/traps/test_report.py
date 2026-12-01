import tempfile
import unittest
from pathlib import Path

from benchmarks.traps import conditions, report


def record(model, family, variant, condition, outcome, *, stage="stage2", loaded=(), seconds=30.0, status="completed"):
    return {"model": model, "family": family, "variant": variant, "condition": condition, "stage": stage,
            "task_id": f"{family}-{variant}-s101", "has_trap": variant != "clean", "status": status,
            "grade": {"outcome": outcome}, "skills_loaded": list(loaded), "skill_scripts": [], "seconds": seconds}


C, T = {"grade": {"outcome": "correct"}}, {"grade": {"outcome": "trap"}}


class TriageTest(unittest.TestCase):
    def test_labels_follow_the_protocol(self):
        self.assertEqual(report.triage([], [], [], []), "unprobed")
        self.assertEqual(report.triage([C, C], [], [C], []), "ceiling")
        self.assertEqual(report.triage([C, C], [C, C], [C], [C]), "ceiling")
        self.assertEqual(report.triage([C, C], [C, C], [C], [T]), "ceiling")
        self.assertEqual(report.triage([T] * 4, [C, C, C, T], [C, C], [C, C]), "responsive")
        self.assertEqual(report.triage([T] * 4, [T, T, T, C], [C, C], [C, C]), "floor")
        self.assertEqual(report.triage([C, C], [T, T], [C], [C]), "harmful")
        self.assertEqual(report.triage([T] * 4, [C] * 4, [C, C], [T, T]), "harmful")
        self.assertEqual(report.triage([C, C, C, T], [C, C, C, C], [C, C], [C, C]), "ceiling")


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.rows = [record("haiku", "pseudorep", v, "none", "trap", stage="stage1") for v in ("L1", "L2")]
        self.rows += [record("haiku", "pseudorep", v, "none", "trap") for v in ("L1", "L2")]
        self.rows += [record("haiku", "pseudorep", v, "skills", "correct", loaded=("sciskills-start-here", "stats-sanity"))
                      for v in ("L1", "L2", "L1", "L2")]
        self.rows += [record("haiku", "pseudorep", "clean", c, "correct") for c in ("none", "skills", "skills")]
        self.rows += [record("haiku", "pseudorep", "L1", "skills2", "correct", loaded=("sciskills-start-here",))]
        self.rows += [record("haiku", "pseudorep", "L1", "skills", "missing", status="stalled")]
        self.rows += [record("terra", "unit_site", "L1", "none", "correct", stage="smoke")]

    def test_unscored_and_smoke_records_are_left_out(self):
        self.assertEqual(len(report.usable(self.rows)), len(self.rows) - 2)

    def test_tables(self):
        text = report.render(self.rows)
        self.assertIn("| haiku | pseudorep | 0/4 | - | 4/4 | 1/1 | - | - | - |", text)
        self.assertIn("responsive", text)
        self.assertIn("| haiku | shipped | 2 | 2 | 0 | 0 | 1/1 | 2/2 |", text)
        self.assertIn("| stats-sanity | 4 | haiku 4 | 4/4 |", text)
        self.assertIn("| haiku | skills | 6 | 30 | 0 | 4 |", text)
        self.assertNotIn("terra", text)


class ConditionsTest(unittest.TestCase):
    def prepared(self, condition, model):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        workspace = Path(tmp.name) / "project"
        conditions.prepare(workspace, {"data/a.csv": "x\n1\n"}, condition, model)
        return workspace

    def test_none_has_only_the_task_files(self):
        workspace = self.prepared("none", "haiku")
        self.assertEqual(sorted(p.name for p in workspace.iterdir()), ["data"])

    def test_placebo_writes_the_client_pointer_file_and_no_skills(self):
        self.assertIn("careful and rigorous", (self.prepared("placebo", "haiku") / "CLAUDE.md").read_text())
        codex = self.prepared("placebo", "terra")
        self.assertTrue((codex / "AGENTS.md").is_file())
        self.assertFalse((codex / ".agents").exists())

    def test_skills_install_where_each_client_looks(self):
        claude = self.prepared("skills", "sonnet")
        self.assertTrue((claude / ".claude/skills/stats-sanity/SKILL.md").is_file())
        self.assertIn("sciskills-start-here", (claude / "CLAUDE.md").read_text())
        codex = self.prepared("skills", "terra")
        self.assertTrue((codex / ".agents/skills/stats-sanity/SKILL.md").is_file())
        self.assertNotIn("Before you hand over a number",
                         (codex / ".agents/skills/sciskills-start-here/SKILL.md").read_text())

    def test_revised_skills_carry_the_new_router_and_pointer(self):
        for model, folder, pointer in (("haiku", ".claude/skills", "CLAUDE.md"), ("terra", ".agents/skills", "AGENTS.md")):
            workspace = self.prepared("skills2", model)
            router = (workspace / folder / "sciskills-start-here/SKILL.md").read_text()
            self.assertIn("## Before you hand over a number", router)
            self.assertIn("Deliver the checked value", router)
            self.assertIn("report a number from it", (workspace / pointer).read_text())
            self.assertTrue((workspace / folder / "convergence-testing/SKILL.md").is_file())

    def test_unknown_condition_is_rejected(self):
        with self.assertRaises(ValueError):
            conditions.prepare(Path(tempfile.gettempdir()) / "never-made", {}, "bogus", "haiku")


if __name__ == "__main__":
    unittest.main()
