import importlib.util
import math
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "packs/numerics/skills"
EXAMPLE = ROOT / "examples/numerics"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


units = load("unit_scan", SKILLS / "units-and-dimensions/scripts/unit_scan.py")
oom = load("oom_check", SKILLS / "order-of-magnitude/scripts/oom_check.py")
fp = load("fp_scan", SKILLS / "floating-point-hygiene/scripts/fp_scan.py")
conv = load("convergence", SKILLS / "convergence-testing/scripts/convergence.py")


def scan_source(module, source):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "code.py"
        path.write_text(source)
        return module.scan(path)[0]


class UnitScanTests(unittest.TestCase):
    def rules(self, source):
        return [f["rule"] for f in scan_source(units, source)]

    def test_finds_each_kind_of_mistake(self):
        source = "\n".join([
            "import math",
            "a = t_ms + t_s",
            "b = d_km < d_m",
            "c = math.sin(angle_deg)",
            "heading_deg = math.atan2(y, x)",
            "d = temp_c + temp_k",
            "e = dist_m * 1000",
            "f = launch_ms + flight_time_s(v)",
            "t_s += t_ms",
        ])
        self.assertEqual(self.rules(source), ["mixed-units", "mixed-units", "trig-degrees", "inverse-trig",
                                              "temperature-mix", "magic-factor", "mixed-units", "mixed-units"])

    def test_no_false_alarms_on_ordinary_code(self):
        source = "\n".join([
            "import math",
            "w = foobar + items",
            "ok = math.sin(math.radians(angle_deg))",
            "same = t1_s + t2_s",
            "for i in range(60): pass",
            "x = speed_m_s * time_s",
            "params = items + param",
        ])
        self.assertEqual(self.rules(source), [])

    def test_example_findings(self):
        findings, unparsed = units.scan(EXAMPLE)
        self.assertEqual(unparsed, [])
        self.assertEqual(sorted((f["file"], f["rule"]) for f in findings), [
            ("projectile.py", "magic-factor"), ("projectile.py", "mixed-units"),
            ("projectile.py", "trig-degrees"), ("projectile.py", "trig-degrees")])


class OrderOfMagnitudeTests(unittest.TestCase):
    def top(self, expected, actual):
        result = oom.check(expected, actual)
        return result["verdict"], (result.get("culprits") or [{}])[0].get("explanation", "")

    def test_names_the_likely_factor(self):
        self.assertTrue(self.top(9.8, 0.0098)[1].startswith("1000"))
        self.assertTrue(self.top(300, 5.24)[1].startswith("57.3"))
        self.assertTrue(self.top(100, 360000)[1].startswith("3600"))
        self.assertIn("4.184", self.top(1, 41.84)[1])

    def test_consistent_and_invalid_cases(self):
        self.assertEqual(oom.check(2, 2.1)["verdict"], "consistent")
        self.assertEqual(oom.check(1, -1)["verdict"], "sign")
        self.assertEqual(oom.check(0, 1)["verdict"], "invalid")
        self.assertEqual(oom.check(float("nan"), 1)["verdict"], "invalid")

    def test_near_miss_inside_tolerance_is_reported(self):
        result = oom.check(50, 314.16)
        self.assertEqual(result["verdict"], "consistent")
        self.assertTrue(result["near_misses"][0]["explanation"].startswith("2*pi"))


class FloatScanTests(unittest.TestCase):
    def test_finds_hazards_and_skips_safe_code(self):
        source = "\n".join([
            "import math, numpy as np",
            "a = x == 0.3",
            "b = x != float('nan')",
            "c = x == np.nan",
            "d = math.isclose(x, 0)",
            "e = math.isclose(x, 0, abs_tol=1e-12)",
            "f = np.zeros(3, dtype=np.int32)",
            "g = arr.astype('uint8')",
            "h = np.ones(3, dtype='float32')",
            "i = n == 3",
        ])
        self.assertEqual([f["rule"] for f in scan_source(fp, source)],
                         ["float-equality", "nan-compare", "nan-compare", "isclose-zero",
                          "small-int", "small-int", "low-precision"])


class ConvergenceTests(unittest.TestCase):
    def test_demo_methods_have_their_true_orders(self):
        euler = conv.study(conv.demo_euler, 0.1, 5, expected_order=1, exact=math.exp(-1))
        midpoint = conv.study(conv.demo_midpoint, 0.1, 5, expected_order=2, exact=math.exp(-1))
        self.assertEqual(euler["verdict"], "as-expected")
        self.assertEqual(midpoint["verdict"], "as-expected")
        self.assertAlmostEqual(euler["richardson"], math.exp(-1), places=4)

    def test_without_exact_answer_uses_three_levels(self):
        report = conv.study(conv.demo_midpoint, 0.1, 5, expected_order=2)
        self.assertEqual(report["verdict"], "as-expected")
        self.assertEqual(len(report["observed_orders"]), 3)

    def test_example_cooling_is_first_order(self):
        cooling = load("cooling", EXAMPLE / "cooling.py")
        report = conv.study(cooling.final_temperature_c, 20, 5, expected_order=2, exact=cooling.exact_temperature_c())
        self.assertEqual(report["verdict"], "unexpected")
        self.assertAlmostEqual(report["final_order"], 1.0, places=1)

    def test_rejects_bad_parameters(self):
        with self.assertRaises(ValueError):
            conv.study(conv.demo_euler, 0.1, 2)
        with self.assertRaises(ValueError):
            conv.study(conv.demo_euler, -1, 5)


if __name__ == "__main__":
    unittest.main()
