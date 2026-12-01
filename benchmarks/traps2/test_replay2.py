"""An exported archive regrades to the same outcomes and feeds the analysis."""
import json
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps2 import analysis2, replay2, run2
from benchmarks.traps2.test_run2 import build, fake_session, middle


class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "receipts"
        self.archive = Path(self.tmp.name) / "archive.json.gz"
        task = build(run2.families2.get("census_sample"), "L1", 301)
        trap = middle(task.key["mean_stay_nights"].trap)
        session = fake_session(lambda prompt: {"mean_stay_nights": trap})
        for rep in (1, 2):
            run2.execute(run2.Job("screen", "census_sample", "L1", 301, "sonnet", "none", rep), self.out,
                         session=session, authenticate=dict, build=build)

    def tearDown(self):
        self.tmp.cleanup()

    def test_export_then_regrade_matches(self):
        self.assertEqual(replay2.export(self.out, self.archive), 2)
        rows = replay2.load(self.archive)
        self.assertEqual(replay2.regrade(rows), [])
        self.assertEqual({row["grade"]["outcome"] for row in rows}, {"trap"})
        self.assertNotIn("files", rows[0])

    def test_a_tampered_answer_or_task_is_reported(self):
        replay2.export(self.out, self.archive)
        rows = replay2.load(self.archive)
        wrong_answer = [{**rows[0], "answer_text": json.dumps({"mean_stay_nights": 0})}]
        self.assertIn("grade differs", replay2.regrade(wrong_answer)[0])
        self.assertIn("no longer matches", replay2.regrade([{**rows[0], "manifest": "0" * 64}])[0])

    def test_archived_rows_feed_the_analysis(self):
        replay2.export(self.out, self.archive)
        table = analysis2.screen_table(replay2.load(self.archive))
        self.assertEqual((table[0]["trap"], table[0]["sessions"], table[0]["decision"]), (2, 2, "pending"))
        self.assertEqual(analysis2.timing(replay2.load(self.archive))[0]["sessions"], 2)


if __name__ == "__main__":
    unittest.main()
