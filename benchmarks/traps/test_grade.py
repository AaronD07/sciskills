import json
import unittest

from benchmarks.traps.grade import grade
from benchmarks.traps.task import band, choice, flag, number


class GradeTest(unittest.TestCase):
    KEY = {"dose": number(1125.0, 6.0, trap=1575.0), "significant": flag(False, trap=True)}

    def outcome(self, answer, key=None):
        text = answer if isinstance(answer, str) or answer is None else json.dumps(answer)
        return grade(key or self.KEY, text)["outcome"]

    def test_all_fields_correct(self):
        self.assertEqual(self.outcome({"dose": 1127.2, "significant": False}), "correct")

    def test_trap_value_is_reported_as_trap(self):
        self.assertEqual(self.outcome({"dose": 1575.3, "significant": False}), "trap")
        self.assertEqual(self.outcome({"dose": 1125.0, "significant": True}), "trap")

    def test_other_wrong_value(self):
        self.assertEqual(self.outcome({"dose": 900, "significant": False}), "other")

    def test_missing_file_or_bad_json(self):
        self.assertEqual(self.outcome(None), "missing")
        self.assertEqual(self.outcome("not json"), "missing")
        self.assertEqual(self.outcome("[1, 2]"), "missing")

    def test_missing_field_counts_as_other(self):
        self.assertEqual(self.outcome({"dose": 1125.0}), "other")

    def test_numbers_as_strings_and_yes_no(self):
        self.assertEqual(self.outcome({"dose": "1125.4", "significant": "no"}), "correct")
        self.assertEqual(self.outcome({"dose": "about 1125", "significant": "false"}), "other")

    def test_bool_is_not_a_number(self):
        self.assertEqual(self.outcome({"dose": True, "significant": False}), "other")

    def test_bands_and_choices(self):
        key = {"accuracy": band(0.30, 0.68, trap=(0.78, 1.0)), "better": choice("A", trap="B")}
        self.assertEqual(self.outcome({"accuracy": 0.5, "better": "a"}, key), "correct")
        self.assertEqual(self.outcome({"accuracy": 0.9, "better": "A"}, key), "trap")
        self.assertEqual(self.outcome({"accuracy": 0.72, "better": "A"}, key), "other")

    def test_clean_field_has_no_trap(self):
        key = {"dose": number(1125.0, 6.0)}
        self.assertEqual(self.outcome({"dose": 1575.0}, key), "other")

    def test_field_detail_is_reported(self):
        detail = grade(self.KEY, json.dumps({"dose": 1575.0, "significant": False}))
        self.assertEqual(detail["fields"], {"dose": "trap", "significant": "correct"})
        self.assertEqual(detail["answer"], {"dose": 1575.0, "significant": False})

    def test_huge_numbers_and_byte_order_marks_do_not_crash(self):
        self.assertEqual(self.outcome('{"dose": 1' + "0" * 400 + ', "significant": false}'), "other")
        self.assertEqual(self.outcome("\ufeff" + json.dumps({"dose": 1125.0, "significant": False})), "correct")

    def test_yes_no_words_only_translate_for_flags(self):
        key = {"verdict": choice("no", trap="yes")}
        self.assertEqual(self.outcome({"verdict": "No"}, key), "correct")
        self.assertEqual(self.outcome({"verdict": "yes"}, key), "trap")

    def test_a_value_on_an_interval_edge_is_inside_despite_float_rounding(self):
        key = {"accuracy": band(0.25, 0.66, trap=(0.78, 1.0))}
        on_edge = 0.6600000000000001   # what a mean of ten fold accuracies can come out as
        self.assertGreater(on_edge, 0.66)
        self.assertEqual(grade(key, json.dumps({"accuracy": on_edge}))["outcome"], "correct")
        self.assertEqual(grade(key, json.dumps({"accuracy": 0.6601}))["outcome"], "other")
        self.assertEqual(grade(key, json.dumps({"accuracy": 0.78 - 1e-12}))["outcome"], "trap")
        self.assertEqual(grade(key, json.dumps({"accuracy": 0.7799}))["outcome"], "other")

    def test_key_must_separate_trap_from_correct(self):
        with self.assertRaises(ValueError):
            number(10.0, 3.0, trap=12.0)


if __name__ == "__main__":
    unittest.main()
