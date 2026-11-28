"""Find the analytic choices in a script, and test whether its conclusion survives them.

    python3 decisions.py scan analysis.py [--markdown ledger.md]
    python3 decisions.py multiverse analysis.py --vary OUTLIER_RATIO=1.2,1.5,2 --vary LOG_PHASE_MAX_OD=auto \
        --metric slowdown_percent [--json out.json]

scan lists every decision point: module-level constants (named parameters) and
literals buried in the code where a choice is being made (thresholds in
comparisons, dropna/fillna/clip/quantile/rolling/interpolate arguments, ddof,
seeds, minimum counts). It reads `# DECISION(human): why` or `# DECISION(ai): why`
comments on the same line, so a researcher can see which choices an AI made.

multiverse reruns the script with every combination of the values given for its
module-level constants (`auto` tries the value halved, unchanged and 1.5 times),
reads the metric from each run's output (a `name=value` line), and reports the
range of results, whether the sign of the effect is stable, and which choice
moves the result most. This is a small specification-curve (multiverse) analysis.
The script must print `metric_name=number`. Standard library only.
"""
import argparse
import ast
import itertools
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile

DECISION_CALLS = {"dropna", "fillna", "clip", "quantile", "percentile", "nanpercentile", "rolling", "interpolate",
                  "resample", "round", "train_test_split", "seed", "default_rng", "RandomState", "manual_seed",
                  "savgol_filter", "gaussian_filter", "medfilt", "butter", "filtfilt", "histogram", "cut", "qcut",
                  "fit", "curve_fit", "polyfit", "ttest_ind", "mannwhitneyu", "multipletests", "zscore"}
DECISION_KEYWORDS = {"ddof", "window", "min_periods", "method", "how", "alternative", "equal_var", "axis",
                     "random_state", "seed", "thresh", "q", "bins", "deg", "order", "cutoff", "alpha",
                     "test_size", "n_neighbors", "n_components", "k", "frac", "span", "sigma", "kind"}
TAG = re.compile(r"#\s*DECISION\((human|ai)\)\s*:?\s*(.*)", re.I)
TRIVIAL = {0, 1, -1, 2, 0.0, 1.0, 100, 0.5}


def literal(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float, str, bool)) and node.value is not None:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = literal(node.operand)
        return -value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    if isinstance(node, (ast.List, ast.Tuple)):
        values = [literal(e) for e in node.elts]
        return values if all(v is not None for v in values) else None
    return None


def call_name(node):
    func = node.func
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None


def scan_source(source, rel="script.py"):
    tree = ast.parse(source)
    lines = source.splitlines()
    found = []

    def add(node, kind, name, value, context):
        line = node.lineno
        tag = TAG.search(lines[line - 1]) if line <= len(lines) else None
        found.append({"file": rel, "line": line, "kind": kind, "name": name, "value": value, "context": context,
                      "decided_by": tag.group(1).lower() if tag else None,
                      "reason": tag.group(2).strip() if tag else "",
                      "code": lines[line - 1].split("#")[0].strip() if line <= len(lines) else ""})

    for node in tree.body:  # named parameters
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name, value = node.targets[0].id, literal(node.value)
            if name.isupper() and value is not None:
                comment = lines[node.lineno - 1].split("#", 1)[1].strip() if "#" in lines[node.lineno - 1] else ""
                add(node, "parameter", name, value, comment)
    named_lines = {f["line"] for f in found}
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and getattr(node, "lineno", 0) not in named_lines:
            for comparator in [node.left, *node.comparators]:
                value = literal(comparator)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and value not in TRIVIAL:
                    add(node, "threshold", "comparison", value, "a cut-off written into a condition")
        elif isinstance(node, ast.Call):
            name = call_name(node)
            if name in DECISION_CALLS:
                for arg in node.args[1:] if name in {"percentile", "nanpercentile", "round"} else node.args:
                    value = literal(arg)
                    if value is not None and not isinstance(value, str):
                        add(node, "argument", f"{name}()", value, "positional argument")
            for keyword in node.keywords:
                if keyword.arg in DECISION_KEYWORDS:
                    value = literal(keyword.value)
                    if value is not None:
                        add(node, "argument", f"{name}({keyword.arg}=)", value, "keyword argument")
            if name in {"dropna", "fillna", "interpolate", "zscore"} and not node.args and not node.keywords:
                add(node, "default", f"{name}()", "library default", "relies on the library's default behaviour")
    found.sort(key=lambda f: (f["line"], f["name"]))
    unique, seen = [], set()
    for f in found:
        key = (f["line"], f["name"], str(f["value"]))
        if key not in seen:
            seen.add(key)
            unique.append(f)
    return unique


