"""The screening rule decides which families are hard enough, unaided, to keep."""
import unittest

from benchmarks.traps2 import screen


class DecideTest(unittest.TestCase):
    def test_third_pass_rejects_at_once(self):
        self.assertEqual(screen.decide(["correct", "trap", "correct", "correct"]), "reject")

    def test_six_failures_keep_even_before_all_eight_ran(self):
        self.assertEqual(screen.decide(["trap"] * 4 + ["other", "missing"]), "keep")

    def test_two_passes_in_eight_keep(self):
        self.assertEqual(screen.decide(["correct", "correct"] + ["trap"] * 6), "keep")

    def test_undecided_until_enough_sessions(self):
        self.assertEqual(screen.decide([]), "pending")
        self.assertEqual(screen.decide(["trap"] * 4), "pending")
        self.assertEqual(screen.decide(["correct", "correct", "trap", "trap", "trap"]), "pending")

    def test_more_than_eight_sessions_is_an_error(self):
        with self.assertRaises(ValueError):
            screen.decide(["trap"] * 9)


class TableTest(unittest.TestCase):
    def rows(self, model, family, outcomes, arm="none", stage="screen"):
        return [{"model": model, "family": family, "arm": arm, "stage": stage, "variant": "L1",
                 "grade": {"outcome": outcome}} for outcome in outcomes]

    def test_decisions_are_per_model_and_family_and_ignore_other_arms(self):
        records = (self.rows("sonnet", "a", ["trap"] * 8) + self.rows("terra", "a", ["correct"] * 3)
                   + self.rows("sonnet", "a", ["correct"] * 4, arm="hint", stage="dev")
                   + self.rows("sonnet", "b", ["trap"] * 4))
        self.assertEqual(screen.decisions(records), {("sonnet", "a"): "keep", ("terra", "a"): "reject",
                                                     ("sonnet", "b"): "pending"})

    def test_kept_lists_pairs_in_order(self):
        records = self.rows("terra", "b", ["trap"] * 6) + self.rows("sonnet", "a", ["other"] * 6)
        self.assertEqual(screen.kept(records), (("sonnet", "a"), ("terra", "b")))

    def test_repairable_needs_three_of_four_hinted_trap_tasks(self):
        self.assertTrue(screen.repairable(["correct", "correct", "correct", "trap"]))
        self.assertFalse(screen.repairable(["correct", "correct", "trap", "trap"]))
        self.assertFalse(screen.repairable(["correct", "correct", "correct"]))


if __name__ == "__main__":
    unittest.main()
