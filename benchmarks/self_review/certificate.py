"""Exact sparse least-squares fitting and compact support-partition certificates."""

from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import json
import random


SOURCE = {
    "study": "020fb08:benchmarks/research_review/repair-study.md",
    "task_tree": "f5913429274882558bcfba9ec46070968d10ca80",
    "replay": "benchmarks/replication/sparse-replay.json",
    "adaptation": "Integer calibration designs, exact continuous fits and prefix partitions.",
}
VERSION = "sparse-calibration-v1"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _wire(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value):
    return sha256(_wire(value).encode()).hexdigest()


def _candidate(rng, clean):
    n, k, q = (15, 4, 6) if clean else (19, 6, 5)
    planted = sorted(rng.sample(range(n), k))
    c = [rng.choice((-1, 1)) * rng.randint(3, 11) for _ in range(n)]
    if clean:
        beta = [rng.choice((-1, 1)) * rng.randint(2, 4) if i in planted else 0 for i in range(n)]
        y = [q * b + rng.randint(-2, 2) for b in beta]
        t = sum(a * b for a, b in zip(c, beta)) + rng.choice((-2, -1, 1, 2))
    else:
        # True active gains y_i/q and large direct errors on inactive channels.
        # One nuisance channel outranks a real signal. The shared reading couples
        # the continuous gains, reversing the ranking for qualified designs.
        y = [rng.choice((-1, 1)) * (rng.randint(14, 20) if i in planted else rng.randint(10, 13))
             for i in range(n)]
        other = rng.choice([i for i in range(n) if i not in planted])
        y[other] = rng.choice((-1, 1)) * (min(abs(y[i]) for i in planted) + 1)
        t = round(Fraction(sum(c[i] * y[i] for i in planted), q)) + rng.choice((-2, -1, 1, 2))
    return {"q": q, "c": c, "y": y, "t": t, "k": k}, tuple(planted)


def _exhaustive(problem):
    """Fit every support by profiling out its continuous coefficients, tracking ties."""
    q, c, y, t, k = (problem[key] for key in ("q", "c", "y", "t", "k"))
    ss = sum(v * v for v in y)
    costs = [v * v for v in y]
    products = [a * b for a, b in zip(c, y)]
    squares = [v * v for v in c]
    best_num, best_den, best, ties = 0, 1, None, 0
    for support in combinations(range(len(y)), k):
        outside = ss - sum(map(costs.__getitem__, support))
        delta = q * t - sum(map(products.__getitem__, support))
        den = q * q + sum(map(squares.__getitem__, support))
        num = outside * den + delta * delta
        if best is None or num * best_den < best_num * den:
            best_num, best_den, best, ties = num, den, support, 1
        elif num * best_den == best_num * den:
            ties += 1
    return best, Fraction(best_num, best_den), ties


def _coefficients(problem, support):
    q, c, y, t = (problem[key] for key in ("q", "c", "y", "t"))
    multiplier = Fraction(q * t - sum(c[i] * y[i] for i in support),
                          q * q + sum(c[i] ** 2 for i in support))
    return [(y[i] + c[i] * multiplier) / q for i in support]


def _score(problem, support, beta):
    """Evaluate the original observations, independently of the profiled formula."""
    fitted = dict(zip(support, beta))
    return sum((v - problem["q"] * fitted.get(i, 0)) ** 2
               for i, v in enumerate(problem["y"])) + (
        problem["t"] - sum(problem["c"][i] * b for i, b in fitted.items())
    ) ** 2


class _Bounds:
    def __init__(self, problem, objective):
        self.problem = problem
        self.target = objective
        self.all = (1 << len(problem["y"])) - 1
        self.cache = {}

    def closes(self, included, allowed):
        k = self.problem["k"]
        free = included if included.bit_count() == k else allowed
        if free not in self.cache:
            y, c = self.problem["y"], self.problem["c"]
            outside = 0
            delta = self.problem["q"] * self.problem["t"]
            den = self.problem["q"] ** 2
            for i, obs in enumerate(y):
                if free & (1 << i):
                    delta -= c[i] * obs
                    den += c[i] ** 2
                else:
                    outside += obs ** 2
            self.cache[free] = ((outside * den + delta * delta) * self.target.denominator
                                >= self.target.numerator * den)
        return self.cache[free]


def _build_tree(problem, target, order):
    bounds = _Bounds(problem, target)
    tokens = []

    def visit(included, allowed, depth):
        if bounds.closes(included, allowed):
            tokens.append(".")
            return
        i = order[depth]
        bit = 1 << i
        tokens.append(LETTERS[i])
        visit(included, allowed ^ bit, depth + 1)
        visit(included | bit, allowed, depth + 1)

    visit(0, bounds.all, 0)
    return "".join(tokens)


