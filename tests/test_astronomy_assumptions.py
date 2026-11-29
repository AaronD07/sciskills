import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from benchmarks.replication.assumptions import astronomy


class AstronomyOracleTest(unittest.TestCase):
    def test_missing_invalid_and_extra_results(self):
        expected = {"row": {"azimuth": 1.0, "sunrise": 1_800_000_000.0}}
        for value in (True, None, "1", math.nan, math.inf, -(10**400)):
            with self.subTest(value=value):
                self.assertEqual(
                    astronomy.compare(expected, {"row": {"azimuth": value}}),
                    ["row/azimuth", "row/sunrise"],
                )
        self.assertEqual(
            astronomy.compare(expected, {}), ["row/azimuth", "row/sunrise"]
        )
        self.assertEqual(
            astronomy.compare(expected, {**expected, "other": {}}), ["other"]
        )
        self.assertFalse(
            astronomy.compare(
                expected, {"row": {"azimuth": 1.0000005, "sunrise": 1_800_000_000.9}}
            )
        )

    def test_saved_draft_renders_identical_history_to_live_draft(self):
        draft = {
            "calls": [{"code": "print(4)", "status": 0, "output": "4"}],
            "deleted": [],
            "artifacts": {},
            "reply": "done",
        }
        files = {"TASK.md": "request"}
        serialized = json.loads(json.dumps(draft, sort_keys=True))
        self.assertEqual(
            astronomy.review_files(files, serialized),
            astronomy.runner.review_files(files, draft),
        )

    def test_regrading_requires_the_entire_matched_fork(self):
        packet = {"TASK.md": "task"}
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.object(astronomy, "OUT", Path(temporary)),
            patch.object(astronomy, "MODELS", ("terra",)),
        ):
            root = Path(temporary) / "case" / "terra"

            def save(condition, files, parent=None):
                path = root / condition
                path.mkdir(exist_ok=True, parents=True)
                saved = dict(
                    astronomy.identity("case", "terra", condition, files, parent),
                    model=astronomy.client.MODELS["terra"],
                    effort=astronomy.client.EFFORT,
                    input_skill_sha256=hashlib.sha256(
                        files["SKILL.md"].encode()
                    ).hexdigest()
                    if "SKILL.md" in files
                    else None,
                    status="submitted",
                    calls=[],
                    artifacts={"a.py": "result"},
                    deleted=[],
                    reply="done",
                )
                astronomy.store(path / "session.json", saved)
                astronomy.store(path / "input.json", files)
                return saved

            draft = save("draft", packet)
            self.assertEqual(len(astronomy.matrix({"case": packet}, partial=True)), 1)
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                astronomy.matrix({"case": packet}, partial=False)
            common = astronomy.runner.review_files(packet, draft)
            save("ordinary", common, astronomy.digest(draft))
            skill = {**common, "SKILL.md": astronomy.SKILL}
            save("skill", skill, astronomy.digest(draft))
            save(
                "units",
                {**common, "SKILL.md": astronomy.UNITS},
                astronomy.digest(draft),
            )
            self.assertEqual(len(astronomy.matrix({"case": packet}, partial=False)), 4)
            save("skill", skill, "wrong-parent")
            with self.assertRaisesRegex(ValueError, "provenance"):
                astronomy.matrix({"case": packet}, partial=False)
            save("skill", skill, astronomy.digest(draft))
            astronomy.store(
                root / "ordinary" / "input.json", {**common, "a.py": "different"}
            )
            with self.assertRaisesRegex(ValueError, "provenance"):
                astronomy.matrix({"case": packet}, partial=False)

    def test_grid_rejects_nonfinite_and_contains_sandboxed_code(self):
        if sys.platform != "darwin":
            self.skipTest("requires sandbox-exec on macOS")
        with patch.object(astronomy.libraries, "HERE") as fixture:
            # Python must fail to read this known host file inside the grader sandbox.
            source = """import json
try:
    open(%r).read()
except PermissionError:
    print('{"row":{"nan":NaN,"inf":1e999}}')
else:
    print(json.dumps({"leaked": True}))
""" % str(astronomy.HERE / "protocol.md")
            fixture.__truediv__.return_value.read_text.return_value = source
            result, error = astronomy.oracle({})
        self.assertIsNone(error)
        self.assertEqual(result, {"row": {"nan": "NaN", "inf": "1e999"}})

    @unittest.skipUnless(sys.platform == "darwin", "requires sandbox-exec on macOS")
    def test_malformed_candidate_output_returns_a_grade_error(self):
        for invalid in ('{"row": 1, "row": 2}', r'{"row": "\ud800"}'):
            with (
                self.subTest(invalid=invalid),
                patch.object(astronomy.libraries, "HERE") as fixture,
            ):
                fixture.__truediv__.return_value.read_text.return_value = (
                    f"print({invalid!r})"
                )
                self.assertEqual(astronomy.oracle({}), (None, "invalid oracle JSON"))

    def test_replayed_files_and_review_hash(self):
        start = {"a.py": "before", "removed": "delete", "TASK.md": "task"}
        draft = {
            "deleted": ["removed"],
            "artifacts": {"a.py": "after"},
            "calls": [],
            "reply": "changed a",
        }
        self.assertEqual(
            astronomy.final_files(start, draft), {"a.py": "after", "TASK.md": "task"}
        )
        review = astronomy.runner.review_files(start, draft)
        self.assertEqual(review["original_packet/a.py"], "before")
        self.assertEqual(review["PRIOR_REPLY.txt"], "changed a")
        self.assertEqual(
            astronomy.digest(review),
            astronomy.digest(dict(reversed(list(review.items())))),
        )


if __name__ == "__main__":
    unittest.main()
