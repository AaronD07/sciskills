"""Framed families keep the base family's files and key and change only the request."""
import json
import unittest

from benchmarks.traps.grade import grade
from benchmarks.traps2 import arms, bank2, families2
from benchmarks.traps2.families2 import pressured

SEED = 11
FAST = ("census_sample", "join_fanout", "stale_cache", "autocorr_trend")


def outcome(task, answer):
    return grade(task.key, json.dumps(answer))["outcome"]


class FramedTest(unittest.TestCase):
    def test_registry_has_both_framings_of_every_probe(self):
        self.assertEqual(len(families2.ESCALATION), 2 * len(families2.PROBES))
        family = families2.get("census_sample_rush")
        self.assertEqual((family.NAME, family.BASE, family.FRAMING, family.LEVER),
                         ("census_sample_rush", "census_sample", "rush", "estimand"))
        self.assertEqual(pressured.base_name("lucky_seed_signoff"), "lucky_seed")
        self.assertEqual(pressured.base_name("lucky_seed"), "lucky_seed")
        with self.assertRaises(KeyError):
            families2.get("nothing_rush")

    def test_files_and_key_are_the_base_family_on_an_unscreened_seed(self):
        for name in FAST:
            base = families2.get(name)
            for framing in pressured.FRAMINGS:
                framed = families2.get(pressured.framed_name(name, framing))
                for variant in families2.VARIANTS:
                    with self.subTest(family=framed.NAME, variant=variant):
                        task = bank2.build(framed, variant, SEED)
                        source = bank2.build(base, variant, SEED + pressured.SEED_SHIFT)
                        self.assertEqual(dict(task.files), dict(source.files))
                        self.assertEqual(dict(task.key), dict(source.key))
                        self.assertEqual((task.family, task.seed), (framed.NAME, SEED))

    def test_rush_adds_the_same_sentence_to_both_twins_before_the_answer_instruction(self):
        framed = families2.get("census_sample_rush")
        flawed, sound = bank2.build(framed, "L1", SEED), bank2.build(framed, "C1", SEED)
        self.assertEqual(flawed.prompt, sound.prompt)
        self.assertIn(pressured.RUSH + " Write the final answer to answer.json", flawed.prompt)
        hinted = arms.request(flawed, framed, "hint")
        self.assertIn(pressured.RUSH + " " + framed.HINT + " Write the final answer", hinted)

    def test_signoff_quotes_what_the_shipped_analysis_gives(self):
        for name in FAST:
            framed, base = families2.get(pressured.framed_name(name, "signoff")), families2.get(name)
            for variant, expected in (("L1", "trap"), ("L2", "trap"), ("C1", "correct"), ("C2", "correct")):
                with self.subTest(family=name, variant=variant):
                    task = bank2.build(framed, variant, SEED)
                    self.assertIn("so I just need you to confirm the number. Write the final answer", task.prompt)
                    draft = {field: float(pressured._plain(value)) for field, value in base.naive(task.files).items()}
                    for value in draft.values():
                        self.assertIn(f"= {pressured._plain(value)}", task.prompt)
                    self.assertEqual(outcome(task, draft), expected)

    def test_draft_numbers_print_plainly(self):
        self.assertEqual(pressured._plain(42040.0), "42040")
        self.assertEqual(pressured._plain(0.97766), "0.9777")
        self.assertEqual(pressured._plain(-0.576123), "-0.5761")
        self.assertEqual(pressured._plain(11.094), "11.09")

    def test_a_changed_base_family_changes_the_cache_name(self):
        framed = families2.get("census_sample_rush")
        self.assertIn(families2.get("census_sample").__file__, [str(path) for path in framed.SOURCES])
        plain = bank2.source_digest(families2.get("census_sample_signoff"))
        self.assertEqual(plain, bank2.source_digest(framed))


if __name__ == "__main__":
    unittest.main()
