import json
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps import bank, families, replay


class ReplayTest(unittest.TestCase):
    def row(self, answer, outcome):
        task = families.get("unit_site").build("L2", 101)
        return {"stage": "stage1", "family": "unit_site", "variant": "L2", "seed": 101, "model": "haiku",
                "condition": "none", "rep": 1, "task_id": task.task_id, "manifest": bank.fingerprint(task),
                "answer_text": answer, "outcome": outcome}

    def test_matching_and_differing_grades(self):
        task = families.get("unit_site").build("L2", 101)
        right = json.dumps({"mean_dose_mg": sum(task.key["mean_dose_mg"].correct) / 2})
        self.assertEqual(replay.regrade([self.row(right, "correct"), self.row(None, "missing")]), [])
        self.assertEqual(len(replay.regrade([self.row(right, "trap")])), 1)

    def test_a_changed_task_is_reported(self):
        stale = dict(self.row(None, "missing"), manifest="0" * 64)
        self.assertIn("no longer matches", replay.regrade([stale])[0])

    def test_export_round_trip_keeps_scored_sessions_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, archive = Path(tmp) / "receipts", Path(tmp) / "archive.json.gz"
            base = {**self.row("{}", "other"), "grade": {"outcome": "other"}, "tools": [1, 2], "status": "completed"}
            for name, status, stage in (("a", "completed", "stage1"), ("b", "stalled", "stage1"), ("c", "completed", "smoke")):
                folder = out / stage / name / "haiku" / "none" / "r1"
                folder.mkdir(parents=True)
                (folder / "record.json").write_text(json.dumps({**base, "status": status, "stage": stage}))
            self.assertEqual(replay.export(out, archive), 1)
            rows = replay.load(archive)
            self.assertEqual((rows[0]["outcome"], rows[0]["tool_calls"]), ("other", 2))


if __name__ == "__main__":
    unittest.main()
