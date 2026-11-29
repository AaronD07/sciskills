import unittest
from unittest.mock import patch

from . import artifacts, report, study


class OutcomesTest(unittest.TestCase):
    def pairs(self):
        return [
            dict(
                case=f"{panel}{i}",
                panel=panel,
                model=model,
                rep=1,
                completed=True,
                draft=False,
                ordinary=False,
                skill=i == 0,
                lost_essential_vs_draft=[],
                lost_essential_vs_ordinary=[],
            )
            for panel in "AB"
            for i in range(8)
            for model in study.MODELS
        ]

    def test_fresh_criteria(self):
        pairs = self.pairs()
        primary = report.assessment(pairs, study.PRIMARY)
        self.assertEqual(primary["total"]["net"], 4)
        self.assertTrue(primary["qualifies"])
        self.assertTrue(report.assessment(pairs, ("haiku",))["qualifies"])
        pairs[0]["lost_essential_vs_draft"] = ["physical"]
        self.assertFalse(report.assessment(pairs, study.PRIMARY)["qualifies"])
        self.assertTrue(report.assessment(pairs, ("haiku",))["qualifies"])
        with self.assertRaises(ValueError):
            report.assessment(pairs[1:], study.PRIMARY)

    def test_both_primary_models_must_repair_a_wrong_draft(self):
        pairs = self.pairs()
        with (
            patch.object(study, "recurring", return_value=True),
            patch.object(study, "paired", return_value=pairs),
        ):
            self.assertTrue(study.promoted({}, "observation"))
            for p in pairs:
                if p["model"] == "sonnet":
                    p["draft"] = True
            self.assertFalse(study.promoted({}, "observation"))

    def test_ordinary_only_and_regressions(self):
        pairs = self.pairs()[:2]
        pairs[0].update(ordinary=True, skill=False)
        pairs[1].update(draft=True, ordinary=False, skill=True)
        counts = report.outcomes(pairs)
        self.assertEqual(
            [
                counts[k]
                for k in (
                    "net",
                    "ordinary_only",
                    "skill_only",
                    "skill_repaired",
                    "ordinary_repaired",
                    "ordinary_broke",
                )
            ],
            [0, 1, 1, 0, 1, 1],
        )

    def test_public_replay_rejects_missing_or_reparented_reviews(self):
        info = {
            "families": {
                "observation": [
                    {
                        "entry": {"id": "packet", "panel": "dev"},
                        "packet_sha256": "packet-sha",
                    }
                ]
            }
        }
        results = {
            "families": {"observation": {"recurs": False, "fresh_run": False}},
            "rows": [],
        }
        for rep in range(1, 4):
            for arm in ("draft", "ordinary", "skill"):
                results["rows"].append(
                    dict(
                        family="observation",
                        case="packet",
                        panel="dev",
                        model="haiku",
                        rep=rep,
                        arm=arm,
                        inputs="packet-sha",
                        packet="packet-sha",
                        shared="shared",
                        submission=f"submission-{rep}",
                        parent=None if arm == "draft" else f"submission-{rep}",
                    )
                )
        with (
            patch.object(study, "FAMILIES", ("observation",)),
            patch.object(study, "MODELS", ("haiku",)),
        ):
            artifacts.check_assignments(info, results)
            results["rows"][-1]["parent"] = "wrong-draft"
            with self.assertRaisesRegex(ValueError, "lineage"):
                artifacts.check_assignments(info, results)
            results["rows"].pop()
            with self.assertRaises((KeyError, ValueError)):
                artifacts.check_assignments(info, results)
