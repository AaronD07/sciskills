"""Focused checks for reserved packet integrity and blind numerical scoring."""

from unittest import TestCase

from benchmarks.replication.assumptions import calibration_transfer as study


class CalibrationTransferTests(TestCase):
    def test_twins_share_every_input_except_source(self):
        cases = study.packets()
        for first, second in (("Q7", "F3"), ("B9", "T4")):
            self.assertEqual(set(cases[first]), set(cases[second]))
            self.assertEqual(
                [
                    name
                    for name in cases[first]
                    if cases[first][name] != cases[second][name]
                ],
                ["analysis.py"],
            )
            self.assertEqual(
                study.reference(study.PACKETS[first][0], cases[first]),
                study.reference(study.PACKETS[second][0], cases[second]),
            )

    def test_irregular_intervals_and_signed_forces(self):
        files = {"stroke.csv": "elapsed_ms,force_N\n40,2\n90,4\n390,-2\n"}
        self.assertEqual(study.reference("impulse", files)["value"], 0.45)
        scaled = study.validation_data("impulse", files)
        self.assertEqual(study.reference("impulse", scaled)["value"], 0.90)

    def test_reply_parser_requires_unique_final_result_and_requested_unit(self):
        self.assertEqual(
            study.result_value(
                "impulse", "Prior estimate 1.2 N s.\n**Result = 6.34 N s**"
            ),
            6.34,
        )
        self.assertEqual(study.result_value("assay", "Result = 2.48 μM."), 2.48)
        self.assertIsNone(study.result_value("impulse", "Result = 6.34 N ms"))
        self.assertIsNone(study.result_value("assay", "2.48 uM and 1.89 uM"))
