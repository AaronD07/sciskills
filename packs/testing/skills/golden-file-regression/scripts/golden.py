"""Record a function's outputs over a set of inputs, then check later versions against them.

    python3 golden.py record model.py:simulate --inputs cases.json --out tests/golden/simulate.json
    python3 golden.py check  model.py:simulate --golden tests/golden/simulate.json --rtol 1e-9 --atol 1e-12
    python3 golden.py diff   old_results.json new_results.json --rtol 1e-6

`cases.json` is a list of cases, each either a list of positional arguments or
{"args": [...], "kwargs": {...}}. Outputs may be numbers, strings, booleans,
None, lists, tuples or dicts of these. NumPy arrays and scalars are converted
with .tolist() / .item() if NumPy is installed. A case that raises is recorded
as that exception, so changed error behaviour is caught too.

`check` reports every case whose output moved by more than the tolerances
(|a - b| <= atol + rtol * |b|, as in numpy.isclose), and where in the output it
moved. Standard library only.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys


def to_plain(value):
    """Convert outputs to JSON-compatible values, keeping NaN and infinity as tagged strings."""
    if hasattr(value, "tolist") and callable(value.tolist):
        value = value.tolist()
    elif hasattr(value, "item") and callable(value.item) and not isinstance(value, (list, dict, str)):
        value = value.item()
    if isinstance(value, float):
        if math.isnan(value):
            return {"__float__": "nan"}
        if math.isinf(value):
            return {"__float__": "inf" if value > 0 else "-inf"}
        return value
    if isinstance(value, (bool, int, str)) or value is None:
        return value
    if isinstance(value, complex):
        return {"__complex__": [to_plain(value.real), to_plain(value.imag)]}
    if isinstance(value, (list, tuple)):
        return [to_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): to_plain(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    raise TypeError(f"cannot record a value of type {type(value).__name__}; return numbers, lists or dicts")


def from_plain(value):
    if isinstance(value, dict) and set(value) == {"__float__"}:
        return float(value["__float__"])
    if isinstance(value, dict) and set(value) == {"__complex__"}:
        real, imag = value["__complex__"]
        return complex(from_plain(real), from_plain(imag))
    if isinstance(value, list):
        return [from_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: from_plain(v) for k, v in value.items()}
    return value


def differences(expected, actual, rtol, atol, path="output"):
    """List of human-readable differences beyond tolerance."""
    if isinstance(expected, bool) or isinstance(actual, bool):
        # True == 1 in Python; a switch between a flag and a number is still a change.
        same = type(expected) is type(actual) and expected == actual
        return [] if same else [f"{path}: expected {expected!r}, got {actual!r}"]
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        e, a = float(expected), float(actual)
        if math.isnan(e) and math.isnan(a):
            return []
        if math.isinf(e) or math.isinf(a) or math.isnan(e) or math.isnan(a):
            return [] if e == a else [f"{path}: expected {e!r}, got {a!r}"]
        if abs(a - e) <= atol + rtol * abs(e):
            return []
        rel = abs(a - e) / abs(e) if e else float("inf")
        return [f"{path}: expected {e!r}, got {a!r} (difference {a - e:.3g}, relative {rel:.3g})"]
    if isinstance(expected, complex) or isinstance(actual, complex):
        e, a = complex(expected), complex(actual)
        return (differences(e.real, a.real, rtol, atol, f"{path}.real") +
                differences(e.imag, a.imag, rtol, atol, f"{path}.imag"))
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return [f"{path}: expected length {len(expected)}, got {len(actual)}"]
        found = []
        for i, (e, a) in enumerate(zip(expected, actual)):
            found += differences(e, a, rtol, atol, f"{path}[{i}]")
        return found
    if isinstance(expected, dict) and isinstance(actual, dict):
        found = [f"{path}: key {k!r} missing" for k in expected if k not in actual]
        found += [f"{path}: unexpected key {k!r}" for k in actual if k not in expected]
        for k in expected:
            if k in actual:
                found += differences(expected[k], actual[k], rtol, atol, f"{path}[{k!r}]")
        return found
    return [] if expected == actual else [f"{path}: expected {expected!r}, got {actual!r}"]


def load_function(spec):
    path, _, name = spec.rpartition(":")
    if not path or not name:
        raise ValueError("give the function as path/to/file.py:function_name")
    module_spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    if module_spec is None:
        raise ValueError(f"cannot load {path}")
    module = importlib.util.module_from_spec(module_spec)
    sys.path.insert(0, str(Path(path).resolve().parent))
    module_spec.loader.exec_module(module)
    function = getattr(module, name, None)
    if not callable(function):
        raise ValueError(f"{path} has no function {name}")
    return function


def normalize_case(case):
    if isinstance(case, dict) and ("args" in case or "kwargs" in case):
        return list(case.get("args", [])), dict(case.get("kwargs", {}))
    if isinstance(case, list):
        return case, {}
    return [case], {}


def run_cases(function, cases):
    results = []
    for case in cases:
        args, kwargs = normalize_case(case)
        try:
            outcome = {"output": to_plain(function(*args, **kwargs))}
        except Exception as exc:  # a recorded behaviour, not a crash of this tool
            outcome = {"raises": type(exc).__name__}
        results.append({"args": to_plain(args), "kwargs": to_plain(kwargs), **outcome})
    return results


def record(spec, cases, out):
    results = run_cases(load_function(spec), cases)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps({"function": spec, "cases": results}, indent=2) + "\n", encoding="utf-8")
    return results


def check(spec, golden_path, rtol=1e-9, atol=0.0):
    golden = json.loads(Path(golden_path).read_text(encoding="utf-8"))
    cases = [{"args": from_plain(c["args"]), "kwargs": from_plain(c["kwargs"])} for c in golden["cases"]]
    current = run_cases(load_function(spec), cases)
    problems = []
    for i, (old, new) in enumerate(zip(golden["cases"], current)):
        label = f"case {i} {old['args']}" + (f" {old['kwargs']}" if old["kwargs"] else "")
        if "raises" in old or "raises" in new:
            if old.get("raises") != new.get("raises"):
                problems.append(f"{label}: expected {old.get('raises') or 'a value'}, got {new.get('raises') or 'a value'}")
            continue
        problems += [f"{label}: {d}" for d in differences(from_plain(old["output"]), from_plain(new["output"]), rtol, atol)]
    return problems, len(current)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("record")
    r.add_argument("function")
    r.add_argument("--inputs", required=True, help="JSON file with a list of cases")
    r.add_argument("--out", required=True)
    c = sub.add_parser("check")
    c.add_argument("function")
    c.add_argument("--golden", required=True)
    d = sub.add_parser("diff", help="compare two JSON result files")
    d.add_argument("old")
    d.add_argument("new")
    for p in (c, d):
        p.add_argument("--rtol", type=float, default=1e-9)
        p.add_argument("--atol", type=float, default=0.0)
    args = parser.parse_args()
    try:
        if args.command == "record":
            cases = json.loads(Path(args.inputs).read_text(encoding="utf-8"))
            results = record(args.function, cases, args.out)
            raised = sum("raises" in r for r in results)
            print(f"Recorded {len(results)} case(s) ({raised} raising) in {args.out}")
            return 0
        if args.command == "check":
            problems, total = check(args.function, args.golden, args.rtol, args.atol)
        else:
            old = from_plain(json.loads(Path(args.old).read_text(encoding="utf-8")))
            new = from_plain(json.loads(Path(args.new).read_text(encoding="utf-8")))
            problems, total = differences(old, new, args.rtol, args.atol), 1
    except (ValueError, OSError, json.JSONDecodeError, TypeError) as exc:
        parser.error(str(exc))
    for problem in problems:
        print(problem)
    print(f"{len(problems)} difference(s) beyond rtol={args.rtol:g}, atol={args.atol:g}"
          + (f" across {total} case(s)" if args.command == "check" else ""))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
