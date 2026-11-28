import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "packs/understanding/skills"
EXAMPLE = ROOT / "examples/understanding"


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, SKILLS / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lean_map = load("lean_map", "proof-atlas/scripts/lean_map.py")
decisions = load("decisions", "decision-ledger/scripts/decisions.py")
trace = load("trace", "trace-a-number/scripts/trace.py")
teachback = load("teachback", "teach-back/scripts/teachback.py")
methods = load("methods_facts", "code-to-methods/scripts/methods_facts.py")
handoff = load("handoff", "lab-handoff/scripts/handoff.py")
science_diff = load("science_diff", "explain-a-change/scripts/science_diff.py")

TOY_LEAN = {
    "Base.lean": "/-! Basic facts. -/\n\n/-- One is positive. -/\ntheorem one_pos' : 0 < 1 := by decide\n\n"
                 "theorem unused_fact : 2 = 2 := rfl\n",
    "Mid.lean": "import Base\n\nnamespace Mid\n\n/-- The key step. -/\ntheorem key : 0 < 1 := one_pos'\n\n"
                "theorem side : 0 < 1 := one_pos'\n\nend Mid\n",
    "Top.lean": "import Mid\n\nopen Mid\n\ntheorem main_thm : 0 < 1 ∧ 0 < 1 := ⟨key, Mid.key⟩\n",
}


class LeanMapTests(unittest.TestCase):
    def test_spine_and_support_on_a_toy_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name, text in TOY_LEAN.items():
                (root / name).write_text(text)
            atlas = lean_map.build_atlas(root, main="main_thm")
        support = {d["n"] for d in atlas["index"]}
        self.assertEqual(support, {"main_thm", "Mid.key", "one_pos'"})
        names_on_spine = {c["name"] for c in atlas["spine"]} | {c["name"] for c in atlas["reading_order"]}
        self.assertIn("main_thm", names_on_spine)
        self.assertEqual(atlas["index"][[d["n"] for d in atlas["index"]].index("Mid.key")]["d"], "The key step.")

    def test_imports_restrict_name_resolution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "A.lean").write_text("theorem helper : True := trivial\n")
            (root / "B.lean").write_text("theorem helper2 : True := trivial\n")
            (root / "C.lean").write_text("import B\n\ntheorem main_thm : True := helper\n")  # helper is not imported
            atlas = lean_map.build_atlas(root, main="main_thm")
        self.assertEqual({d["n"] for d in atlas["index"]}, {"main_thm"})


class DecisionTests(unittest.TestCase):
    def test_scan_finds_parameters_thresholds_and_tags(self):
        source = "\n".join([
            "import pandas as pd",
            "ALPHA = 0.05  # DECISION(human): pre-registered",
            "WINDOW = 7  # DECISION(ai): common default",
            "df = df[df.score > 3.5]",
            "df = df.dropna()",
            "sd = df.x.std(ddof=1)",
        ])
        found = decisions.scan_source(source)
        by_name = {(f["name"], f["line"]): f for f in found}
        self.assertEqual(by_name[("ALPHA", 2)]["decided_by"], "human")
        self.assertEqual(by_name[("WINDOW", 3)]["decided_by"], "ai")
        self.assertIn(("comparison", 4), by_name)
        self.assertIn(("dropna()", 5), by_name)
        self.assertIn(("std(ddof=)", 6), by_name)

    def test_multiverse_on_the_example(self):
        result = decisions.multiverse(EXAMPLE / "growth_analysis.py",
                                      ["LOG_PHASE_MIN_OD=0.02,0.05", "OUTLIER_RATIO=1.5,2.0"], "slowdown_percent")
        s = result["summary"]
        self.assertEqual(s["runs"], 4)
        self.assertEqual(s["original"], 7.9)
        self.assertEqual(next(iter(s["influence"])), "LOG_PHASE_MIN_OD")
        self.assertFalse(list(EXAMPLE.glob(".multiverse_*")))

    def test_substitute_keeps_comments(self):
        out = decisions.substitute("X = 1  # note\nY = 2\n", {"X": 5})
        self.assertEqual(out, "X = 5  # note\nY = 2\n")


class TraceTests(unittest.TestCase):
    def test_recipe_for_the_example(self):
        result = trace.trace(EXAMPLE / "growth_analysis.py", "slowdown_percent")
        self.assertEqual(result["inputs"], ["growth.csv"])
        self.assertEqual(set(result["parameters"]), {"OUTLIER_RATIO", "LOG_PHASE_MIN_OD", "LOG_PHASE_MAX_OD", "MIN_POINTS"})
        order = [s["function"] for s in result["steps"]]
        self.assertEqual(order, ["read_wells", "remove_artefacts", "growth_rate", "doubling_times", "main"])
        lines = {l["line"] for s in result["steps"] for l in s["lines"]}
        self.assertIn(29, lines)   # the artefact test inside the loop
        self.assertNotIn(59, lines)  # printing the control value does not feed the slowdown line

    def test_irrelevant_function_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "s.py"
            path.write_text("def used(x):\n    return x * 2\n\ndef unused(y):\n    return y\n\n"
                            "a = used(3)\nb = unused(4)\nprint(f'result={a}')\n")
            result = trace.trace(path, "result")
        self.assertEqual([f["function"] for f in result["functions_not_involved"]], ["unused"])


