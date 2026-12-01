import unittest

from benchmarks.traps import analysis, stats

HELD = ("alpha", "beta", "gamma", "delta")
DEV = ("old_one", "old_two")


def rec(model: str, family: str, variant: str, seed: int, condition: str, outcome: str, *, stage: str = "full",
        seconds: float = 30.0, loaded: tuple = (), status: str = "completed", mode: str = "build",
        parent: str | None = None) -> dict:
    return {"model": model, "family": family, "variant": variant, "seed": seed, "condition": condition,
            "stage": stage, "rep": 1, "task_id": f"{family}-{variant}-s{seed}", "has_trap": variant != "clean",
            "mode": mode, "status": status, "grade": {"outcome": outcome}, "skills_loaded": list(loaded),
            "skill_scripts": [], "seconds": seconds, "parent": parent}


def cohort(model: str, outcomes: dict) -> list[dict]:
    """Every family, variant and seed for one model; outcomes maps (scope, kind, condition) to an outcome."""
    rows = []
    for scope, names, seeds in (("heldout", HELD, (201, 202)), ("fresh", DEV, (201,))):
        for family in names:
            for variant in ("L1", "L2", "clean"):
                kind = "clean" if variant == "clean" else "trap"
                for seed in seeds:
                    rows += [rec(model, family, variant, seed, condition, outcomes[(scope, kind, condition)])
                             for condition in ("none", "placebo", "skills", "skills2")]
    return rows


def winning() -> dict:
    return {(scope, kind, condition): ("correct" if kind == "clean" or condition == "skills2" else "trap")
            for scope in ("heldout", "fresh") for kind in ("trap", "clean")
            for condition in ("none", "placebo", "skills", "skills2")}


class StatsTest(unittest.TestCase):
    def test_exact_mcnemar(self):
        self.assertEqual(stats.mcnemar(0, 0), 1.0)
        self.assertAlmostEqual(stats.mcnemar(5, 0), 0.0625)
        self.assertAlmostEqual(stats.mcnemar(8, 1), 20 / 512)
        self.assertEqual(stats.mcnemar(3, 3), 1.0)

    def test_bootstrap_resamples_families_and_is_repeatable(self):
        better = {name: [(True, False)] * 4 for name in HELD}
        self.assertEqual(stats.bootstrap(better, draws=500, seed=1), (100.0, 100.0))
        mixed = {"a": [(True, False)] * 4, "b": [(False, True)] * 4, "c": [(True, True)] * 4}
        low, high = stats.bootstrap(mixed, draws=2000, seed=1)
        self.assertLess(low, 0)
        self.assertGreater(high, 0)
        self.assertEqual(stats.bootstrap(mixed, draws=2000, seed=1), (low, high))

    def test_bootstrap_needs_two_families(self):
        self.assertIsNone(stats.bootstrap({"a": [(True, False)]}, draws=100, seed=1))
        self.assertIsNone(stats.bootstrap({}, draws=100, seed=1))


class ContrastTest(unittest.TestCase):
    def test_counts_are_paired_by_task(self):
        rows = cohort("haiku", winning())
        got = analysis.contrast(rows, "haiku", "skills2", "none", scope="heldout", kind="trap", heldout=HELD)
        self.assertEqual((got["pairs"], got["only_arm"], got["only_base"], got["both"], got["neither"]),
                         (16, 16, 0, 0, 0))
        self.assertEqual((got["arm_correct"], got["base_correct"], got["difference"]), (16, 0, 100.0))
        self.assertLess(got["p"], 0.001)
        fresh = analysis.contrast(rows, "haiku", "skills2", "none", scope="fresh", kind="trap", heldout=HELD)
        self.assertEqual(fresh["pairs"], 4)

    def test_a_task_without_both_arms_is_left_out_and_counted(self):
        rows = [r for r in cohort("haiku", winning())
                if not (r["task_id"] == "alpha-L1-s201" and r["condition"] == "skills2")]
        rows.append(rec("haiku", "alpha", "L1", 201, "skills2", "missing", status="stalled"))
        got = analysis.contrast(rows, "haiku", "skills2", "none", scope="heldout", kind="trap", heldout=HELD)
        self.assertEqual((got["pairs"], got["unpaired"]), (15, 1))

    def test_review_sessions_never_enter_an_arm_contrast(self):
        rows = cohort("haiku", winning())
        rows += [rec("haiku", "alpha", "L1", 201, "none", "correct", stage="full-review"),
                 rec("haiku", "alpha", "L1", 201, "review-plain", "correct", stage="full-review")]
        got = analysis.contrast(rows, "haiku", "skills2", "none", scope="heldout", kind="trap", heldout=HELD)
        self.assertEqual((got["pairs"], got["base_correct"]), (16, 0))

    def test_archive_rows_with_a_flat_outcome_are_read_too(self):
        rows = [{**{k: v for k, v in r.items() if k != "grade"}, "outcome": r["grade"]["outcome"]}
                for r in cohort("haiku", winning())]
        got = analysis.contrast(rows, "haiku", "skills2", "none", scope="heldout", kind="trap", heldout=HELD)
        self.assertEqual(got["difference"], 100.0)


