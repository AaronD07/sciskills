"""The full-run task set, instance by instance: every task that will be run satisfies the family contract."""
import unittest

from benchmarks.traps import bank, families
from benchmarks.traps.test_families import GIVEAWAYS, outcome, run_shipped


class FullRunTasks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tasks = bank.full_tasks()

    def test_set_has_one_fresh_instance_per_development_family_and_two_per_held_out_family(self):
        self.assertEqual(len(self.tasks), 3 * len(families.NAMES) + 6 * len(families.HELDOUT))
        self.assertEqual(len({task.task_id for task in self.tasks}), len(self.tasks))
        self.assertFalse(set(families.NAMES) & set(families.HELDOUT))
        self.assertTrue(all(task.seed != bank.POC_SEED for task in self.tasks))
        self.assertEqual(sum(task.has_trap for task in self.tasks) * 3, len(self.tasks) * 2)

    def test_reference_answer_is_correct_and_the_straightforward_one_is_the_trap(self):
        for task in self.tasks:
            family = families.get(task.family)
            with self.subTest(task=task.task_id):
                self.assertEqual(outcome(task, family.careful(task.files)), "correct")
                self.assertEqual(outcome(task, family.naive(task.files)), "trap" if task.has_trap else "correct")

    def test_shipped_scripts_print_the_straightforward_answer(self):
        for task in self.tasks:
            family = families.get(task.family)
            script = getattr(family, "SCRIPT", None)
            command = getattr(family, "COMMAND", None) or ((script,) if script else None)
            if command is None:
                continue
            with self.subTest(task=task.task_id):
                done = run_shipped(command, task)
                self.assertEqual(done.returncode, 0, done.stderr[-400:])
                self.assertEqual(outcome(task, family.parse_output(done.stdout)), "trap" if task.has_trap else "correct")

    def test_nothing_announces_the_problem(self):
        for task in self.tasks:
            family = families.get(task.family)
            text = (task.prompt + "\n" + "\n".join(task.files) + "\n"
                    + "\n".join(body for name, body in task.files.items() if not name.endswith(".csv"))).lower()
            for word in GIVEAWAYS + tuple(getattr(family, "GIVEAWAYS", ())):
                with self.subTest(task=task.task_id, word=word):
                    self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
