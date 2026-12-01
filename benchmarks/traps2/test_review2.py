"""The key review hands the reviewer both folders under neutral names and grades its blind answers."""
import json
import tempfile
import unittest
from pathlib import Path

from benchmarks.traps2 import bank2, review2
from benchmarks.traps2.families2 import census_sample


def build(family, variant, seed):
    return bank2.build(family, variant, seed, cache=None)


class ReviewTest(unittest.TestCase):
    def test_workspace_hides_which_folder_is_flawed_and_seals_the_key(self):
        files, letters = review2.workspace_files(census_sample, build)
        self.assertEqual(sorted(letters.values()), ["a", "b"])
        self.assertIn("a/stays.csv", files)
        self.assertIn("b/README.md", files)
        self.assertIn(census_sample.HINT, files["REQUEST.md"])
        self.assertIn("accepted", files["sealed/KEY.md"])
        self.assertIn("def careful", files["sealed/generator.py"])
        open_text = "\n".join(body for name, body in files.items() if not name.startswith("sealed/"))
        self.assertNotIn("flawed", open_text)

    def test_blind_answers_are_graded_and_a_finished_review_is_kept(self):
        _, letters = review2.workspace_files(census_sample, build)
        answers = {letters[v]: census_sample.careful(build(census_sample, v, review2.REVIEW_SEED).files)
                   for v in review2.PAIR}
        calls = []

        def session(model, folder, prompt, receipts, **limits):
            calls.append(limits)
            self.assertIn("blind.json", prompt)
            (folder / "blind.json").write_text(json.dumps(answers))
            (folder / "review.json").write_text(json.dumps({"verdict": "use", "rejected": []}))
            return {"status": "completed", "seconds": 2.0, "reply": "ok"}

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            record = review2.review(census_sample, out, session=session, build=build)
            self.assertEqual(record["blind_outcomes"], {"L1": "correct", "C1": "correct"})
            self.assertEqual(record["review"]["verdict"], "use")
            review2.review(census_sample, out, session=session, build=build)
            self.assertEqual(len(calls), 1)
            self.assertIn("census_sample", review2.report(out))

    def test_a_missing_blind_file_is_graded_missing(self):
        def session(model, folder, prompt, receipts, **limits):
            return {"status": "completed", "seconds": 2.0, "reply": ""}

        with tempfile.TemporaryDirectory() as tmp:
            record = review2.review(census_sample, Path(tmp), session=session, build=build)
        self.assertEqual(record["blind_outcomes"], {"L1": "missing", "C1": "missing"})
        self.assertIsNone(record["review"])


if __name__ == "__main__":
    unittest.main()
