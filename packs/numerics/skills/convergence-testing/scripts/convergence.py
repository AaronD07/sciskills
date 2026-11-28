"""Measure how fast a numerical method converges as its resolution is refined.

As a command, on a function in your own code that takes a step size and returns a number:

    python3 convergence.py path/to/model.py:energy_at --h 0.1 --levels 5 --expected-order 2
    python3 convergence.py path/to/model.py:energy_at --h 0.1 --exact 1.2345
    python3 convergence.py --demo

As a library:

    from convergence import study
    report = study(lambda h: integrate(f, 0, 1, h), h=0.1, levels=5, expected_order=2)

With a known exact answer the observed order between two levels is
log(|e(h)| / |e(h/r)|) / log(r). Without one, it uses three consecutive levels:
log(|f(h) - f(h/r)| / |f(h/r) - f(h/r^2)|) / log(r). The Richardson estimate
f(h/r) + (f(h/r) - f(h)) / (r^p - 1) uses the observed order p.

A method is behaving as designed when the observed order settles near its
theoretical order as h shrinks. An order that drifts, or never settles, usually
means a bug (a boundary treated at lower order, a time step used inconsistently)
or that h is not yet small enough. Standard library only.
"""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys


def observed_orders(values, ratio, exact=None):
    if exact is not None:
        errors = [abs(v - exact) for v in values]
        return [math.log(a / b) / math.log(ratio) if a > 0 and b > 0 else None
                for a, b in zip(errors, errors[1:])]
    diffs = [abs(b - a) for a, b in zip(values, values[1:])]
    return [math.log(a / b) / math.log(ratio) if a > 0 and b > 0 else None
            for a, b in zip(diffs, diffs[1:])]


def study(f, h, levels=5, ratio=2.0, expected_order=None, exact=None, tolerance=0.25):
    """Run f at h, h/ratio, ... and report observed orders and a verdict."""
    if levels < (2 if exact is not None else 3):
        raise ValueError("need at least 3 levels (2 with a known exact answer)")
    if h <= 0 or ratio <= 1:
        raise ValueError("h must be positive and ratio greater than 1")
    steps = [h / ratio ** k for k in range(levels)]
    values = [float(f(step)) for step in steps]
    if not all(math.isfinite(v) for v in values):
        return {"steps": steps, "values": values, "verdict": "invalid", "message": "a level produced a non-finite value"}
    orders = observed_orders(values, ratio, exact)
    last = next((o for o in reversed(orders) if o is not None), None)
    report = {"steps": steps, "values": values, "observed_orders": orders, "ratio": ratio,
              "final_order": last, "expected_order": expected_order, "exact": exact}
    if last is None:
        report.update(verdict="unresolved", message="successive results are identical; nothing to measure "
                      "(exact for this case, or the change is below rounding)")
        return report
    if last and last > 0:
        report["richardson"] = values[-1] + (values[-1] - values[-2]) / (ratio ** last - 1)
    settled = [o for o in orders[-2:] if o is not None]
    drift = max(settled) - min(settled) if len(settled) == 2 else 0.0
    if expected_order is None:
        report.update(verdict="measured", message=f"observed order about {last:.2f}")
    elif abs(last - expected_order) <= tolerance and drift <= tolerance:
        report.update(verdict="as-expected", message=f"observed order {last:.2f}, expected {expected_order}")
    else:
        why = "still drifting; try smaller steps" if drift > tolerance else "settled at a different order"
        report.update(verdict="unexpected", message=f"observed order {last:.2f}, expected {expected_order} ({why})")
    return report


def load(spec):
    path, _, name = spec.rpartition(":")
    if not path or not name:
        raise ValueError("give the function as path/to/file.py:function_name")
    module_spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    if module_spec is None:
        raise ValueError(f"cannot load {path}")
    module = importlib.util.module_from_spec(module_spec)
    sys.path.insert(0, str(Path(path).resolve().parent))
    module_spec.loader.exec_module(module)
    if not callable(getattr(module, name, None)):
        raise ValueError(f"{path} has no function {name}")
    return getattr(module, name)


def demo_euler(h):
    """Forward Euler for y' = -y, y(0) = 1, evaluated at t = 1 (first order)."""
    y, steps = 1.0, round(1 / h)
    for _ in range(steps):
        y += h * -y
    return y


def demo_midpoint(h):
    """Explicit midpoint (RK2) for the same problem (second order)."""
    y, steps = 1.0, round(1 / h)
    for _ in range(steps):
        y += h * -(y + 0.5 * h * -y)
    return y


def render(name, report):
    lines = [f"{name}: {report['verdict'].upper()}: {report['message']}",
             "  step h        value              observed order"]
    orders = [None] * (len(report["values"]) - len(report.get("observed_orders", []))) + report.get("observed_orders", [])
    for step, value, order in zip(report["steps"], report["values"], orders):
        lines.append(f"  {step:<12.6g}  {value:<18.12g} {'' if order is None else f'{order:.3f}'}")
    if "richardson" in report:
        lines.append(f"  Richardson estimate: {report['richardson']:.12g}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("function", nargs="?", help="path/to/file.py:function taking a step size")
    parser.add_argument("--h", type=float, default=0.1, help="coarsest step size")
    parser.add_argument("--levels", type=int, default=5)
    parser.add_argument("--ratio", type=float, default=2.0, help="refinement ratio between levels")
    parser.add_argument("--expected-order", type=float)
    parser.add_argument("--exact", type=float, help="exact answer, if known")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--demo", action="store_true", help="Euler and midpoint methods on y' = -y")
    args = parser.parse_args()
    if args.demo:
        for name, f, order in (("Euler", demo_euler, 1), ("midpoint", demo_midpoint, 2)):
            report = study(f, 0.1, 5, 2.0, expected_order=2, exact=math.exp(-1))
            print(render(f"{name} (claimed order 2, true order {order})", report))
        return 0
    if not args.function:
        parser.error("give a function, or --demo")
    try:
        report = study(load(args.function), args.h, args.levels, args.ratio, args.expected_order, args.exact)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2) if args.json else render(args.function, report))
    return 0 if report["verdict"] in {"as-expected", "measured"} else 1


if __name__ == "__main__":
    sys.exit(main())