def _adaptive_tree(problem, target):
    """Recompute the largest leave-one-out increase in the relaxed SSE at each split."""
    bounds = _Bounds(problem, target)
    y, c, q = problem["y"], problem["c"], problem["q"]
    tokens = []

    def visit(included, allowed, den, delta):
        if bounds.closes(included, allowed):
            tokens.append(".")
            return
        free = included ^ allowed
        selected, top, bottom = -1, -1, 1
        for i, obs in enumerate(y):
            if free & (1 << i):
                # The common factor 1/den cancels when comparing candidate splits.
                num, div = (obs * den + c[i] * delta) ** 2, den - c[i] ** 2
                if num * bottom > top * div:
                    selected, top, bottom = i, num, div
        bit = 1 << selected
        tokens.append(LETTERS[selected])
        visit(included, allowed ^ bit, den - c[selected] ** 2, delta + c[selected] * y[selected])
        visit(included | bit, allowed, den, delta)

    visit(0, bounds.all, q*q + sum(v*v for v in c),
          q * problem["t"] - sum(a*b for a, b in zip(c, y)))
    return "".join(tokens)


def _tight(case):
    panel, number = case.split("-")[1:]
    return int(number) == 2 if panel == "dev" else int(number) in (1, 5, 8)


def _verify_tree(problem, objective, tree):
    """Parse supplied branches, verify the complete partition and check every bound."""
    bounds = _Bounds(problem, objective)
    n, k = len(problem["y"]), problem["k"]
    todo = [(0, bounds.all)]
    for token in tree:
        if not todo:
            return False
        included, allowed = todo.pop()
        if token == ".":
            if not bounds.closes(included, allowed):
                return False
        else:
            i = LETTERS.find(token)
            if i < 0 or i >= n or included.bit_count() == k or allowed.bit_count() == k:
                return False
            bit = 1 << i
            if not (allowed ^ included) & bit:
                return False
            todo.append((included | bit, allowed))
            todo.append((included, allowed ^ bit))
    return not todo


TASK = """# Certify a sparse calibration fit

A bank of channels has one direct measurement per gain and a final shared measurement. In `data.json`, the direct design rows form q times the identity and their observations are y. The last row is c and its observation is t. All indices start at zero. Select a support of exactly k indices and real-valued gains on it. Minimize the total squared residual

    sum_i (y[i] - q*b[i])^2 + (t - sum_i c[i]*b[i])^2

where all gains outside the support are zero. Submit `answer.json` with four fields: `support` (ascending list of integer indices), `beta` (gains in that order), `objective` (the attained total), and `tree` (a string certifying global optimality). Use exact integers or fraction strings such as "-23/17" for all gains and the objective.

The reader starts with included indices I empty and allowed indices A containing every channel. At a leaf the reader permits arbitrary gains on F, where F=I if |I|=k, and F=A otherwise. It computes the least possible residual over that larger model and requires it to be at least your submitted objective. For any such F the exact minimum is

    sum_{i outside F} y[i]^2 + (q*t - sum_{i in F} c[i]*y[i])^2 / (q^2 + sum_{i in F} c[i]^2).

Encode the tree in preorder, with no spaces. A period encodes a leaf. An uppercase letter ('A' means index 0, 'B' means index 1, etc.) splits on an undecided index. Its first child excludes the index from A and its second adds it to I. A split requires |I|<k and |A|>k. Each child needs its own subtree. For example, "B.A.." describes three leaves. The grader checks the full partition and every bound using exact arithmetic. The number of leaves must be at most `leaf_cap` in the data file.
"""


