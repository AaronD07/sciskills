"""The project padding adds many neutral files and never touches the task's own files."""
import random
import unittest

from benchmarks.traps2 import project

THEME = project.Theme(title="Ward occupancy study", slug="ward-occupancy", people=("Ines", "Tomas", "Wei"),
                      topics=("Order the new label printer.", "Figure 2 needs larger axis text."),
                      tables=(("occupancy_by_ward", ("ward_code", "beds", "occupied")),
                              ("staffing", ("shift", "nurses", "ratio"))),
                      figures=(("occupancy", "week", "occupied beds"), ("staffing", "shift", "nurses")))
CORE = {"README.md": "# Study\n", "data/stays.csv": "a,b\n1,2\n"}


class PadTest(unittest.TestCase):
    def test_adds_at_least_twenty_files_and_keeps_the_core(self):
        padded = project.pad(CORE, THEME, random.Random(1))
        self.assertGreaterEqual(len(padded) - len(CORE), 20)
        for name, body in CORE.items():
            self.assertEqual(padded[name], body)

    def test_is_reproducible_and_seed_dependent(self):
        self.assertEqual(project.pad(CORE, THEME, random.Random(1)), project.pad(CORE, THEME, random.Random(1)))
        self.assertNotEqual(project.pad(CORE, THEME, random.Random(1)), project.pad(CORE, THEME, random.Random(2)))

    def test_file_names_do_not_depend_on_the_seed(self):
        self.assertEqual(sorted(project.pad(CORE, THEME, random.Random(1))),
                         sorted(project.pad(CORE, THEME, random.Random(2))))

    def test_a_name_collision_with_the_core_is_an_error(self):
        with self.assertRaises(ValueError):
            project.pad({**CORE, "Makefile": "all:\n"}, THEME, random.Random(1))

    def test_python_fillers_compile(self):
        for name, body in project.pad(CORE, THEME, random.Random(1)).items():
            if name.endswith(".py"):
                compile(body, name, "exec")


if __name__ == "__main__":
    unittest.main()
