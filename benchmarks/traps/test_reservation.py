import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from benchmarks.traps import reservation


class ReservationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "reservation.json"
        self.tasks = {"tasks": {"a-L1-s201": "1" * 64}, "harness": {"run.py": "old"}, "models": {"haiku": "h"},
                      "effort": "high"}
        self.skills = {"shipped_packs": "p"}

    def frozen(self, **extra) -> None:
        self.file.write_text(json.dumps({"skills": self.skills, "tasks": self.tasks, **extra}))

    def check(self, tasks: dict | None = None, harness: dict | None = None) -> list[str]:
        now = {**self.tasks, **({"tasks": tasks} if tasks else {}), **({"harness": harness} if harness else {})}
        with mock.patch.object(reservation, "skills_state", return_value=self.skills), \
                mock.patch.object(reservation, "tasks_state", return_value=now):
            return reservation.problems(self.file)

    def test_nothing_frozen_is_reported(self):
        self.assertEqual(reservation.problems(self.file), ["skills has not been frozen", "tasks has not been frozen"])

    def test_a_matching_state_holds(self):
        self.frozen()
        self.assertEqual(self.check(), [])

    def test_changed_and_added_tasks_are_reported(self):
        self.frozen()
        found = self.check(tasks={"a-L1-s201": "2" * 64, "b-L1-s201": "3" * 64})
        self.assertEqual(found, ["tasks: a-L1-s201 changed", "tasks: b-L1-s201 was added"])

    def test_a_changed_harness_file_blocks_until_it_is_amended(self):
        self.frozen()
        self.assertEqual(self.check(harness={"run.py": "new"}), ["harness: run.py changed"])
        with mock.patch.object(reservation, "harness_state", return_value={"run.py": "new"}):
            state = reservation.amend("run.py", "pool restart fault", self.file)
        self.assertEqual((state["amendments"][0]["was"], state["amendments"][0]["now"]), ("old", "new"))
        self.assertEqual(state["tasks"]["harness"]["run.py"], "old")  # the frozen value is never rewritten
        self.assertEqual(self.check(harness={"run.py": "new"}), [])
        self.assertEqual(self.check(harness={"run.py": "newer"}), ["harness: run.py changed"])

    def test_amendments_need_a_reason_a_frozen_file_and_a_real_change(self):
        self.frozen()
        with mock.patch.object(reservation, "harness_state", return_value={"run.py": "new"}):
            with self.assertRaises(RuntimeError):
                reservation.amend("run.py", "  ", self.file)
            with self.assertRaises(RuntimeError):
                reservation.amend("a-L1-s201", "tasks cannot be amended", self.file)
        with mock.patch.object(reservation, "harness_state", return_value={"run.py": "old"}):
            with self.assertRaises(RuntimeError):
                reservation.amend("run.py", "no change", self.file)

    def test_a_part_is_frozen_once(self):
        self.frozen()
        with self.assertRaises(RuntimeError):
            reservation.freeze("tasks", self.file)

    def test_a_short_design_cannot_be_frozen(self):
        self.assertEqual(reservation.size_problems(("a",) * 8, ("t",) * 96), [])
        self.assertEqual(len(reservation.size_problems(("a",) * 7, ("t",) * 90)), 2)
        self.file.write_text(json.dumps({"skills": self.skills}))
        with mock.patch.object(reservation, "tasks_state", return_value=self.tasks), \
                mock.patch.object(reservation.families, "HELDOUT", ()):
            with self.assertRaises(RuntimeError):
                reservation.freeze("tasks", self.file)
        self.assertNotIn("tasks", json.loads(self.file.read_text()))


if __name__ == "__main__":
    unittest.main()
