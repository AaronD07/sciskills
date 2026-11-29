"""Reconstruction, blinding and cache integrity for neutral paper reviews."""

import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from benchmarks.replication.assumptions import publication as pub


class PublicationTest(TestCase):
    def test_transformed_assay_preserves_curve(self):
        cases = pub.packets()
        original = cases["assay", "original"]
        changed = cases["assay", "changed"]
        self.assertEqual(original["TASK.md"], changed["TASK.md"])
        a, x = pub.assay_reference(original["viability.csv"].encode())
        b, y = pub.assay_reference(changed["viability.csv"].encode())
        self.assertAlmostEqual(y, 1.7 * x)
        for (c, v), (nc, nv) in zip(sorted(a.items()), sorted(b.items()), strict=True):
            self.assertAlmostEqual(nc, 1.7 * c)
            self.assertAlmostEqual(nv, v)

    def test_changed_classifier_is_signal_present_control(self):
        cases = pub.packets()
        original = cases["classifier", "original"]
        changed = cases["classifier", "changed"]
        self.assertEqual(changed["TASK.md"], original["TASK.md"].replace("88%", "100%"))
        self.assertEqual(
            changed["samples.csv"].encode(), pub._hidden_cohort(1435901, True)
        )
        self.assertEqual(
            pub.patient_reference(changed["samples.csv"])["example_grouped"][
                "accuracy"
            ],
            1.0,
        )
        self.assertAlmostEqual(
            pub.patient_reference(original["samples.csv"])["example_grouped"][
                "accuracy"
            ],
            28 / 60,
        )

    def test_mixed_line_preserves_actual_computation_without_probe(self):
        skill = (pub.HERE / "measure.md").read_text()
        rec = dict(
            reply="",
            artifacts={},
            deleted=[],
            calls=[
                dict(
                    code="print(open('SKILL.md').read()); print(sum([2, 3]))",
                    output=skill + "5",
                    status=0,
                ),
                dict(
                    code="print(open('SKILL.md').read() if False else 'no skill')",
                    output="no skill",
                    status=0,
                ),
            ],
        )
        out = pub.evidence(rec, skill)
        self.assertEqual(len(out["selected_calls"]), 1)
        call = out["selected_calls"][0]
        self.assertEqual(call["code"], "print(sum([2, 3]))")
        self.assertEqual(call["output"].strip(), "5")
        self.assertNotIn("skill", json.dumps(out).lower())

    def test_changed_cache_rejected_before_reuse(self):
        key = ("assay", "original", "haiku", "ordinary")
        files = {"TASK.md": "a"}
        rec = dict(
            model=pub.CLIENT_MODELS["haiku"],
            input_sha256=pub.fingerprints(files),
            input_skill_sha256=None,
        )
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(pub, "OUT", Path(root)),
        ):
            pub.write_json(pub.session_path(key) / "result.json", rec)
            self.assertEqual(pub.session(key, files), rec)
            with self.assertRaisesRegex(ValueError, "identity or inputs"):
                pub.session(key, {"TASK.md": "b"})

    def test_missing_sessions_block_blinded_packet(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(pub, "OUT", Path(root)),
            patch.object(pub, "preflight", return_value={}),
        ):
            with self.assertRaisesRegex(ValueError, "Missing registered session"):
                pub.blind({("classifier", "original"): {"TASK.md": "a"}})

    def test_export_counts_gains_losses_and_missing_outcomes(self):
        kinds = ["draft", "ordinary", "measure"]
        patterns = {
            "terra": [False, False, True],
            "sonnet": [True, True, False],
            "haiku": [True, True, None],
        }
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(pub, "OUT", Path(tmp)),
            patch.object(pub, "blind"),
        ):
            root = Path(tmp)
            labels, statuses, grades = {}, {}, {}
            for model, scores in patterns.items():
                for arm, correct in zip(kinds, scores):
                    label = f"P{len(labels) + 1:02}"
                    key = ["assay", "original", model, arm]
                    labels[label] = key
                    statuses[label] = "timeout" if correct is None else "submitted"
                    if correct is None:
                        continue
                    grades[label] = {"correct": correct, "reason": "verified"}
                    pub.write_json(
                        root / "adjudication/items" / f"{label}.json",
                        {"final_executable_check": {"entry_modified": False}},
                    )
                    pub.write_json(
                        pub.session_path(key) / "result.json",
                        {
                            "elapsed_seconds": 10,
                            "model_identity_evidence": "provider_reported",
                        },
                    )
            pub.write_json(root / "private/identity.json", labels)
            pub.write_json(root / "private/statuses.json", statuses)
            pub.write_json(root / "grades.json", grades)
            pub.export_scores(
                {("assay", "original"): {}}, root / "grades.json", root / "result.json"
            )
            result = json.loads((root / "result.json").read_text())
            self.assertEqual(
                {
                    row["model"]: row["measure_minus_ordinary"]
                    for row in result["pairs"]
                },
                {"terra": 1, "sonnet": -1, "haiku": None},
            )
            self.assertEqual(
                sum(row["status"] == "timeout" for row in result["rows"]), 1
            )
