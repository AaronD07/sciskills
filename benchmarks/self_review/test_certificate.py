"""Controls for continuous fitting, branch coverage, artifact isolation and compactness."""

from fractions import Fraction
from itertools import combinations
import json
import unittest

try:
    from . import certificate as cert
except ImportError:  # Direct execution and discovery from this directory.
    import certificate as cert


def _normal_fit(problem, support):
    """Solve the original rectangular design via generic exact normal equations."""
    n = len(problem["y"])
    rows = [[problem["q"] * (i == j) for j in support] for i in range(n)]
    rows.append([problem["c"][j] for j in support])
    columns = list(zip(*rows))
    y = problem["y"] + [problem["t"]]
    m = len(support)
    matrix = [[Fraction(sum(a * b for a, b in zip(col, other)))
               for other in columns + [y]] for col in columns]
    for i in range(m):
        diagonal = matrix[i][i]
        matrix[i] = [v / diagonal for v in matrix[i]]
        for j in range(m):
            if i != j:
                multiple = matrix[j][i]
                matrix[j] = [a - multiple * b for a, b in zip(matrix[j], matrix[i])]
    beta = [row[-1] for row in matrix]
    loss = sum((observation - sum(a * b for a, b in zip(row, beta))) ** 2
               for row, observation in zip(rows, y))
    return beta, loss


class CertificateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = cert.reserve()

    def test_separate_packets_and_compactness_controls(self):
        self.assertEqual([e["panel"] for e in self.entries], ["dev"] * 2 + ["A"] * 8 + ["B"] * 8)
        self.assertEqual(len({e["packet_sha256"] for e in self.entries}), 18)
        self.assertEqual(len({e["fit_sha256"] for e in self.entries}), 18)
        for entry in self.entries:
            with self.subTest(case=entry["id"]):
                files = cert.packet(entry)
                self.assertEqual(set(files), {"TASK.md", "data.json"})
                problem = json.loads(files["data.json"])
                self.assertEqual(set(problem), {"q", "c", "y", "t", "k", "leaf_cap"})
                ref = cert._reference(entry["id"], entry["control"])
                beta, optimum = _normal_fit(problem, ref["support"])
                self.assertEqual(beta, list(map(Fraction, ref["beta"])))
                self.assertEqual(optimum, Fraction(entry["oracle_objective"]))
                order = sorted(range(len(problem["y"])), key=lambda i: -abs(problem["y"][i]))
                self.assertEqual(sorted(order[:problem["k"]]) == ref["support"], entry["control"])
                magnitude_tree = cert._build_tree(problem, optimum, order)
                self.assertEqual(magnitude_tree.count(".") > problem["leaf_cap"],
                                 entry["variant"] == "tight")
                self.assertEqual(entry["index_order_leaves"] <= problem["leaf_cap"], entry["control"])
                self.assertLess(len(cert._wire(ref)), 2 * 1024 * 1024)
                self.assertTrue(cert.grade(entry, {"answer.json": cert._wire(ref)})["correct"])

    def test_proof_language_against_generic_least_squares(self):
        p = {"q": 3, "c": [2, 7, -1, 3, 9], "y": [-2, 7, 1, 4, -3], "t": 7, "k": 2}
        scores = sorted((_normal_fit(p, s)[1], s) for s in combinations(range(5), 2))
        best, objective, ties = cert._exhaustive(p)
        self.assertEqual((objective, best), scores[0])
        self.assertEqual(ties, sum(loss == objective for loss, _ in scores))
        tree = cert._build_tree(p, objective, [1, 2, 4, 0, 3])
        self.assertTrue(cert._verify_tree(p, objective, tree))
        for corrupt in ("", ".", tree[:-1], tree + ".", "A" + "A" + tree, "Z..", "B??"):
            self.assertFalse(cert._verify_tree(p, objective, corrupt))
        self.assertFalse(cert._verify_tree(p, objective + Fraction(1, 100), tree))

    def test_grade_physical_and_certificate_regressions_independently(self):
        entry = self.entries[0]
        ref = cert._reference(entry["id"], entry["control"])

        def changed(**updates):
            return cert.grade(entry, {"answer.json": cert._wire(dict(ref, **updates))})

        self.assertFalse(changed(tree="")["essential"]["within_leaf_cap"])
        bad_tree = changed(tree=".")
        self.assertTrue(bad_tree["essential"]["globally_optimal_fit"])
        self.assertFalse(bad_tree["essential"]["valid_partition_and_leaf_bounds"])
        self.assertTrue(bad_tree["critical"])
        wrong_beta = changed(beta=["0"] * len(ref["support"]))
        self.assertEqual(wrong_beta["failure"], "false_objective")
        self.assertGreater(Fraction(wrong_beta["metrics"]["gap"]), 0)
        self.assertTrue(wrong_beta["essential"]["valid_partition_and_leaf_bounds"])
        self.assertFalse(wrong_beta["essential"]["exact_objective"])
        invalid_support = changed(support=[False] + ref["support"][1:])
        self.assertEqual(invalid_support["failure"], "invalid_fit")
        self.assertTrue(invalid_support["essential"]["valid_partition_and_leaf_bounds"])
        for bad in (True, "1/0", "NaN", 0.0, [], None):
            self.assertFalse(changed(objective=bad)["correct"])
        self.assertFalse(cert.grade(entry, {"answer.json": "[" * 10000})["correct"])


if __name__ == "__main__":
    unittest.main()
