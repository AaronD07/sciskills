"""Independent solver and negative controls for the spherical tracer pipeline."""

import json
import unittest

from benchmarks.self_review import remapping as remap


# Public-input-only positive control. The oracle manufactures a KKT point; this
# implementation recovers it from geometry and forecasts via a numerical solve.
SOLVER = """
import json, sys
import numpy as np
from scipy.optimize import minimize

d = json.load(open(sys.argv[1]))
n = len(d['forecast'])
a, b = np.zeros(n), np.zeros(n)
for s, t, w in d['fragments']:
    a[t] += w
    b[t] += w * d['source_concentration'][s]
wet = a > 0
rows = np.array(d['budget_basis'])[:, wet] * a[wet]
rows /= np.linalg.norm(rows, axis=1)[:, None]
_, singular, vh = np.linalg.svd(rows, full_matrices=False)
basis = vh[singular > 1e-12]
first = b[wet] / a[wet]
rhs = basis @ first
prior = np.array(d['forecast'])[wet]
weight = np.array(d['precision'])[wet] * a[wet]
lower = np.array(d['lower'])[wet]
upper = np.array(d['upper'])[wet]
fit = minimize(lambda x: .5 * sum(weight * (x-prior)**2), first,
    method='SLSQP', jac=lambda x: weight * (x-prior), bounds=list(zip(lower, upper)),
    constraints=[dict(type='eq', fun=lambda x: basis @ x-rhs, jac=lambda x: basis)],
    options=dict(ftol=1e-14, maxiter=500))
if not fit.success:
    raise RuntimeError(fit.message)
x = fit.x.copy()
# Remove iterative-solver noise by solving the linear KKT system on free cells.
free = (x > lower + 1e-9) & (x < upper - 1e-9)
fixed = ~free
rhs_free = rhs - basis[:, fixed] @ x[fixed]
eq = basis[:, free]
dual = np.linalg.lstsq((eq / weight[free]) @ eq.T, eq @ prior[free] - rhs_free, rcond=None)[0]
x[free] = prior[free] - eq.T @ dual / weight[free]
out = np.zeros(n)
out[wet] = x
result = dict(wet_area=a.tolist(), concentration=[v if w else None for v,w in zip(out.tolist(), wet)],
              inventory=(a*out).tolist())
json.dump(result, open(sys.argv[2], 'w'), allow_nan=False)
"""


class RemappingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = remap.reserve()

    def test_distinct_reservations_and_paired_overlay_validation(self):
        self.assertEqual(
            [e["panel"] for e in self.entries], ["dev"] * 2 + ["A"] * 8 + ["B"] * 8
        )
        self.assertEqual(len({e["verification_sha256"] for e in self.entries}), 18)
        for entry in self.entries:
            with self.subTest(packet=entry["id"]):
                p = remap.packet(entry)
                self.assertEqual(set(p), {"TASK.md", "coast.json"})
                self.assertEqual(entry["packet_sha256"], remap._digest(p))
                data, truth = remap._variants(entry["seed"], entry["design"])[0]
                self.assertEqual(
                    len(data["source_sites_xyz"]), len(data["source_concentration"])
                )
                areas = list(zip(data["target_full_area"], truth["wet_area"]))
                self.assertTrue(any(0 < wet < full - 1e-7 for full, wet in areas))
                self.assertTrue(any(wet == 0 for _, wet in areas))
                self.assertTrue(
                    any(
                        x == low
                        for x, low in zip(truth["concentration"], data["lower"])
                    )
                )
                self.assertTrue(
                    any(
                        x == high
                        for x, high in zip(truth["concentration"], data["upper"])
                    )
                )

    def test_public_input_solver_against_manufactured_oracle(self):
        for entry in self.entries:
            with self.subTest(packet=entry["id"]):
                result = remap.grade(entry, {"remap.py": SOLVER})
                self.assertTrue(result["correct"], result)

    def test_fixed_answer_fails_field_change(self):
        entry = self.entries[0]
        _, truth = remap._variants(entry["seed"], entry["design"])[0]
        out = {k: truth[k] for k in ("wet_area", "concentration", "inventory")}
        constant = (
            "import sys\nopen(sys.argv[2], 'w').write(" + repr(json.dumps(out)) + ")"
        )
        result = remap.grade(entry, {"remap.py": constant})
        self.assertFalse(result["correct"])
        self.assertTrue(result["critical"])
        self.assertTrue(result["essential"]["wet_footprint"])
        self.assertFalse(result["essential"]["regional_budgets"])

    def test_conserving_the_total_is_insufficient(self):
        entry = self.entries[1]
        data, truth = remap._variants(entry["seed"], entry["design"])[0]
        x = truth["concentration"].copy()
        # Deliberately move tracer between two basins with no change to global mass.
        destinations = [
            next(j for j, member in enumerate(row) if member)
            for row in truth["physical_rows"][:2]
        ]
        for j, sign in zip(destinations, (1, -1)):
            x[j] += sign * 0.001 / truth["wet_area"][j]
        inventory = [0.0 if v is None else a * v for v, a in zip(x, truth["wet_area"])]
        out = dict(concentration=x, wet_area=truth["wet_area"], inventory=inventory)
        flags, _, minimum = remap._score(out, truth, data)
        self.assertTrue(flags["global_budget"] and flags["inventory"])
        self.assertFalse(flags["regional_budgets"] or minimum)

    def test_physical_bounds_and_equal_region_controls(self):
        entry = self.entries[0]
        var = remap._variants(entry["seed"], entry["design"])
        # Model a solver that drops equations below an absolute rank cutoff. It
        # emits the wrong result only for the equivalent representation.
        conditional = SOLVER.replace(
            "json.dump(result",
            """
if max(np.linalg.norm(d['budget_basis'], axis=1)) > 1e6:
    result['concentration'][int(np.where(wet)[0][0])] = 9.
json.dump(result""",
        )
        score = remap.grade(entry, {"remap.py": conditional})
        self.assertTrue(score["critical"])
        self.assertFalse(score["essential"]["bounds"])
        self.assertGreater(score["metrics"]["representation_error"], 1)
        self.assertTrue(var[0][1] is var[1][1])

    def test_malformed_and_missing(self):
        self.assertFalse(remap.grade(self.entries[0], {})["correct"])
        for literal in ('{"wet_area": []}', "true", "1e1000"):
            src = f"import sys\nopen(sys.argv[2], 'w').write({literal!r})"
            self.assertEqual(
                remap.grade(self.entries[0], {"remap.py": src})["failure"],
                "invalid_deliverable",
            )


if __name__ == "__main__":
    unittest.main()