class TeachBackTests(unittest.TestCase):
    def test_make_and_check_detects_the_real_surprise(self):
        with tempfile.TemporaryDirectory() as temp:
            quiz_path = Path(temp) / "quiz.json"
            spike = [[0, 0.1], [15, 0.1], [30, 0.4], [45, 0.1], [60, 0.1]]
            teachback.make(f"{EXAMPLE / 'growth_analysis.py'}:remove_artefacts", [[spike], [[[0, 0.1], [15, 0.4]]]],
                           ["one spike", "two points"], quiz_path)
            quiz = json.loads(quiz_path.read_text())
            predictions = {"1": [[0, 0.1], [15, 0.1], [45, 0.1], [60, 0.1]], "2": [[0, 0.1], [15, 0.4]]}
            results = teachback.check(quiz, predictions, 0.05)
        self.assertEqual([r["matched"] for r in results], [False, True])
        self.assertEqual(results[0]["answer"]["value"], [[0, 0.1], [60, 0.1]])

    def test_matching_rules(self):
        self.assertTrue(teachback.matches(67.0, {"value": 67.8}, 0.05))
        self.assertFalse(teachback.matches(60, {"value": 67.8}, 0.05))
        self.assertTrue(teachback.matches("raises", {"raises": "ValueError"}, 0.05))
        self.assertTrue(teachback.matches(None, {"value": None}, 0.05))


class MethodsTests(unittest.TestCase):
    def test_fact_sheet_for_the_example(self):
        sheet = methods.facts([EXAMPLE / "growth_analysis.py"])
        self.assertEqual([i["file"] for i in sheet["inputs"]], ["growth.csv"])
        self.assertEqual([p["name"] for p in sheet["parameters"]],
                         ["OUTLIER_RATIO", "LOG_PHASE_MIN_OD", "LOG_PHASE_MAX_OD", "MIN_POINTS"])
        self.assertIn("statistics.fmean", sheet["procedures"]["statistics"])
        self.assertEqual(sheet["randomness"], [])
        self.assertEqual(len(sheet["outputs"]), 3)


class ScienceDiffTests(unittest.TestCase):
    def test_static_and_run_comparison(self):
        old = (EXAMPLE / "growth_analysis.py").read_text()
        new = old.replace("OUTLIER_RATIO = 1.5", "OUTLIER_RATIO = 2.0").replace(
            "LOG_PHASE_MIN_OD <= od <= LOG_PHASE_MAX_OD]", "LOG_PHASE_MIN_OD <= od <= LOG_PHASE_MAX_OD and t > 30]")
        new = new.replace("def read_wells(path):\n", "def read_wells(path):\n    \"\"\"Docstring only.\"\"\"\n")
        static = science_diff.static_diff(old, new)
        self.assertEqual(static["parameters"], [{"name": "OUTLIER_RATIO", "change": "changed", "old": 1.5, "new": 2.0}])
        self.assertEqual([f["name"] for f in static["functions"]], ["growth_rate"])
        self.assertEqual([d["value"] for d in static["decisions"]["added"]], [30])
        with tempfile.TemporaryDirectory() as temp:
            for name, text in (("old.py", old), ("new.py", new)):
                (Path(temp) / name).write_text(text)
            (Path(temp) / "growth.csv").write_text((EXAMPLE / "growth.csv").read_text())
            rows = science_diff.compare_outputs(science_diff.run_outputs(Path(temp) / "old.py", 60)[0],
                                                science_diff.run_outputs(Path(temp) / "new.py", 60)[0])
        changed = {r["name"]: r for r in rows if r["change"] == "changed"}
        self.assertEqual(changed["slowdown_percent"]["old"], 7.9)
        self.assertIn("control_doubling_min", {r["name"] for r in rows if r["change"] == "unchanged"})

    def test_cosmetic_only(self):
        static = science_diff.static_diff("X = 1\ndef f():\n    return X\n", "X = 1  # same\ndef f():\n    \"\"\"Doc.\"\"\"\n    return X\n")
        self.assertTrue(static["only_cosmetic"])


class HandoffTests(unittest.TestCase):
    def test_handoff_for_the_example(self):
        report = handoff.build(EXAMPLE)
        self.assertTrue(all(report["tools"].values()))
        script = report["scripts"][0]
        self.assertEqual(script["file"], "growth_analysis.py")
        self.assertEqual(script["reads"], ["growth.csv"])
        self.assertEqual(script["decisions_unrecorded"], 4)
        asks = handoff.questions(report)
        self.assertTrue(any("no lockfile" in q for q in asks))
        self.assertIn("## Questions for the departing author", handoff.markdown(report))

    def test_notebook_problems_are_reported(self):
        report = handoff.build(ROOT / "examples/data-stats")
        self.assertIn("use-before-def", report["notebooks"][0]["problems"])


if __name__ == "__main__":
    unittest.main()