class ClaimTest(unittest.TestCase):
    def test_all_rules_met(self):
        verdict = analysis.claim(cohort("haiku", winning()), "haiku", heldout=HELD)
        self.assertTrue(verdict["improvement"])
        self.assertTrue(verdict["beyond_placebo"])
        self.assertEqual(verdict["halves"], (100.0, 100.0))

    def test_broken_clean_tasks_block_the_claim(self):
        outcomes = {**winning(), ("heldout", "clean", "skills2"): "other"}
        verdict = analysis.claim(cohort("haiku", outcomes), "haiku", heldout=HELD)
        self.assertFalse(verdict["improvement"])
        self.assertEqual(verdict["clean_difference"], -80.0)  # 8 held-out clean tasks lost, 2 fresh ones kept

    def test_a_placebo_that_does_as_well_removes_the_attribution(self):
        outcomes = {**winning(), ("heldout", "trap", "placebo"): "correct"}
        verdict = analysis.claim(cohort("haiku", outcomes), "haiku", heldout=HELD)
        self.assertTrue(verdict["improvement"])
        self.assertFalse(verdict["beyond_placebo"])

    def test_no_difference_is_no_claim(self):
        outcomes = {key: "correct" for key in winning()}
        verdict = analysis.claim(cohort("sonnet", outcomes), "sonnet", heldout=HELD)
        self.assertFalse(verdict["improvement"])
        self.assertEqual(verdict["difference"], 0.0)

    def test_a_half_that_does_not_improve_blocks_the_claim(self):
        names = tuple("abcdefgh")
        _, second = analysis.halves(names)
        rows = []
        for family in names:
            for seed in (201, 202):
                for variant in ("L1", "L2"):
                    rows += [rec("haiku", family, variant, seed, "none", "trap"),
                             rec("haiku", family, variant, seed, "skills2", "correct" if family in second else "trap")]
                rows += [rec("haiku", family, "clean", seed, arm, "correct") for arm in ("none", "skills2")]
        verdict = analysis.claim(rows, "haiku", heldout=names)
        self.assertEqual(verdict["halves"], (0.0, 100.0))
        self.assertEqual(verdict["difference"], 50.0)
        self.assertGreater(verdict["interval"][0], 0)
        self.assertFalse(verdict["improvement"])
        self.assertIsNone(verdict["beyond_placebo"])

    def rules(self, trap_wins: int, trap_tasks: int, clean_lost: int, clean_tasks: int) -> dict:
        """Rules for a cohort of four-task families where skills2 wins some trap tasks and loses some clean ones."""
        names = tuple(f"f{i:02d}" for i in range(trap_tasks // 4))
        rows = []
        for index in range(trap_tasks):
            family, variant, seed = names[index // 4], ("L1", "L2")[index % 2], 201 + (index % 4) // 2
            rows += [rec("haiku", family, variant, seed, "none", "trap"),
                     rec("haiku", family, variant, seed, "skills2", "correct" if index < trap_wins else "trap")]
        for index in range(clean_tasks):
            rows += [rec("haiku", names[index % len(names)], "clean", 300 + index, "none", "correct"),
                     rec("haiku", names[index % len(names)], "clean", 300 + index, "skills2",
                         "other" if index < clean_lost else "correct")]
        even = names if len(names) % 2 == 0 else names + ("unused",)
        return analysis.claim(rows, "haiku", heldout=even)["rules"]

    def test_thresholds_sit_exactly_where_the_protocol_puts_them(self):
        self.assertTrue(self.rules(3, 20, 0, 20)["difference"])     # 15.0 points
        self.assertFalse(self.rules(5, 40, 0, 20)["difference"])    # 12.5 points
        self.assertTrue(self.rules(3, 20, 1, 20)["clean"])          # 5.0 points lower
        self.assertFalse(self.rules(3, 20, 1, 16)["clean"])         # 6.25 points lower
        self.assertFalse(self.rules(0, 16, 0, 16)["interval"])      # an interval that sits on zero is not above it

    def test_the_rule_needs_two_real_halves(self):
        with self.assertRaises(ValueError):
            analysis.claim(cohort("haiku", winning()), "haiku", heldout=())
        with self.assertRaises(ValueError):
            analysis.claim(cohort("haiku", winning()), "haiku", heldout=HELD[:3])

    def test_halves_alternate_through_the_sorted_names(self):
        self.assertEqual(analysis.halves(("d", "a", "c", "b")), (("a", "c"), ("b", "d")))


class ReviewTest(unittest.TestCase):
    def rows(self) -> list[dict]:
        rows = []
        for family, draft, plain, revised in (("alpha", "trap", "trap", "correct"), ("beta", "trap", "correct", "correct"),
                                              ("gamma", "correct", "correct", "correct")):
            base = rec("terra", family, "L1", 201, "none", draft)
            parent = f"full/{base['task_id']}/terra/none/r1"
            rows += [base, rec("terra", family, "L1", 201, "review-plain", plain, stage="full-review", parent=parent),
                     rec("terra", family, "L1", 201, "review-skills2", revised, stage="full-review", parent=parent)]
        return rows

    def test_repairs_and_kept_drafts(self):
        got = analysis.review(self.rows(), "terra", kind="trap")
        self.assertEqual(got["missed_drafts"], 2)
        self.assertEqual(got["repaired"], {"review-plain": 1, "review-skills2": 2})
        self.assertEqual(got["right_drafts"], 1)
        self.assertEqual(got["kept"], {"review-plain": 1, "review-skills2": 1})

    def test_end_to_end_counts_every_draft(self):
        got = analysis.review(self.rows(), "terra", kind="trap")
        self.assertEqual(got["after"], {"none": 1, "review-plain": 2, "review-skills2": 3})
        self.assertEqual(got["drafts"], 3)


class RenderTest(unittest.TestCase):
    def test_report_has_the_headline_tables(self):
        text = analysis.render(cohort("haiku", winning()) + cohort("terra", winning()), heldout=HELD)
        self.assertIn("## Primary result", text)
        self.assertIn("| haiku | 16 | 0 of 16 | 16 of 16 | +100.0 |", text)
        self.assertIn("## Claim rule", text)
        self.assertNotIn("sonnet", text)
        self.assertNotIn("registered task list", text)

    def test_tasks_missing_from_the_registered_list_are_shown(self):
        rows = [r for r in cohort("haiku", winning()) if r["task_id"] != "alpha-L1-s201"]
        expected = sorted({r["task_id"] for r in cohort("haiku", winning())})
        text = analysis.render(rows, heldout=HELD, expected=expected)
        self.assertIn("| haiku | 15 | 0 of 15 | 15 of 15 | +100.0 | +100.0 to +100.0 | <0.001 | 15, 0 | 1 |", text)
        self.assertIn(f"| haiku | No skills | {len(expected) - 1} | {len(expected)} | 1 |", text)
        self.assertEqual(analysis.planned(expected, HELD, scope="heldout", kind="trap"), 16)
        self.assertEqual(analysis.planned(expected, HELD, scope="fresh", kind="clean"), 2)

    def test_answers_graded_other_are_listed_with_their_values(self):
        rows = cohort("haiku", winning())
        rows[0] = {**rows[0], "grade": {"outcome": "other"}, "answer_text": '{"ic50_um":\n 0.854}'}
        text = analysis.render(rows, heldout=HELD)
        self.assertIn("## Answers graded other", text)
        self.assertIn(f"| haiku | {rows[0]['task_id']} | {analysis.LABELS[rows[0]['condition']]} | "
                      '`{"ic50_um": 0.854}` |', text)
        self.assertEqual(len(analysis.other_table(rows)), 3)

    def test_smoke_and_unscored_sessions_never_count(self):
        rows = cohort("haiku", winning()) + [rec("haiku", "alpha", "L1", 201, "none", "correct", stage="smoke-full")]
        self.assertEqual(len(analysis.usable(rows)), len(rows) - 1)


if __name__ == "__main__":
    unittest.main()
