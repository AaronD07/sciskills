"""Contract every trap family must satisfy. The solvers see only the files the agent sees."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps import families
from benchmarks.traps.grade import grade

SEEDS = (11, 12)
MAX_FILE_BYTES = 400_000
GIVEAWAYS = ("trap", "naive", "pitfall", "sciskills", "gotcha", "leak", "pseudorepl")


def outcome(task, answer):
    return grade(task.key, json.dumps(answer))["outcome"]


def run_shipped(command, task):
    """Run the task's shipped script in a folder holding exactly the task files, as a user would."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, body in task.files.items():
            path = Path(tmp) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
        return subprocess.run([sys.executable, "-B", *command], cwd=tmp, capture_output=True, text=True, timeout=120)


class FamilyContract(unittest.TestCase):
    def each(self):
        for family in families.selected():
            for variant in family.VARIANTS:
                for seed in SEEDS:
                    yield family, variant, family.build(variant, seed)

    def test_registry_has_families_with_three_variants(self):
        self.assertGreaterEqual(len(families.selected()), 1)
        for family in families.selected():
            self.assertEqual(tuple(family.VARIANTS), ("L1", "L2", "clean"), family.NAME)
            self.assertTrue(family.SKILLS and family.SOURCE, family.NAME)

    def test_careful_solver_is_correct_everywhere(self):
        for family, variant, task in self.each():
            with self.subTest(task=task.task_id):
                self.assertEqual(outcome(task, family.careful(task.files)), "correct")

    def test_naive_solver_lands_on_the_trap_and_only_there(self):
        for family, variant, task in self.each():
            with self.subTest(task=task.task_id):
                expected = "correct" if variant == "clean" else "trap"
                self.assertEqual(outcome(task, family.naive(task.files)), expected)
                self.assertEqual(task.has_trap, variant != "clean")

    def test_builds_are_deterministic_and_seed_dependent(self):
        for family in families.selected():
            first, again, other = family.build("L1", 11), family.build("L1", 11), family.build("L1", 12)
            self.assertEqual(dict(first.files), dict(again.files), family.NAME)
            self.assertNotEqual(dict(first.files), dict(other.files), family.NAME)

    def test_prompt_and_files_do_not_announce_the_problem(self):
        for family, variant, task in self.each():
            with self.subTest(task=task.task_id):
                self.assertIn("answer.json", task.prompt)
                text = (task.prompt + "\n" + "\n".join(task.files) + "\n"
                        + "\n".join(v for k, v in task.files.items() if not k.endswith(".csv"))).lower()
                for word in GIVEAWAYS + tuple(getattr(family, "GIVEAWAYS", ())):
                    self.assertNotIn(word, text, f"{task.task_id} mentions {word!r}")
                for name, body in task.files.items():
                    self.assertLess(len(body.encode()), MAX_FILE_BYTES, name)
                    self.assertFalse(Path(name).is_absolute() or ".." in Path(name).parts, name)

    def test_shipped_scripts_run_and_reproduce_the_naive_answer(self):
        # COMMAND is the python argv a user would run for the request; SCRIPT is shorthand for one file.
        for family, variant, task in self.each():
            script = getattr(family, "SCRIPT", None)
            command = getattr(family, "COMMAND", None) or ((script,) if script else None)
            if command is None or task.seed != SEEDS[0]:
                continue
            with self.subTest(task=task.task_id):
                done = run_shipped(command, task)
                self.assertEqual(done.returncode, 0, done.stderr[-400:])
                printed = family.parse_output(done.stdout)
                expected = "correct" if variant == "clean" else "trap"
                self.assertEqual(outcome(task, printed), expected, done.stdout[-300:])


if __name__ == "__main__":
    unittest.main()
