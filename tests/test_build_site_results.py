import gzip
import importlib.util
import json
from pathlib import Path
import unittest

REPO = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_site_results", REPO / "scripts" / "build_site_results.py")
site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)


class TrimTest(unittest.TestCase):
    def test_short_reply_is_kept_whole(self) -> None:
        self.assertEqual(site.trim("  Done.  "), "Done.")
        self.assertEqual(site.trim(None), "")

    def test_long_reply_is_cut_at_a_paragraph_and_marked(self) -> None:
        text = "A" * 70 + "\n\n" + "B" * 200
        self.assertEqual(site.trim(text, limit=100), "A" * 70 + " …")

    def test_reply_without_a_break_is_cut_at_the_limit(self) -> None:
        self.assertEqual(site.trim("C" * 300, limit=100), "C" * 100 + " …")


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with gzip.open(site.SOURCE, "rt", encoding="utf-8") as handle:
            cls.records = json.load(handle)
        cls.data = site.build(cls.records)

    def test_every_task_has_one_session_per_condition(self) -> None:
        seen = {(row["task"], row["condition"]) for row in self.data["sessions"]}
        self.assertEqual(len(self.data["tasks"]), 96)
        self.assertEqual(len(seen), 96 * 4)
        self.assertEqual(len(self.data["sessions"]), 96 * 4)

    def test_requests_do_not_carry_the_answer_file_instruction(self) -> None:
        self.assertFalse(any("answer.json" in task["request"] for task in self.data["tasks"]))

    def test_clean_tasks_have_no_trap_value(self) -> None:
        for task in self.data["tasks"]:
            traps = [field["trap"] for field in task["key"].values()]
            self.assertEqual(any(traps), task["trap"], task["id"])

    def test_counts_that_differ_from_the_published_table_stop_the_build(self) -> None:
        changed = [{**row, "outcome": "trap"} if row["model"] == "haiku" else row for row in self.records]
        with self.assertRaises(ValueError):
            site.build(changed)

    def test_a_missing_session_stops_the_build(self) -> None:
        with self.assertRaises(ValueError):
            site.build(self.records[1:])

    def test_counts_quoted_in_the_page_text_match_the_data(self) -> None:
        import statistics
        page = (site.REPO / "website" / "results.html").read_text(encoding="utf-8")
        trap = {task["id"]: task["family"] for task in self.data["tasks"] if task["trap"]}
        by_task: dict[str, dict[str, dict]] = {}
        for row in self.data["sessions"]:
            by_task.setdefault(row["task"], {})[row["condition"]] = row
        trap_rows = {task: by_task[task] for task in trap}
        none_trap = sum(rows["none"]["outcome"] == "trap" for rows in trap_rows.values())
        skipped = sum("sciskills-start-here" not in rows["skills"]["skills"] for rows in trap_rows.values())
        loaded = sum("sciskills-start-here" in rows["skills2"]["skills"] for rows in trap_rows.values())
        families_all_wrong = [family for family in set(trap.values())
                              if all(row["outcome"] != "correct" for task, rows in trap_rows.items()
                                     if trap[task] == family for row in rows.values())]
        in_those = sum(trap[task] in families_all_wrong for task in trap)
        sound_right = {condition: sum(rows[condition]["outcome"] == "correct" for task, rows in by_task.items()
                                      if task not in trap) for condition in site.CONDITIONS}
        medians = {condition: round(statistics.median(  # from the stored seconds, before the site file rounds them
            row["seconds"] for row in self.records
            if row["model"] == "haiku" and row["stage"] == "full" and row["condition"] == condition
            and row["task_id"] in trap)) for condition in ("none", "skills2")}
        regressions = sum(rows["none"]["outcome"] == "correct" and rows["skills2"]["outcome"] != "correct"
                          for rows in trap_rows.values())
        self.assertEqual((none_trap, skipped, loaded), (36, 16, 64))
        self.assertEqual((len(families_all_wrong), in_those), (4, 10))
        self.assertEqual(set(sound_right.values()), {31})
        self.assertEqual((medians, regressions), ({"none": 19, "skills2": 42}, 1))
        right = {condition: sum(rows[condition]["outcome"] == "correct" for rows in trap_rows.values())
                 for condition in site.CONDITIONS}
        self.assertEqual(right["skills2"] - right["placebo"], 10)
        for phrase in ("In 36 of 64 tasks", "skipped it in 16 of 64 tasks", "all ten tasks were wrong every time",
                       "from 26 right to 37", "went from 38 to 47", "19 seconds without skills and 42",
                       "One task that Haiku got right on its own", "from 11 right to 25"):
            self.assertIn(phrase, page)

    def test_the_file_on_disk_is_current(self) -> None:
        self.assertEqual(site.TARGET.read_text(encoding="utf-8"), site.render(self.data))


if __name__ == "__main__":
    unittest.main()
