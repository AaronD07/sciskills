"""Explain where a number in a script's output comes from.

    python3 trace.py analysis.py slowdown_percent          # a name printed as name=value, or a variable
    python3 trace.py analysis.py treated --json

Finds the statement that produces the number, then walks backwards through the
code (static backward slicing, across the script's own functions) to list:
  - the input files and the columns read from them
  - the parameters (module-level constants) it depends on, with their values
  - every line that contributes, grouped by function, in the order they run
  - the lines that do NOT affect it, so a reader knows what to skip

It reads the code without running it. Dynamic features (eval, getattr with
computed names, data-dependent dispatch) are not followed; the recipe is a
guide to read, not a proof. Standard library only.
"""
import argparse
import ast
import json
from pathlib import Path
import re
import sys

READERS = {"open", "read_csv", "read_table", "read_excel", "read_parquet", "load", "loadtxt", "genfromtxt",
           "read_json", "read_hdf", "Dataset", "open_dataset", "imread", "read_fwf", "Fasta", "fromfile"}


def names_loaded(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def names_stored(node):
    stored = set()
    targets = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
        targets = [node.target]
    elif isinstance(node, (ast.For, ast.AsyncFor)):
        targets = [node.target]
    elif isinstance(node, (ast.With, ast.AsyncWith)):
        targets = [item.optional_vars for item in node.items if item.optional_vars is not None]
    for target in targets:
        stored |= {n.id for n in ast.walk(target) if isinstance(n, ast.Name)}
    # Mutating calls (x.append(...), x.setdefault(...)) also define x.
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute):
        base = node.value.func.value
        while isinstance(base, (ast.Attribute, ast.Subscript, ast.Call)):
            base = base.value if not isinstance(base, ast.Call) else base.func
            if isinstance(base, ast.Attribute):
                base = base.value
        if isinstance(base, ast.Name):
            stored.add(base.id)
    if isinstance(node, (ast.AugAssign,)):
        stored |= names_loaded(node.target)
    return stored


def calls_in(node):
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            if isinstance(n.func, ast.Name):
                out.add(n.func.id)
    return out


def header_only(node):
    """The part of a compound statement evaluated before its body (condition, iterable, context)."""
    if isinstance(node, (ast.If, ast.While)):
        return node.test
    if isinstance(node, (ast.For, ast.AsyncFor)):
        return node.iter
    if isinstance(node, (ast.With, ast.AsyncWith)):
        return ast.Tuple(elts=[i.context_expr for i in node.items], ctx=ast.Load())
    return None


def slice_block(stmts, needed):
    """Backward slice of a statement list. Returns (kept statements, names still needed at block entry)."""
    kept = []
    for stmt in reversed(stmts):
        body = getattr(stmt, "body", None)
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)):
            continue
        if body is not None and not isinstance(stmt, (ast.FunctionDef, ast.ClassDef)):
            inner_needed = set(needed)
            inner_kept = []
            for block in (stmt.body, getattr(stmt, "orelse", []), getattr(stmt, "finalbody", [])):
                # Loops can feed themselves: iterate to a fixed point.
                for _ in range(3):
                    k, n = slice_block(block, inner_needed | needed)
                    if n <= inner_needed:
                        break
                    inner_needed |= n
                inner_kept += k
            for handler in getattr(stmt, "handlers", []):
                k, n = slice_block(handler.body, needed)
                inner_kept += k
                inner_needed |= n
            defines = names_stored(stmt)
            if inner_kept or defines & needed:
                kept.extend(reversed(inner_kept))  # reversed back below, so nested lines stay in order
                kept.append(stmt)
                header = header_only(stmt)
                needed = (needed - (defines if not inner_kept else set())) | inner_needed | (
                    names_loaded(header) if header is not None else set())
            continue
        defines = names_stored(stmt)
        if isinstance(stmt, ast.Return):
            kept.append(stmt)
            needed |= names_loaded(stmt)
        elif defines & needed:
            kept.append(stmt)
            needed = (needed - (defines if isinstance(stmt, ast.Assign) else set())) | names_loaded(stmt)
    return list(reversed(kept)), needed


def flatten(stmts):
    out = []
    for s in stmts:
        out.append(s)
        for block in ("body", "orelse", "finalbody"):
            if isinstance(getattr(s, block, None), list) and not isinstance(s, (ast.FunctionDef, ast.ClassDef)):
                out += flatten(getattr(s, block))
        for h in getattr(s, "handlers", []):
            out += flatten(h.body)
    return out


def eval_order_calls(node, functions):
    """Calls to the script's own functions, in the order Python evaluates them (arguments first)."""
    out = []

    def visit(n):
        if isinstance(n, ast.Call):
            for a in list(n.args) + [k.value for k in n.keywords]:
                visit(a)
            visit(n.func)
            if isinstance(n.func, ast.Name) and n.func.id in functions:
                out.append(n.func.id)
            return
        for child in ast.iter_child_nodes(n):
            visit(child)

    visit(node)
    return out


