"""Check Jupyter notebooks for hidden state and other reproducibility hazards.

    python3 nb_check.py analysis.ipynb [more.ipynb ...] [--json]
    python3 nb_check.py notebooks/            # every .ipynb under a folder

Reports:
  out-of-order      cells were run in a different order from how they appear
  unexecuted        code cells with no execution count among executed ones
  use-before-def    a name read in one cell is only assigned in a later cell
                    (it worked only because the later cell ran first)
  error-output      a saved output contains an error traceback
  absolute-path     a hard-coded path into one person's home directory
  run-magic         %run / %load / exec of another file, which hides state
  no-seed           random numbers drawn without a seed anywhere in the notebook

A notebook that passes can still depend on files or state outside it.
Restart and run all cells to be sure. Standard library only.
"""
import argparse
import ast
import builtins
import json
from pathlib import Path
import re
import sys

BUILTINS = set(dir(builtins)) | {"display", "get_ipython", "In", "Out", "_", "__", "___"}
HOME_PATH = re.compile(r"""["'](?:/Users/|/home/|C:\\\\Users\\\\|C:/Users/)[^"']+["']""")
RANDOM_CALL = re.compile(r"\b(?:np\.random\.(?:rand|randn|randint|random|choice|normal|uniform|shuffle|permutation)|random\.(?:random|randint|choice|shuffle|uniform|gauss|sample)|torch\.rand\w*)\s*\(")
SEED_CALL = re.compile(r"\b(?:np\.random\.seed|random\.seed|default_rng\s*\(\s*\d|torch\.manual_seed|set_seed|seed_everything|RandomState\s*\(\s*\d)")


def cell_source(cell):
    source = cell.get("source", "")
    return "".join(source) if isinstance(source, list) else source


def python_part(source):
    """Drop IPython magics and shell escapes so the rest parses as Python."""
    lines = []
    for line in source.splitlines():
        stripped = line.lstrip()
        lines.append("" if stripped.startswith(("%", "!", "?")) or stripped.endswith("?") else line)
    return "\n".join(lines)


def names_in(source):
    """(assigned, read) module-level names for one cell, or None if it does not parse.
    Names inside function, class, lambda and comprehension bodies are left out:
    they are evaluated later or in their own scope."""
    try:
        tree = ast.parse(python_part(source))
    except SyntaxError:
        return None
    assigned, read, nested = set(), set(), set()
    scoped = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
              ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    for node in ast.walk(tree):
        if isinstance(node, scoped):
            if not isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                assigned.add(node.name)
            nested.update(id(inner) for inner in ast.walk(node) if inner is not node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                assigned.add((alias.asname or alias.name).split(".")[0])
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and id(node) not in nested:
            (assigned if isinstance(node.ctx, ast.Store) else read).add(node.id)
    return assigned, read - BUILTINS


def check_notebook(path):
    findings = []
    rel = str(path)
    try:
        notebook = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [{"file": rel, "cell": None, "rule": "unreadable", "severity": "error", "message": str(exc)}]

    def add(cell, rule, severity, message):
        findings.append({"file": rel, "cell": cell, "rule": rule, "severity": severity, "message": message})

    code = [(i + 1, c) for i, c in enumerate(notebook.get("cells", [])) if c.get("cell_type") == "code"]
    counts = [(n, c.get("execution_count")) for n, c in code if cell_source(c).strip()]
    executed = [(n, k) for n, k in counts if k is not None]
    order = [k for _, k in executed]
    if order and order != sorted(order):
        add(None, "out-of-order", "warning",
            f"cells ran out of order (execution counts in page order: {order}); restart and run all")
    if executed:
        for n, k in counts:
            if k is None:
                add(n, "unexecuted", "warning", "this code cell was never run, but cells around it were")

    first_defined = {}
    parsed = []
    for n, cell in code:
        result = names_in(cell_source(cell))
        parsed.append((n, result))
        if result:
            for name in result[0]:
                first_defined.setdefault(name, n)
    defined_so_far = set()
    for n, result in parsed:
        if result is None:
            continue
        assigned, read = result
        for name in sorted(read - defined_so_far - assigned):
            later = first_defined.get(name)
            if later and later > n:
                add(n, "use-before-def", "error",
                    f"reads `{name}`, which is first assigned in cell {later}; this cell works only if that one ran first")
        defined_so_far |= assigned

    all_source = "\n".join(cell_source(c) for _, c in code)
    for n, cell in code:
        source = cell_source(cell)
        if HOME_PATH.search(source):
            add(n, "absolute-path", "warning", "hard-coded path into a home directory; use a path relative to the project")
        if re.search(r"^\s*%(?:run|load)\b|\bexec\(open\(", source, re.M):
            add(n, "run-magic", "warning", "runs another file inside the notebook; its state is invisible here")
        for output in cell.get("outputs", []):
            if output.get("output_type") == "error":
                add(n, "error-output", "error", f"saved output contains an error: {output.get('ename', 'Error')}")
    if RANDOM_CALL.search(all_source) and not SEED_CALL.search(all_source):
        add(None, "no-seed", "warning", "draws random numbers but never sets a seed; results will differ on every run")
    return findings


def notebooks(paths):
    for path in paths:
        path = Path(path)
        if path.is_dir():
            yield from sorted(p for p in path.rglob("*.ipynb") if ".ipynb_checkpoints" not in p.parts)
        else:
            yield path


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    findings = [f for nb in notebooks(args.paths) for f in check_notebook(nb)]
    if args.json:
        print(json.dumps(findings, indent=2))
    else:
        for f in findings:
            where = f"{f['file']}" + (f" cell {f['cell']}" if f["cell"] else "")
            print(f"{where} [{f['rule']}, {f['severity']}] {f['message']}")
        print(f"{len(findings)} finding(s). Restart the kernel and run all cells to confirm.")
    return 1 if any(f["severity"] == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
