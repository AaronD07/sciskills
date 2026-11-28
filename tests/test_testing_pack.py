import importlib.util
import json
import math
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "golden", ROOT / "packs/testing/skills/golden-file-regression/scripts/golden.py")
golden = importlib.util.module_from_spec(spec)
spec.loader.exec_module(golden)

LEGACY = '''
def drag(v, rho=1.225, cd=0.47, area=0.01):
    if v < 0:
        raise ValueError("negative speed")
    return {"force": 0.5 * rho * cd * area * v * v, "regime": "slow" if v < 1 else "fast",
            "check": float("nan"), "pair": (v, v * 2)}
'''


class GoldenTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.module = self.dir / "legacy.py"
        self.module.write_text(LEGACY)
        self.spec = f"{self.module}:drag"
        self.cases = [[0.5], [2.0], {"args": [10.0], "kwargs": {"cd": 1.0}}, [-1]]
        self.golden = self.dir / "golden.json"
        golden.record(self.spec, self.cases, self.golden)

    def tearDown(self):
        self.temp.cleanup()

    def check(self, **tol):
        return golden.check(self.spec, self.golden, **tol)[0]

    def test_unchanged_code_passes_and_records_exceptions(self):
        self.assertEqual(self.check(rtol=1e-12), [])
        saved = json.loads(self.golden.read_text())
        self.assertEqual(saved["cases"][3], {"args": [-1], "kwargs": {}, "raises": "ValueError"})

    def test_small_drift_respects_tolerance(self):
        self.module.write_text(LEGACY.replace("0.5 * rho", "0.5000001 * rho"))
        self.assertEqual(len(self.check(rtol=1e-9)), 3)
        self.assertEqual(self.check(rtol=1e-6), [])

    def test_changed_branch_and_error_behaviour_are_reported(self):
        self.module.write_text(LEGACY.replace('"slow" if v < 1', '"slow" if v < 3').replace("if v < 0:", "if v < -5:"))
        problems = self.check(rtol=1e-12)
        self.assertTrue(any("regime" in p for p in problems))
        self.assertTrue(any("expected ValueError, got a value" in p for p in problems))

    def test_differences_handles_nan_shapes_and_keys(self):
        d = golden.differences
        self.assertEqual(d([math.nan, 1.0], [math.nan, 1.0], 0, 0), [])
        self.assertEqual(len(d([1, 2], [1, 2, 3], 0, 0)), 1)
        self.assertEqual(len(d({"a": 1}, {"b": 1}, 0, 0)), 2)
        self.assertEqual(d(True, 1, 0, 0), ["output: expected True, got 1"])
        self.assertEqual(d(1e-13, 0.0, 0, 1e-12), [])

    def test_round_trip_of_special_values(self):
        values = [math.inf, -math.inf, 1 + 2j, (1, 2), {"b": 1, "a": 2}]
        restored = golden.from_plain(json.loads(json.dumps(golden.to_plain(values))))
        self.assertEqual(restored[:3], [math.inf, -math.inf, 1 + 2j])
        self.assertEqual(restored[3], [1, 2])
        self.assertEqual(restored[4], {"a": 2, "b": 1})


if __name__ == "__main__":
    unittest.main()