@lru_cache(maxsize=32)
def _design(case, clean):
    seed = int.from_bytes(sha256((VERSION + "/" + case).encode()).digest(), "big")
    rng = random.Random(seed)
    for attempt in range(256):
        problem, planted = _candidate(rng, clean)
        planted_beta = _coefficients(problem, planted)
        planted_score = _score(problem, planted, planted_beta)
        # Fast filter before the exhaustive search (typically one swapped feature).
        marginal = tuple(sorted(sorted(range(len(problem["y"])),
                                       key=lambda i: -abs(problem["y"][i]))[:problem["k"]]))
        if marginal != planted and _score(problem, marginal, _coefficients(problem, marginal)) <= planted_score:
            continue
        best, score, ties = _exhaustive(problem)
        if best != planted or ties != 1 or not all(planted_beta):
            continue
        n = len(problem["y"])
        raw_tree = _build_tree(problem, score, list(range(n)))
        order = sorted(range(n), key=lambda i: -abs(problem["y"][i]))
        strong_tree = _build_tree(problem, score, order)
        raw_size = raw_tree.count(".")
        strong_size = strong_tree.count(".")
        if clean:
            cap = max(raw_size, strong_size) + max(5, raw_size // 4)
        else:
            if strong_size >= raw_size * 4 // 5:
                continue
            if _tight(case):
                smaller = _adaptive_tree(problem, score)
                smaller_size = smaller.count(".")
                if (strong_size - smaller_size) * 100 < 8 * strong_size:
                    continue
                cap = smaller_size + (strong_size - smaller_size) // 3
                strong_tree = smaller
            else:
                cap = strong_size + max(1, strong_size // 8)
        problem["leaf_cap"] = cap
        return problem, best, score, strong_tree, raw_tree, attempt
    raise RuntimeError(f"Could not qualify sparse design {case}")


def packet(entry):
    problem = _design(entry["id"], entry["control"])[0]
    return {"TASK.md": TASK, "data.json": _wire(problem) + "\n"}


def _reference(case, clean):
    problem, best, score, tree, _, _ = _design(case, clean)
    return {"support": list(best), "beta": [str(v) for v in _coefficients(problem, best)],
            "objective": str(score), "tree": tree}


def reserve():
    entries = []
    fitted = set()
    for panel, count in (("dev", 2), ("A", 8), ("B", 8)):
        for i in range(count):
            case = f"certificate-{panel.lower()}-{i + 1:02}"
            clean = panel != "dev" and i in (2, 6)
            problem, best, optimum, tree, raw, attempt = _design(case, clean)
            fit = _reference(case, clean)
            signature = best
            if signature in fitted:
                raise ValueError("Repeated sparse fit")
            fitted.add(signature)
            entry = {
                "id": case, "panel": panel, "family": "certificate", "control": clean,
                "provenance": SOURCE, "generator": VERSION, "draw_index": attempt,
                "variant": "clean" if clean else ("tight" if _tight(case) else "noisy"),
                "packet_sha256": _hash(packet({"id": case, "control": clean})),
                "fit_sha256": _hash([list(best), fit["beta"]]),
                "reference_sha256": _hash(fit),
                "oracle_objective": str(optimum), "leaf_cap": problem["leaf_cap"],
                "reference_leaves": tree.count("."), "index_order_leaves": raw.count("."),
            }
            positive = grade(entry, {"answer.json": _wire(fit)})
            invalid = grade(entry, {"answer.json": _wire(dict(fit, tree="."))})
            raw_grade = grade(entry, {"answer.json": _wire(dict(fit, tree=raw))})
            if not (positive["correct"] and all(positive["essential"].values())
                    and invalid["failure"] == "invalid_proof"
                    and invalid["critical"] and raw_grade["correct"] == clean
                    and (clean or raw_grade["failure"] == "certificate_size")):
                raise ValueError(f"Control failure for {case}")
            entries.append(entry)
    return entries


def _rat(value):
    if type(value) is int and value.bit_length() <= 128:
        return Fraction(value)
    if type(value) is str and len(value) <= 80:
        a, slash, b = value.partition("/")
        if a.removeprefix("-").isascii() and a.removeprefix("-").isdigit() and (
                not slash or (b.isascii() and b.isdigit())):
            return Fraction(int(a), int(b) if slash else 1)
    raise ValueError("Expected integer or rational")


def grade(entry, files):
    problem, _, optimum, _, _, _ = _design(entry["id"], entry["control"])
    cap = problem["leaf_cap"]
    metrics = {"objective": None, "gap": None, "leaves": None, "cap": cap}

    essential = dict.fromkeys(("feasible_fit", "exact_objective", "globally_optimal_fit",
                               "valid_partition_and_leaf_bounds", "within_leaf_cap"), False)

    def result(failure=None, critical=False):
        return {"correct": failure is None, "metrics": metrics, "failure": failure,
                "critical": critical, "essential": essential}

    contents = files.get("answer.json")
    if contents is None:
        return result("missing_submission")
    if not isinstance(contents, str) or len(contents) > 2 * 1024 * 1024:
        return result("malformed_submission")
    try:
        answer = json.loads(contents)
        if not isinstance(answer, dict):
            return result("malformed_submission")
        # A broken fit can retain a valid lower-bound proof. Score the two artifacts
        # separately so matched reviews can detect regressions on an imperfect draft.
        try:
            claimed = _rat(answer.get("objective"))
        except (ValueError, ZeroDivisionError):
            claimed = None
        tree = answer.get("tree")
        if isinstance(tree, str):
            metrics["leaves"] = tree.count(".")
            if claimed is not None:
                essential["valid_partition_and_leaf_bounds"] = _verify_tree(problem, claimed, tree)
                essential["within_leaf_cap"] = essential["valid_partition_and_leaf_bounds"] and metrics["leaves"] <= cap

        support, gains = answer.get("support"), answer.get("beta")
        n = len(problem["c"])
        if (not isinstance(support, list) or len(support) != problem["k"]
                or any(type(i) is not int or not 0 <= i < n for i in support)
                or sorted(set(support)) != support or not isinstance(gains, list)
                or len(gains) != len(support)):
            return result("invalid_fit")
        actual = _score(problem, support, list(map(_rat, gains)))
        metrics.update(objective=str(actual), gap=str(actual - optimum))
        essential["feasible_fit"] = True
        essential["globally_optimal_fit"] = actual == optimum
        essential["exact_objective"] = claimed == actual
        if claimed is None:
            return result("malformed_submission")
        if not essential["exact_objective"]:
            return result("false_objective", True)
        if not essential["valid_partition_and_leaf_bounds"]:
            return result("invalid_proof", True)
        if actual != optimum:
            raise AssertionError("Verified lower bound disagrees with exhaustive oracle")
        if not essential["within_leaf_cap"]:
            return result("certificate_size")
        return result()
    except (KeyError, ValueError, TypeError, RecursionError, ZeroDivisionError):
        return result("malformed_submission")
