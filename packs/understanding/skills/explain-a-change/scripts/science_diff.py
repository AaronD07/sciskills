"""Explain what changed scientifically between two versions of an analysis script.

    python3 science_diff.py OLD.py NEW.py                    # static comparison only
    python3 science_diff.py OLD.py NEW.py --run              # also run both and compare outputs
    python3 science_diff.py analysis.py --git HEAD~1 --run   # compare the working copy with a commit

Reports, in this order:
  parameters   module-level constants added, removed or changed (with values)
  functions    functions whose behaviour changed (the code differs after ignoring
               comments, docstrings and formatting), added or removed
  decisions    analytic choices (thresholds, ddof, dropna, seeds, ...) that appear
               or disappear, via the decision-ledger scanner when installed
  outputs      with --run: every `name=value` line printed by either version, with
               the absolute and relative change

A text diff shows what characters changed; this shows what the change does to
the science. --run executes both versions (each in its own folder), so only use
it on code you trust. Standard library only.
"""
import argparse
import ast
import importlib.util
import math
from pathlib import Path
import re
import subprocess
import sys

OUTPUT = re.compile(r"^\s*([A-Za-z_][\w.\-]*)\s*=\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|nan|inf|-inf)\s*$", re.M)


def load_decisions():
    here = Path(__file__).resolve()
    for path in [here.parents[2] / "decision-ledger/scripts/decisions.py"] + \
            list(here.parents[4].glob("*/skills/decision-ledger/scripts/decisions.py")):
        if path.is_file():
            spec = importlib.util.spec_from_file_location("decisions", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    return None


def strip_docstrings(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
    return tree


def constants(tree):
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                out[node.targets[0].id] = ast.unparse(node.value)
    return out


def functions(tree):
    return {n.name: ast.dump(n, annotate_fields=False, include_attributes=False)
            for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def static_diff(old_src, new_src):
    old_tree, new_tree = strip_docstrings(ast.parse(old_src)), strip_docstrings(ast.parse(new_src))
    old_c, new_c = constants(old_tree), constants(new_tree)
    params = []
    for name in sorted(set(old_c) | set(new_c)):
        if name not in old_c:
            params.append({"name": name, "change": "added", "new": new_c[name]})
        elif name not in new_c:
            params.append({"name": name, "change": "removed", "old": old_c[name]})
        elif old_c[name] != new_c[name]:
            params.append({"name": name, "change": "changed", "old": old_c[name], "new": new_c[name]})
    old_f, new_f = functions(old_tree), functions(new_tree)
    funcs = []
    for name in sorted(set(old_f) | set(new_f)):
        if name not in old_f:
            funcs.append({"name": name, "change": "added"})
        elif name not in new_f:
            funcs.append({"name": name, "change": "removed"})
        elif old_f[name] != new_f[name]:
            funcs.append({"name": name, "change": "behaviour may differ"})
    same_code = ast.dump(old_tree) == ast.dump(new_tree)
    decisions = {"added": [], "removed": []}
    tool = load_decisions()
    if tool:
        def keyed(src):
            return {(f["name"], repr(f["value"])): f for f in tool.scan_source(src) if f["kind"] != "parameter"}
        old_d, new_d = keyed(old_src), keyed(new_src)
        decisions["added"] = [new_d[k] for k in new_d if k not in old_d]
        decisions["removed"] = [old_d[k] for k in old_d if k not in new_d]
    return {"parameters": params, "functions": funcs, "decisions": decisions, "only_cosmetic": same_code,
            "decision_tool": bool(tool)}


def run_outputs(path, timeout):
    path = Path(path).resolve()
    done = subprocess.run([sys.executable, path.name], cwd=path.parent, capture_output=True, text=True, timeout=timeout)
    values = {m.group(1): float(m.group(2)) for m in OUTPUT.finditer(done.stdout)}
    return values, (done.stderr.strip().splitlines() or [""])[-1] if done.returncode else None


def compare_outputs(old, new):
    rows = []
    for name in sorted(set(old) | set(new)):
        a, b = old.get(name), new.get(name)
        if a is None or b is None:
            rows.append({"name": name, "old": a, "new": b, "change": "only in one version"})
            continue
        delta = b - a
        rel = delta / abs(a) if a not in (0,) and math.isfinite(a) else None
        rows.append({"name": name, "old": a, "new": b, "delta": delta, "relative": rel,
                     "change": "unchanged" if a == b else "changed"})
    return rows


def git_version(path, rev):
    path = Path(path).resolve()
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path.parent, capture_output=True, text=True)
    if top.returncode:
        raise ValueError("not inside a git repository")
    rel = path.relative_to(Path(top.stdout.strip())).as_posix()
    shown = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=path.parent, capture_output=True, text=True)
    if shown.returncode:
        raise ValueError(f"cannot read {rel} at {rev}")
    return shown.stdout


def render(report):
    out = ["# What changed scientifically", ""]
    if report["static"]["only_cosmetic"]:
        out += ["The code is identical apart from comments, docstrings and formatting.", ""]
    params = report["static"]["parameters"]
    out += ["## Parameters", ""]
    out += [f"- `{p['name']}`: " + ({"changed": f"{p['old']!r} → {p['new']!r}", "added": f"added, {p['new']!r}",
                                      "removed": f"removed (was {p['old']!r})"}[p["change"]]) for p in params] or ["- none changed"]
    out += ["", "## Functions", ""]
    out += [f"- `{f['name']}()`: {f['change']}" for f in report["static"]["functions"]] or ["- no behavioural change in any function"]
    dec = report["static"]["decisions"]
    if dec["added"] or dec["removed"]:
        out += ["", "## Analytic choices written into the code", ""]
        out += [f"- new: `{d['name']}` = `{d['value']}` (line {d['line']}: `{d['code']}`)" for d in dec["added"]]
        out += [f"- gone: `{d['name']}` = `{d['value']}` (was line {d['line']}: `{d['code']}`)" for d in dec["removed"]]
    if "outputs" in report:
        out += ["", "## Outputs", ""]
        for err_name in ("old_error", "new_error"):
            if report.get(err_name):
                out.append(f"- the {err_name.split('_')[0]} version failed: {report[err_name]}")
        for r in report["outputs"]:
            if r["change"] == "changed":
                rel = f" ({100 * r['relative']:+.2f}%)" if r["relative"] is not None else ""
                out.append(f"- `{r['name']}`: {r['old']:g} → {r['new']:g}{rel}")
            elif r["change"] == "unchanged":
                out.append(f"- `{r['name']}`: unchanged at {r['old']:g}")
            else:
                out.append(f"- `{r['name']}`: {'only in the new version' if r['old'] is None else 'only in the old version'}")
    out += ["", "_Ask the person who made the change why each parameter and function changed, and whether the output "
                 "changes are intended._"]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old", type=Path, help="old version, or the current file with --git")
    parser.add_argument("new", type=Path, nargs="?")
    parser.add_argument("--git", metavar="REV", help="compare the file with its version at this git revision")
    parser.add_argument("--run", action="store_true", help="run both versions and compare their name=value outputs")
    parser.add_argument("--timeout", type=float, default=300)
    args = parser.parse_args()
    cleanup = None
    try:
        if args.git:
            new_path = args.old
            # Write the old version beside the new one, so it finds the same data files when run.
            old_path = new_path.resolve().parent / f".science_diff_old_{new_path.name}"
            old_path.write_text(git_version(new_path, args.git), encoding="utf-8")
            cleanup = old_path
        else:
            if not args.new:
                parser.error("give OLD and NEW files, or one file with --git")
            old_path, new_path = args.old, args.new
        old_src = old_path.read_text(encoding="utf-8")
        new_src = new_path.read_text(encoding="utf-8")
        report = {"static": static_diff(old_src, new_src)}
        if args.run:
            old_out, report["old_error"] = run_outputs(old_path, args.timeout)
            new_out, report["new_error"] = run_outputs(new_path, args.timeout)
            report["outputs"] = compare_outputs(old_out, new_out)
    except (ValueError, SyntaxError, OSError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))
    finally:
        if cleanup:
            cleanup.unlink(missing_ok=True)
    print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
