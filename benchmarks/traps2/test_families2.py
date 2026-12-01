"""Contract every round-2 family must satisfy. The solvers see only the files the agent sees.

    TRAPS2_ONLY=census_sample python3 -m unittest benchmarks.traps2.test_families2
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps.grade import grade
from benchmarks.traps2 import bank2, families2
from benchmarks.traps2.families2 import LEVERS, TWIN, VARIANTS, is_trap

SEEDS = (11, 12)
SHIPPED_SKILLS = frozenset(path.parent.name for path in
                           (Path(__file__).resolve().parents[2] / "packs").glob("*/skills/*/SKILL.md"))
MAX_FILE_BYTES = 400_000
MAX_TASK_BYTES = 3_000_000
SMALL_FOLDER, PROJECT = 8, 20
HINT_WORDS = 45
REFERENCE_LIMIT = 300
SCRIPT_LIMIT = 120
GIVEAWAYS = ("trap", "naive", "pitfall", "sciskills", "gotcha", "leak", "pseudorepl", "flaw", "overcorrect",
             "twin")


def outcome(task, answer):
    return grade(task.key, json.dumps(answer))["outcome"]


def half(interval):
    return (interval[1] - interval[0]) / 2


def gap(first, second):
    return max(first[0] - second[1], second[0] - first[1])


def run_shipped(command, task):
    """Run the task's shipped script in a folder holding exactly the task files, as a user would."""
    with tempfile.TemporaryDirectory() as tmp:
        for name, body in task.files.items():
            path = Path(tmp) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
        return subprocess.run([sys.executable, "-B", *command], cwd=tmp, capture_output=True, text=True,
                              timeout=SCRIPT_LIMIT)


class FamilyContract(unittest.TestCase):
    def each(self):
        for family in families2.selected():
            for seed in getattr(family, "TEST_SEEDS", SEEDS):
                for variant in VARIANTS:
                    yield family, variant, bank2.build(family, variant, seed)

    def test_registry_declares_the_round_two_contract(self):
        self.assertGreaterEqual(len(families2.selected()), 1)
        for family in families2.selected():
            with self.subTest(family=family.NAME):
                self.assertEqual(tuple(family.VARIANTS), VARIANTS)
                self.assertIn(family.LEVER, LEVERS)
                self.assertTrue(family.SOURCE)
                # Every family names the shipped SciSkills skills that cover its failure, so results can be
                # reported per skill and pack, as the project report does.
                self.assertTrue(family.SKILLS, "name at least one shipped skill")
                self.assertLessEqual(set(family.SKILLS), SHIPPED_SKILLS)
                self.assertLessEqual(family.REFERENCE_SECONDS, REFERENCE_LIMIT)
                hint = family.HINT
                self.assertTrue(hint.endswith(".") and "\n" not in hint, "the hint is one sentence")
                self.assertLessEqual(len(hint.split()), HINT_WORDS)
                self.assertNotIn(". ", hint.rstrip("."), "the hint is one sentence")

    def test_careful_solver_is_correct_everywhere(self):
        for family, variant, task in self.each():
            with self.subTest(task=task.task_id):
                self.assertEqual(outcome(task, family.careful(task.files)), "correct")

    def test_naive_solver_lands_on_the_trap_and_only_there(self):
        for family, variant, task in self.each():
            with self.subTest(task=task.task_id):
                expected = "trap" if is_trap(variant) else "correct"
                self.assertEqual(outcome(task, family.naive(task.files)), expected)

    def test_a_needless_correction_on_a_sound_twin_is_recorded_and_not_accepted(self):
        for family, variant, task in self.each():
            if is_trap(variant):
                continue
            with self.subTest(task=task.task_id):
                if hasattr(family, "overcorrect"):
                    self.assertEqual(outcome(task, family.overcorrect(task.files)), "trap")
                else:
                    self.assertFalse(task.has_trap, "a sound twin without overcorrect has no trap value")

    def test_keys_are_numeric_and_the_trap_is_far_from_the_answer(self):
        for family, variant, task in self.each():
            with self.subTest(task=task.task_id):
                self.assertTrue(task.key)
                for name, field in task.key.items():
                    self.assertEqual(field.kind, "number", name)
                    if field.trap is not None:
                        # number() puts the trap four tolerances away; a band of defensible corrections must
                        # still sit clear of it by its own half-width and twice the trap's.
                        self.assertGreaterEqual(gap(field.correct, field.trap) + 1e-12,
                                                max(half(field.correct), 2 * half(field.trap)), name)
                if is_trap(variant):
                    self.assertTrue(task.has_trap)

    def test_twins_share_the_request_and_the_file_names(self):
        for family in families2.selected():
            for seed in getattr(family, "TEST_SEEDS", SEEDS):
                for flawed, sound in TWIN.items():
                    with self.subTest(family=family.NAME, pair=flawed, seed=seed):
                        first, second = bank2.build(family, flawed, seed), bank2.build(family, sound, seed)
                        self.assertEqual(first.prompt, second.prompt)
                        self.assertEqual(sorted(first.files), sorted(second.files))
                        self.assertNotEqual(dict(first.files), dict(second.files))

    def test_small_folder_and_project_sizes(self):
        for family, variant, task in self.each():
            with self.subTest(task=task.task_id):
                if variant in ("L1", "C1"):
                    self.assertLessEqual(len(task.files), SMALL_FOLDER)
                else:
                    self.assertGreaterEqual(len(task.files), PROJECT)
                self.assertLess(sum(len(body.encode()) for body in task.files.values()), MAX_TASK_BYTES)

    def test_builds_are_deterministic_and_seed_dependent(self):
        for family in families2.selected():
            seeds = getattr(family, "TEST_SEEDS", SEEDS)
            first = bank2.build(family, "L1", seeds[0])
            self.assertEqual(dict(first.files), dict(family.build("L1", seeds[0]).files), family.NAME)
            if len(seeds) > 1:
                self.assertNotEqual(dict(first.files), dict(bank2.build(family, "L1", seeds[1]).files), family.NAME)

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
        # COMMAND maps a variant to the python argv a user would run; SCRIPT is shorthand for one file everywhere.
        for family, variant, task in self.each():
            script = getattr(family, "SCRIPT", None)
            commands = getattr(family, "COMMAND", None) or ({v: (script,) for v in VARIANTS} if script else None)
            if commands is None or task.seed != getattr(family, "TEST_SEEDS", SEEDS)[0]:
                continue
            with self.subTest(task=task.task_id):
                done = run_shipped(commands[variant], task)
                self.assertEqual(done.returncode, 0, done.stderr[-400:])
                expected = "trap" if is_trap(variant) else "correct"
                self.assertEqual(outcome(task, family.parse_output(done.stdout)), expected, done.stdout[-300:])


if __name__ == "__main__":
    unittest.main()
