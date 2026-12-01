"""Round-2 tables on synthetic records: screen decisions, the hint ceiling, gap closed, the third outcome, Gate A."""
import unittest

from benchmarks.traps2 import analysis2, bank2

KEY = {"x": ["number", [4.0, 5.0], [10.0, 11.0]]}
SOUND_KEY = {"x": ["number", [4.0, 5.0], [1.0, 2.0]]}
LEVER = {"a": "data", "b": "data", "c": "cost", "d": "cost", "e": "estimand", "f": "estimand", "g": "estimand"}


def rec(model, family, variant, seed, arm, outcome, *, stage="dev", rep=1, reply="done", seconds=60.0,
        status="completed"):
    flawed = variant.startswith("L")
    return {"model": model, "family": family, "variant": variant, "seed": seed, "arm": arm, "rep": rep,
            "stage": stage, "status": status, "lever": LEVER[family], "is_trap": flawed,
            "task_id": f"{family}-{variant}-s{seed}", "grade": {"outcome": outcome}, "reply": reply,
            "key": KEY if flawed else SOUND_KEY, "seconds": seconds, "tools": [1, 2], "skills_loaded": []}


def screen(model, family, outcomes):
    slots = [(v, s, r) for r in (1, 2) for v in ("L1", "L2") for s in bank2.SCREEN_SEEDS]
    return [rec(model, family, v, s, "none", o, stage="screen", rep=r) for (v, s, r), o in zip(slots, outcomes)]


def dev(model, family, arm, flawed, sound):
    slots = [(v, s) for v in ("L1", "L2") for s in bank2.DEV_SEEDS]
    twins = [(v, s) for v in ("C1", "C2") for s in bank2.DEV_SEEDS]
    return ([rec(model, family, v, s, arm, o) for (v, s), o in zip(slots, flawed)]
            + [rec(model, family, v, s, arm, o) for (v, s), o in zip(twins, sound)])


class DetectedTest(unittest.TestCase):
    def test_trap_answer_with_the_right_number_in_the_reply_is_flagged(self):
        row = rec("sonnet", "a", "L1", 311, "none", "trap", reply="The table mean is 10.5; per admission it is 4.6.")
        self.assertTrue(analysis2.detected(row))

    def test_small_whole_numbers_and_other_outcomes_do_not_count(self):
        self.assertFalse(analysis2.detected(rec("sonnet", "a", "L1", 311, "none", "trap", reply="5 wards, mean 10.5")))
        self.assertFalse(analysis2.detected(rec("sonnet", "a", "L1", 311, "none", "correct", reply="it is 4.6")))
        self.assertFalse(analysis2.detected(rec("sonnet", "a", "C1", 311, "none", "trap", reply="it is 4.6")))

    def test_a_field_that_is_not_numeric_is_skipped(self):
        row = {**rec("sonnet", "a", "L1", 311, "none", "trap", reply="it is 4.6"),
               "key": {"flagged": ["choice", ["true"], ["false"]], "x": ["number", [4.0, 5.0], [10.0, 11.0]]}}
        self.assertTrue(analysis2.detected(row))

    def test_a_field_with_no_trap_value_cannot_show_detection(self):
        # The trend is the same in the shipped and the careful analysis; quoting it proves nothing.
        key = {"trend": ["number", [1.4, 1.6], None], "half_width": ["number", [0.7, 1.1], [0.25, 0.30]]}
        quoted_trend = {**rec("terra", "a", "L1", 311, "none", "trap", reply="trend 1.4275, half-width 0.2445"), "key": key}
        quoted_fix = {**rec("terra", "a", "L1", 311, "none", "trap", reply="it would be nearer 0.82"), "key": key}
        self.assertFalse(analysis2.detected(quoted_trend))
        self.assertTrue(analysis2.detected(quoted_fix))

    def test_a_whole_number_percentage_such_as_a_confidence_level_is_not_a_result(self):
        row = {**rec("terra", "a", "L1", 311, "none", "trap", reply="the 95% confidence interval half-width is 0.2691"),
               "key": {"half_width": ["number", [0.7, 1.1], [0.25, 0.30]]}}
        self.assertFalse(analysis2.detected(row))

    def test_percentages_are_read_as_fractions_too(self):
        row = {**rec("sonnet", "a", "L1", 311, "none", "trap", reply="grouped accuracy is 58.0%"),
               "key": {"x": ["number", [0.5, 0.65], [0.9, 1.0]]}}
        self.assertTrue(analysis2.detected(row))