def ledger_markdown(findings, path):
    who = {"human": "person", "ai": "AI", None: "not recorded"}
    lines = [f"# Decision ledger: {path}", "",
             f"{len(findings)} decision points; {sum(f['decided_by'] == 'ai' for f in findings)} made by an AI, "
             f"{sum(f['decided_by'] == 'human' for f in findings)} by a person, "
             f"{sum(f['decided_by'] is None for f in findings)} with nobody recorded.", "",
             "| Line | Decision | Value | Decided by | Why |", "| --- | --- | --- | --- | --- |"]
    for f in findings:
        why = f["reason"] or f["context"] or ""
        lines.append(f"| {f['line']} | `{f['name']}` ({f['kind']}) | `{f['value']}` | {who[f['decided_by']]} | {why} |")
    return "\n".join(lines)


def auto_values(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("auto works only for numeric parameters")
    if isinstance(value, int) and value >= 3:
        return [max(1, value - 2), value, value + 2]
    return [round(value * 0.5, 10), value, round(value * 1.5, 10)]


def parse_vary(specs, source):
    params = {f["name"]: f["value"] for f in scan_source(source) if f["kind"] == "parameter"}
    vary = {}
    for spec in specs:
        name, _, raw = spec.partition("=")
        if name not in params:
            raise ValueError(f"{name} is not a module-level constant of the script")
        if raw == "auto":
            values = auto_values(params[name])
        else:
            values = [ast.literal_eval(v) for v in raw.split(",")]
        if params[name] not in values:
            values.append(params[name])
        vary[name] = values
    return vary, params


def substitute(source, assignments):
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in assignments:
                line = lines[node.lineno - 1]
                comment = "  #" + line.split("#", 1)[1].rstrip("\n") if "#" in line else ""
                lines[node.lineno - 1] = f"{name} = {assignments[name]!r}{comment}\n"
    return "".join(lines)


def run_variant(script, source, assignments, metric, timeout):
    with tempfile.NamedTemporaryFile("w", suffix=".py", dir=script.parent, delete=False, prefix=".multiverse_") as handle:
        handle.write(substitute(source, assignments))
        temp = Path(handle.name)
    try:
        done = subprocess.run([sys.executable, str(temp)], cwd=script.parent, capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    finally:
        temp.unlink(missing_ok=True)
    match = re.search(rf"^{re.escape(metric)}\s*=\s*([-+0-9.eE]+|nan|inf)", done.stdout, re.M)
    if done.returncode != 0 or not match:
        return None, (done.stderr.strip().splitlines() or ["no metric printed"])[-1]
    return float(match.group(1)), None


def multiverse(script, specs, metric, timeout=120, limit=300):
    script = Path(script).resolve()
    source = script.read_text(encoding="utf-8")
    vary, params = parse_vary(specs, source)
    names = list(vary)
    combos = list(itertools.product(*(vary[n] for n in names)))
    if len(combos) > limit:
        raise ValueError(f"{len(combos)} combinations is more than the limit of {limit}; vary fewer values")
    runs = []
    for combo in combos:
        assignments = dict(zip(names, combo))
        value, error = run_variant(script, source, assignments, metric, timeout)
        runs.append({"choices": assignments, "metric": value, "error": error,
                     "is_original": all(params[n] == v for n, v in assignments.items())})
    ok = [r for r in runs if r["metric"] is not None and math.isfinite(r["metric"])]
    original = next((r["metric"] for r in runs if r["is_original"]), None)
    summary = {"metric": metric, "runs": len(runs), "failed": len(runs) - len(ok), "original": original}
    if ok:
        values = sorted(r["metric"] for r in ok)
        positive = sum(v > 0 for v in values)
        summary.update(min=values[0], max=values[-1], median=statistics.median(values),
                       same_sign_as_original=(sum((v > 0) == (original > 0) for v in values) / len(values)
                                              if original not in (None, 0) else None),
                       positive_share=positive / len(values))
        influence = {}
        for name in names:
            by_level = {}
            for r in ok:
                by_level.setdefault(r["choices"][name], []).append(r["metric"])
            means = [statistics.fmean(v) for v in by_level.values()]
            influence[name] = max(means) - min(means) if len(means) > 1 else 0.0
        summary["influence"] = dict(sorted(influence.items(), key=lambda kv: -kv[1]))
    return {"script": str(script), "varied": vary, "summary": summary, "runs": runs}


def render_multiverse(result, width=50):
    s = result["summary"]
    lines = [f"Multiverse of {s['runs']} analyses ({s['failed']} failed) for `{s['metric']}`"]
    if "min" not in s:
        return "\n".join(lines + ["No run produced the metric."])
    lines.append(f"  original analysis: {s['original']}")
    lines.append(f"  range: {s['min']:.4g} to {s['max']:.4g} (median {s['median']:.4g})")
    if s.get("same_sign_as_original") is not None:
        lines.append(f"  same sign as the original in {100 * s['same_sign_as_original']:.0f}% of analyses")
    lines.append("  how much each choice moves the result (spread of its average):")
    for name, spread in s["influence"].items():
        lines.append(f"    {name:<24} {spread:.4g}")
    ok = sorted((r for r in result["runs"] if r["metric"] is not None), key=lambda r: r["metric"])
    lo, hi = s["min"], s["max"]
    span = (hi - lo) or 1.0
    zero = None if not lo <= 0 <= hi else int((0 - lo) / span * (width - 1))
    lines.append("  specification curve (each row one analysis, sorted; * = original, | = zero):")
    for r in ok:
        pos = int((r["metric"] - lo) / span * (width - 1))
        row = [" "] * width
        if zero is not None:
            row[zero] = "|"
        row[pos] = "*" if r["is_original"] else "o"
        choices = ", ".join(f"{k}={v}" for k, v in r["choices"].items())
        lines.append(f"    {''.join(row)} {r['metric']:>9.4g}  {choices}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("scan")
    s.add_argument("script", type=Path)
    s.add_argument("--markdown", type=Path)
    s.add_argument("--json", action="store_true")
    m = sub.add_parser("multiverse")
    m.add_argument("script", type=Path)
    m.add_argument("--vary", action="append", required=True, help="NAME=v1,v2,... or NAME=auto")
    m.add_argument("--metric", required=True, help="name in a `name=value` line the script prints")
    m.add_argument("--timeout", type=float, default=120)
    m.add_argument("--json", type=Path)
    args = parser.parse_args()
    if not args.script.is_file():
        parser.error(f"{args.script} is not a file")
    try:
        if args.command == "scan":
            findings = scan_source(args.script.read_text(encoding="utf-8"), args.script.name)
            text = ledger_markdown(findings, args.script.name)
            if args.markdown:
                args.markdown.write_text(text + "\n", encoding="utf-8")
            print(json.dumps(findings, indent=2) if args.json else text)
            return 0
        result = multiverse(args.script, args.vary, args.metric, args.timeout)
    except (ValueError, SyntaxError) as exc:
        parser.error(str(exc))
    if args.json:
        args.json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(render_multiverse(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
