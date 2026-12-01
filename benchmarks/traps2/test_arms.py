"""Arms change only what they say they change, and round 1 stays frozen."""
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps import reservation
from benchmarks.traps2 import arms
from benchmarks.traps2.families2 import census_sample


class RequestTest(unittest.TestCase):
    def setUp(self):
        self.task = census_sample.build("L1", 11)

    def test_only_the_hint_arm_changes_the_request(self):
        self.assertEqual(arms.request(self.task, census_sample, "none"), self.task.prompt)
        self.assertEqual(arms.request(self.task, census_sample, "skills2"), self.task.prompt)

    def test_hint_sits_before_the_answer_instruction(self):
        hinted = arms.request(self.task, census_sample, "hint")
        self.assertIn(census_sample.HINT + " Write the final answer to answer.json", hinted)
        self.assertEqual(hinted.replace(census_sample.HINT + " ", ""), self.task.prompt)
        self.assertTrue(hinted.endswith(self.task.prompt[-40:]))

    def test_unknown_arm_is_an_error(self):
        with self.assertRaises(ValueError):
            arms.request(self.task, census_sample, "placebo")


class PrepareTest(unittest.TestCase):
    def test_none_and_hint_install_nothing_and_skills2_installs_project_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            for arm in arms.ARMS:
                arms.prepare(Path(tmp) / arm, {"a.csv": "x\n1\n"}, arm, "sonnet")
            self.assertEqual(sorted(p.name for p in (Path(tmp) / "none").iterdir()), ["a.csv"])
            self.assertEqual(sorted(p.name for p in (Path(tmp) / "hint").iterdir()), ["a.csv"])
            installed = Path(tmp) / "skills2" / ".claude" / "skills"
            self.assertTrue((installed / "sciskills-start-here" / "SKILL.md").is_file())
            self.assertTrue((Path(tmp) / "skills2" / "CLAUDE.md").is_file())


class RoundOneFrozenTest(unittest.TestCase):
    def test_round_one_tasks_and_harness_still_hold(self) -> None:
        # The reservation holds in full at commit 96fcdb4. The merge of main after it edited the shipped skills
        # (router guardrails, the `all` profile), so the skills entry is expected to differ; nothing else may.
        changed = [problem for problem in reservation.problems() if not problem.startswith("skills:")]
        self.assertEqual(changed, [])


if __name__ == "__main__":
    unittest.main()
