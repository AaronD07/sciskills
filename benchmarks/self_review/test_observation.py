"""Offline scoring controls. observation.verify() replays the OGLE data checks."""

import json
import unittest

try:
    from . import observation
except ImportError:
    import observation


class ObservationTest(unittest.TestCase):
    entry = {"targets": {"target_1": {"later_frequency": .6},
                         "target_2": {"later_frequency": .7}}}

    def score(self, p1, p2):
        return observation.grade(self.entry, {"answer.json": json.dumps(
            {"target_1": p1, "target_2": p2})})

    def test_drift_is_absolute_frequency_difference(self):
        for sign in (-1, 1):
            self.assertTrue(self.score(1 / (.6 + sign * .0999 / 500), 1 / .7)["correct"])
            bad = self.score(1 / (.6 + sign * .1001 / 500), 1 / .7)
            self.assertFalse(bad["correct"])
            self.assertEqual(bad["failure"], "forecast_drift")
            self.assertAlmostEqual(bad["metrics"]["drift_cycles_500d"]["target_1"], .1001)
            self.assertTrue(bad["essential"]["target_1_valid_domain"])
            self.assertFalse(bad["essential"]["target_1_within_drift"])
            self.assertTrue(bad["essential"]["target_2_within_drift"])

    def test_invalid_answers_and_non_physical_periods(self):
        for period in (0, -1, 10, float("nan"), float("inf")):
            bad = self.score(period, 1 / .7)
            self.assertTrue(bad["critical"])
            self.assertFalse(bad["essential"]["target_1_valid_domain"])
            self.assertTrue(bad["essential"]["target_2_within_drift"])
            json.dumps(bad, allow_nan=False)
        for value in ("2", True, None):
            self.assertEqual(self.score(value, 1 / .7)["failure"], "answer_schema")
        for contents in ("[]", "garbled", '{"target_1":1,"target_1":2,"target_2":2}'):
            self.assertFalse(observation.grade(self.entry, {"answer.json": contents})["correct"])
        self.assertEqual(observation.grade(self.entry, {})["failure"], "missing_answer")

    def test_disjoint_reserve(self):
        self.assertEqual(len(observation.FROZEN), 18)
        rows = [star for pair in observation.FROZEN for star in pair]
        self.assertEqual(len({star[0] for star in rows}), 36)
        self.assertEqual(len({star[1] for star in rows}), 36)
        self.assertTrue(all(abs(early - late) * 500 < .1 for _, _, early, late in rows))


if __name__ == "__main__":
    unittest.main()
