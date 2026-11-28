"""Preserve failed and interrupted reference runs before retrying qualification."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from benchmarks.research_review import challenge_controls as controls


class QualificationTests(unittest.TestCase):
    def test_legacy_failure_is_archived_before_any_rebuild(self):
        with tempfile.TemporaryDirectory() as root:
            scoped = Path(root) / "example.json"
            record = {"ready": False, "status": "unqualified_positive_control"}
            controls.study.save(scoped, record)
            with (
                patch.object(
                    controls, "task", return_value={"id": "example", "phase": "holdout"}
                ),
                patch.object(
                    controls.frontier, "_participant_context", return_value="local"
                ),
                patch.object(controls.frontier, "_scoped_receipt", return_value=scoped),
                patch.object(controls.frontier, "preflight") as run,
            ):
                self.assertFalse(controls.qualify("example"))
                run.assert_not_called()
            archived = scoped.with_suffix(".attempts") / "attempt-0000-legacy.json"
            self.assertEqual(controls.study.read(archived), record)

    def test_failed_or_interrupted_attempt_requires_explicit_retry(self):
        for first in (
            {"status": "unqualified_reference", "ready": False},
            OSError("interrupted"),
        ):
            with (
                self.subTest(first=first),
                tempfile.TemporaryDirectory() as root,
                patch.object(controls, "task", return_value={"id": "example"}),
                patch.object(
                    controls.frontier, "_participant_context", return_value="local"
                ),
                patch.object(
                    controls.frontier,
                    "_scoped_receipt",
                    return_value=Path(root) / "example.json",
                ),
                patch.object(
                    controls,
                    "usable",
                    side_effect=lambda _, row, *_contexts: row["ready"],
                ),
                patch.object(
                    controls.frontier,
                    "preflight",
                    side_effect=[first, {"status": "verified", "ready": True}],
                ) as run,
            ):
                if isinstance(first, Exception):
                    with self.assertRaises(OSError):
                        controls.qualify("example")
                else:
                    self.assertFalse(controls.qualify("example"))
                self.assertFalse(controls.qualify("example"))
                self.assertEqual(run.call_count, 1)
                self.assertTrue(controls.qualify("example", retry=True))
                self.assertTrue(controls.qualify("example"))
                self.assertEqual(run.call_count, 2)
                archive = Path(root) / "example.attempts"
                self.assertEqual(len(list(archive.glob("*-begin.json"))), 2)
                self.assertEqual(
                    len(list(archive.glob("*-result.json"))),
                    1 if isinstance(first, Exception) else 2,
                )
