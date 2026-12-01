"""The round-2 reservation is written once, notices any change, and lets only harness files be amended."""
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps2 import reservation2

NOW = {"tasks": {"a-L1-s301": "t1"}, "hints": {"a": "h1"}, "skills": {"packs": "s1"},
       "models": {"sonnet": "claude-sonnet-5-5"}, "harness": {"run2.py": "r1", "traps/grade.py": "g1"},
       "effort": "high", "time_limit": 1800.0, "libraries": "python 3.14.3; numpy 2.4.1"}


def changed(**parts):
    return {**NOW, **parts}


class ReservationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "reservation2.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_nothing_runs_before_the_freeze(self):
        self.assertEqual(reservation2.problems(self.file, NOW), ["the proof of concept has not been frozen"])

    def test_freeze_is_written_once_and_then_holds(self):
        reservation2.freeze(self.file, NOW)
        self.assertEqual(reservation2.problems(self.file, NOW), [])
        with self.assertRaises(RuntimeError):
            reservation2.freeze(self.file, NOW)

    def test_changed_added_and_scalar_differences_are_listed(self):
        reservation2.freeze(self.file, NOW)
        now = changed(tasks={"a-L1-s301": "t2", "b-L1-s301": "t9"}, hints={"a": "h2"}, time_limit=900.0)
        self.assertEqual(reservation2.problems(self.file, now),
                         ["tasks: a-L1-s301 changed", "tasks: b-L1-s301 was added", "hints: a changed",
                          "time_limit changed"])

    def test_a_harness_change_needs_an_amendment_with_a_reason(self):
        reservation2.freeze(self.file, NOW)
        now = changed(harness={"run2.py": "r2", "traps/grade.py": "g1"})
        self.assertEqual(reservation2.problems(self.file, now), ["harness: run2.py changed"])
        with self.assertRaises(RuntimeError):
            reservation2.amend("run2.py", " ", self.file, now)
        saved = reservation2.amend("run2.py", "pool stopped too early", self.file, now)
        self.assertEqual(saved["amendments"][0]["reason"], "pool stopped too early")
        self.assertEqual(reservation2.problems(self.file, now), [])

    def test_tasks_cannot_be_amended_and_an_unchanged_file_is_refused(self):
        reservation2.freeze(self.file, NOW)
        with self.assertRaises(RuntimeError):
            reservation2.amend("a-L1-s301", "typo", self.file, NOW)
        with self.assertRaises(RuntimeError):
            reservation2.amend("run2.py", "no change", self.file, NOW)

    def test_the_escalation_is_frozen_once_and_then_checked(self):
        reservation2.freeze(self.file, NOW)
        first = {"tasks": {"a_rush-L1-s301": "e1"}, "framings": {"rush": "f1"}}
        with self.assertRaises(RuntimeError):
            reservation2.freeze_escalation(Path(self.tmp.name) / "none.json", first)
        reservation2.freeze_escalation(self.file, first)
        self.assertEqual(reservation2.problems(self.file, NOW, first), [])
        moved = {"tasks": {"a_rush-L1-s301": "e2"}, "framings": {"rush": "f1"}}
        self.assertEqual(reservation2.problems(self.file, NOW, moved), ["escalation tasks: a_rush-L1-s301 changed"])
        with self.assertRaises(RuntimeError):
            reservation2.freeze_escalation(self.file, first)

    def test_the_real_harness_list_names_existing_files(self):
        hashes = reservation2.harness_state()
        self.assertEqual(len(hashes), len(reservation2.HARNESS) + len(reservation2.ROUND_ONE_HARNESS))


if __name__ == "__main__":
    unittest.main()
