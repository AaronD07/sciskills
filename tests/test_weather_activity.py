import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import warnings

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = ROOT / "notebooks"
NOTEBOOK = NOTEBOOKS / "weather_visualization.ipynb"
UNIT_SCAN = ROOT / "packs/numerics/skills/units-and-dimensions/scripts/unit_scan.py"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen = load("make_weather_data", NOTEBOOKS / "instructor/make_weather_data.py")
solution = load("weather_solution", NOTEBOOKS / "instructor/weather_solution.py")
prep = load("weather_prep_under_test", NOTEBOOKS / "weather_prep.py")
HAVE_MPL = importlib.util.find_spec("matplotlib") is not None


def code_cells():
    cells = json.loads(NOTEBOOK.read_text())["cells"]
    return [("".join(c["source"]), (c["metadata"].get("tags") or [None])[0])
            for c in cells if c["cell_type"] == "code"]


def run_notebook(fills):
    """Execute the notebook's code cells with `fills` replacing tagged cells; return (namespace, stdout)."""
    if HAVE_MPL:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot  # noqa: F401  import before patch.dict so its restore keeps pyplot
        modules = {}
    else:  # CI has no matplotlib: stub it and skip the figure cells
        pyplot = mock.MagicMock()
        pyplot.subplots.return_value = (mock.MagicMock(), mock.MagicMock())
        modules = {"matplotlib": mock.MagicMock(__version__="stub", pyplot=pyplot), "matplotlib.pyplot": pyplot}
        fills = {k: v for k, v in fills.items() if k not in solution.FIGURES}
    ns, out, cwd = {"__name__": "__main__"}, io.StringIO(), os.getcwd()
    try:
        os.chdir(NOTEBOOKS)
        with mock.patch.dict(sys.modules, modules), mock.patch.object(sys, "path", list(sys.path)), \
                contextlib.redirect_stdout(out), warnings.catch_warnings():
            warnings.filterwarnings("ignore", "FigureCanvasAgg is non-interactive")
            sys.modules.pop("weather_prep", None)
            for i, (source, tag) in enumerate(code_cells()):
                exec(compile(fills.get(tag, source), f"<cell {i} {tag or ''}>", "exec"), ns)
                if HAVE_MPL:
                    ns["plt"].close("all")
    finally:
        os.chdir(cwd)
    return ns, out.getvalue()


class WeatherDataTests(unittest.TestCase):
    def test_data_regenerates_identically(self):
        with tempfile.TemporaryDirectory() as tmp:
            gen.write(gen.apply_gaps(gen.simulate()), tmp)
            for name in ("coast_01.csv", "valley_02.csv", "ridge_03.csv"):
                self.assertEqual((Path(tmp) / name).read_bytes(), (NOTEBOOKS / "data" / name).read_bytes(), name)

    def test_analyst_script_reaches_wrong_recommendation(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            prep.report(prep.load_all(NOTEBOOKS / "data"))
        self.assertIn("Recommendation: COAST-01", out.getvalue())
        self.assertNotAlmostEqual(prep.fahrenheit_to_celsius(32), 0)

    def test_unit_scan_does_not_catch_the_conversion_bug(self):
        # The activity relies on the scanner coming back clean.
        result = subprocess.run([sys.executable, str(UNIT_SCAN), str(NOTEBOOKS / "weather_prep.py")],
                                capture_output=True, text=True)
        self.assertIn("0 finding(s)", result.stdout)


class WeatherNotebookTests(unittest.TestCase):
    def test_notebook_ships_clean_with_a_fill_per_todo(self):
        cells = json.loads(NOTEBOOK.read_text())["cells"]
        self.assertTrue(all(not c.get("outputs") for c in cells if c["cell_type"] == "code"))
        tags = {tag for _, tag in code_cells() if tag}
        self.assertEqual(tags, set(solution.FILLS))

    def test_unsolved_notebook_stops_at_stage_1(self):
        with self.assertRaisesRegex(NotImplementedError, "Stage 1"):
            run_notebook({})

    def test_solved_notebook_recommends_ridge(self):
        core = {k: v for k, v in solution.FILLS.items() if k not in {"heat", "sensitivity", "fig4"}}
        ns, out = run_notebook(core)
        self.assertFalse(ns["analyst_conversion_ok"])
        self.assertEqual(len(ns["shared"]), 80)
        self.assertEqual(ns["final_counts"], {"COAST-01": 4, "RIDGE-03": 1, "VALLEY-02": 37})
        self.assertEqual([(s, t.strftime("%m-%d %H")) for s, t, _ in ns["flags"]],
                         [("RIDGE-03", "06-18 13"), ("RIDGE-03", "06-18 17")])
        for bonus in (1, 2, 3):
            self.assertIn(f"Bonus {bonus} not attempted", out)

    def test_bonus_solutions_run(self):
        ns, out = run_notebook(solution.FILLS)
        self.assertIn("Heat index matches 4 chart values", out)
        verdicts = [line.rsplit("-> ", 1)[1] for line in out.splitlines() if "MIN_HOURS=" in line]
        self.assertEqual(len(verdicts), 24)
        self.assertEqual(set(verdicts), {"RIDGE-03"})


if __name__ == "__main__":
    unittest.main()