def find_target(tree, source, target):
    """(statement list holding it, the statement, the names it needs)."""
    pattern = re.compile(rf"\b{re.escape(target)}\s*=")
    main_block = tree.body
    for node in tree.body:
        if isinstance(node, ast.If) and "__main__" in ast.unparse(node.test):
            main_block = node.body
    for scope in [main_block] + [n.body for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for stmt in flatten(scope):
            text = ast.get_source_segment(source, stmt) or ""
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and pattern.search(text):
                return scope, stmt, names_loaded(stmt) - {"print"}
    for scope in [main_block] + [n.body for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for stmt in reversed(flatten(scope)):
            if target in names_stored(stmt):
                return scope, stmt, {target}
    raise ValueError(f"cannot find where {target!r} is printed or assigned")


def trace(path, target):
    source = Path(path).read_text(encoding="utf-8")
    tree = ast.parse(source)
    lines = source.splitlines()
    functions = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    constants = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                constants[node.targets[0].id] = (ast.literal_eval(node.value), node.lineno)
            except ValueError:
                pass
    scope, anchor, needed = find_target(tree, source, target)
    upto = [s for s in scope if s.lineno <= anchor.lineno]
    kept, needed = slice_block(upto, set(needed))
    if anchor not in kept:
        kept.append(anchor)
    sections = [("main" if scope is not None else "main", kept)]
    visited, queue = set(), sorted(set().union(*(calls_in(s) for s in kept)) & set(functions))
    while queue:
        name = queue.pop(0)
        if name in visited:
            continue
        visited.add(name)
        fn = functions[name]
        f_kept, f_needed = slice_block(fn.body, set())
        sections.append((name, f_kept))
        needed |= f_needed
        queue += sorted(set().union(set(), *(calls_in(s) for s in f_kept)) & set(functions) - visited)
    used_lines = {s.lineno for _, ks in sections for s in ks}
    all_names = set().union(*(names_loaded(s) for _, ks in sections for s in ks))
    params = {n: {"value": constants[n][0], "line": constants[n][1]} for n in sorted(all_names & set(constants))}
    files, columns = set(), set()  # columns: string keys used in subscripts (data columns or dict keys)
    for _, ks in sections:
        for s in ks:
            for n in ast.walk(s):
                if isinstance(n, ast.Call):
                    fname = n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "")
                    if fname in READERS:
                        for a in n.args[:1]:
                            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                                files.add(a.value)
                if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str):
                    columns.add(n.slice.value)
    # Files read via a parameter (read_wells("growth.csv") -> open(path)).
    for _, ks in sections:
        for s in ks:
            for n in ast.walk(s):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in functions:
                    for a in n.args:
                        if isinstance(a, ast.Constant) and isinstance(a.value, str) and "." in a.value:
                            files.add(a.value)
    kept_by = dict(sections)
    order, done = [], set()

    def place(name):
        if name in done:
            return
        done.add(name)
        for stmt in sorted(kept_by.get(name, []), key=lambda s: s.lineno):
            for callee in eval_order_calls(stmt if not hasattr(stmt, "body") else (header_only(stmt) or stmt), functions):
                if callee in kept_by:
                    place(callee)
        order.append(name)

    place("main")
    order += [n for n, _ in sections if n not in done]
    steps = []
    for name, ks in sorted(sections, key=lambda nk: order.index(nk[0])):
        steps.append({"function": name, "lines": [{"line": s.lineno, "code": " ".join(lines[s.lineno - 1].split())}
                                                    for s in sorted(ks, key=lambda s: s.lineno)]})
    skipped = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name not in visited:
            skipped.append({"function": node.name, "line": node.lineno})
    return {"target": target, "file": str(path), "inputs": sorted(files), "columns": sorted(columns),
            "parameters": params, "steps": steps, "functions_not_involved": skipped,
            "lines_involved": len(used_lines), "lines_total": len(lines)}


def render(result):
    out = [f"# Where `{result['target']}` comes from", ""]
    out.append(f"Input files: {', '.join(result['inputs']) or 'none found'}")
    if result["columns"]:
        out.append(f"Named fields read along the way (columns or keys): {', '.join(result['columns'])}")
    if result["parameters"]:
        out.append("Parameters it depends on: " + ", ".join(
            f"{k} = {v['value']!r} (line {v['line']})" for k, v in result["parameters"].items()))
    out += ["", f"Recipe ({result['lines_involved']} of {result['lines_total']} lines are involved), in the order the steps run:"]
    for i, step in enumerate(result["steps"], 1):
        where = "the main script" if step["function"] == "main" else f"`{step['function']}()`"
        out.append(f"{i}. In {where}:")
        seen = set()
        for l in step["lines"]:
            if l["line"] not in seen:
                seen.add(l["line"])
                out.append(f"   - line {l['line']}: `{l['code']}`")
    if result["functions_not_involved"]:
        out += ["", "Not involved (safe to skip when checking this number): " +
                ", ".join(f"`{f['function']}()`" for f in result["functions_not_involved"])]
    out += ["", "_Static analysis of the code as written; dynamic tricks are not followed._"]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("script", type=Path)
    parser.add_argument("target", help="a printed name (name=value) or a variable")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.script.is_file():
        parser.error(f"{args.script} is not a file")
    try:
        result = trace(args.script, args.target)
    except (ValueError, SyntaxError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2) if args.json else render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
