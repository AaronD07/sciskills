from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch


@unittest.skipUnless(
    sys.version_info >= (3, 11), "frontier runner requires Python 3.11"
)
class HoldoutForkTest(unittest.TestCase):
    def test_two_scheduled_passes_start_at_identical_draft_and_replay_disagreements(
        self,
    ):
        from benchmarks.replication import holdout

        attempts, scored = {}, []

        def attempt(
            folder,
            name,
            model,
            task,
            base,
            history,
            instruction,
            seconds,
            is_mip,
            **kwargs,
        ):
            attempts[name] = (base, [h["reply"] for h in history], seconds, instruction)
            return {"image": name, "session": {"calls": [], "reply": name}}

        def grade(image):
            scored.append(image)
            return {"correct": image == "skill"}

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(holdout, "attempt", attempt),
        ):
            folder = Path(tmp)
            holdout.run_pair(
                folder,
                {"id": "synthetic", "agent_timeout_sec": 120},
                "terra",
                1,
                "frozen skill",
                None,
                False,
                grade,
            )
            grades = json.loads((folder / "grades.json").read_text())
        self.assertTrue(grades["skill"]["correct"])
        self.assertEqual(attempts["ordinary"], ("draft", ["draft"], 120, None))
        for arm, skill in (("extended", None), ("skill", "frozen skill")):
            first = arm + "-first-pass"
            self.assertEqual(attempts[first], ("draft", ["draft"], 60, skill))
            self.assertEqual(attempts[arm], (first, ["draft", first], 60, skill))
        self.assertEqual(
            sorted(scored), sorted(["draft", "ordinary", "extended", "skill"] * 2)
        )