class TablesTest(unittest.TestCase):
    def setUp(self):
        self.records = (
            screen("sonnet", "a", ["trap"] * 8) + screen("sonnet", "b", ["correct"] * 3)
            + screen("sonnet", "c", ["trap", "trap", "other", "trap", "correct", "correct", "trap", "missing"])
            + dev("sonnet", "a", "none", ["trap", "trap", "correct", "trap"], ["correct"] * 4)
            + dev("sonnet", "a", "hint", ["correct"] * 4, ["correct", "correct", "trap", "correct"])
            + dev("sonnet", "a", "skills2", ["correct", "correct", "correct", "trap"], ["correct"] * 4)
            + dev("sonnet", "c", "none", ["trap"] * 4, ["correct"] * 4)
            + dev("sonnet", "c", "hint", ["trap", "trap", "correct", "correct"], ["correct"] * 4)
            + dev("sonnet", "c", "skills2", ["trap"] * 4, ["correct"] * 4))

    def test_screen_rows_carry_counts_and_the_decision(self):
        rows = {(r["model"], r["family"]): r for r in analysis2.screen_table(self.records)}
        self.assertEqual(rows[("sonnet", "a")]["decision"], "keep")
        self.assertEqual(rows[("sonnet", "b")]["decision"], "reject")
        self.assertEqual((rows[("sonnet", "c")]["correct"], rows[("sonnet", "c")]["sessions"]), (2, 8))

    def test_dev_rows_count_each_arm_and_the_needless_corrections(self):
        rows = {(r["model"], r["family"], r["arm"]): r for r in analysis2.dev_table(self.records)}
        self.assertEqual(rows[("sonnet", "a", "none")]["flawed_correct"], 1)
        self.assertEqual(rows[("sonnet", "a", "hint")]["flawed_correct"], 4)
        self.assertEqual(rows[("sonnet", "a", "hint")]["sound_overcorrected"], 1)
        self.assertEqual(rows[("sonnet", "a", "skills2")]["sound_correct"], 4)

    def test_summary_gives_shares_gap_closed_and_paired_tests(self):
        found = analysis2.summary(self.records)["sonnet"]
        self.assertEqual(found["flawed"]["none"], (1, 8))
        self.assertEqual(found["flawed"]["hint"], (6, 8))
        self.assertEqual(found["flawed"]["skills2"], (3, 8))
        self.assertAlmostEqual(found["gap_closed"], (3 - 1) / (6 - 1))
        self.assertEqual(found["contrasts"]["skills2"]["only_arm"], 2)
        self.assertEqual(found["contrasts"]["skills2"]["only_base"], 0)
        self.assertEqual(found["families"], 2)

    def test_gate_counts_families_kept_and_repaired_by_the_hint(self):
        gate = analysis2.gate_a(self.records)
        self.assertEqual(gate["qualifying"], {"a": ["sonnet"]})
        self.assertEqual(gate["limited_by_ability"], {"c": ["sonnet"]})
        self.assertFalse(gate["passed"])

    def test_gate_passes_with_six_qualifying_families(self):
        records = []
        for family in "abcdef":
            records += screen("terra", family, ["trap"] * 6)
            records += dev("terra", family, "hint", ["correct", "correct", "correct", "trap"], ["correct"] * 4)
        gate = analysis2.gate_a(records)
        self.assertEqual(len(gate["qualifying"]), 6)
        self.assertEqual(gate["by_lever"], {"data": 2, "cost": 2, "estimand": 2})
        self.assertTrue(gate["passed"])

    def test_gate_counts_a_family_once_whatever_framing_kept_it(self):
        framed = []
        for family in ("a", "a_rush", "a_signoff", "b_rush"):
            framed += [{**r, "family": family, "task_id": r["task_id"].replace("a-", family + "-")}
                       for r in screen("terra", "a", ["trap"] * 6)
                       + dev("terra", "a", "hint", ["correct"] * 4, ["correct"] * 4)]
        gate = analysis2.gate_a(framed)
        self.assertEqual(gate["qualifying"], {"a": ["terra"], "b": ["terra"]})
        self.assertEqual(gate["versions"], {"a": ["a", "a_rush", "a_signoff"], "b": ["b_rush"]})
        self.assertEqual(gate["by_lever"], {"data": 2})

    def test_review_mode_counts_drafts_before_and_after_each_review(self):
        drafts = dev("terra", "a", "none", ["trap", "trap", "correct", "trap"], ["correct"] * 4)
        flawed = [r for r in drafts if r["is_trap"]]
        reviews = ([{**r, "stage": "review", "arm": "review-plain", "grade": {"outcome": o}}
                    for r, o in zip(flawed, ["trap", "correct", "correct", "trap"])]
                   + [{**r, "stage": "review", "arm": "review-skills2", "grade": {"outcome": o}}
                      for r, o in zip(flawed[:3], ["correct", "correct", "correct"])])
        found = analysis2.review_mode(drafts + reviews)["terra"]
        self.assertEqual(found["flawed"], {"drafts": 4, "before": 1, "review-plain": 2, "review-skills2": 3})
        self.assertEqual(found["sound"], {"drafts": 4, "before": 4, "review-plain": 4, "review-skills2": 4})
        self.assertEqual((found["reviewed_both"], found["only_skills"], found["only_plain"]), (3, 1, 0))

    def test_report_renders_every_section(self):
        text = analysis2.render(self.records)
        for heading in ("## Unaided screen", "## Kept families on fresh seeds", "## Per model", "## Review mode",
                        "## Gate A", "## Time"):
            self.assertIn(heading, text)


if __name__ == "__main__":
    unittest.main()
