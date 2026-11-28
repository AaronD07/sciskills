"""Scan Python source for floating-point and integer-overflow hazards.

    python3 fp_scan.py path/to/project_or_file.py [--json]

Rules:
  nan-compare     `x == nan` is always False (use math.isnan / np.isnan)
  float-equality  `==` or `!=` against a float literal (use a tolerance)
  isclose-zero    math.isclose(x, 0) without abs_tol is only true for exact zero
  small-int       int8/int16/int32/uint8/uint16 arrays overflow silently in sums and products
  low-precision   float16/float32 arrays: about 3 or 7 significant digits

A finding is a place to look, not proof of a bug. Standard library only.
"""
import argparse
import ast
import json
from pathlib import Path
import sys

INT_MAX = {"int8": "127", "int16": "32,767", "int32": "about 2.1e9", "uint8": "255",
           "uint16": "65,535", "uint32": "about 4.3e9"}
SMALL_INTS = set(INT_MAX)
LOW_FLOATS = {"float16", "float32", "half", "single"}
NAN_NAMES = {"nan", "NaN", "NAN"}


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return None


def is_nan(node):
    name = dotted(node)
    if name and name.split(".")[-1] in NAN_NAMES:
        return True
    if isinstance(node, ast.Call) and dotted(node.func) == "float" and node.args:
        arg = node.args[0]
        return isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.strip().lower() == "nan"
    return False


def is_float_literal(node):
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        node = node.operand
    return isinstance(node, ast.Constant) and isinstance(node.value, float)


def dtype_name(node):
    """'int32' from np.int32, numpy.int32, 'int32', or torch.int32."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    name = dotted(node)
    return name.split(".")[-1] if name else None


class Scanner(ast.NodeVisitor):
    def __init__(self, path, lines):
        self.path, self.lines, self.findings = path, lines, []

    def add(self, node, rule, severity, message):
        line = getattr(node, "lineno", 0)
        text = self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""
        self.findings.append({"file": self.path, "line": line, "rule": rule, "severity": severity,
                              "message": message, "text": text})

    def visit_Compare(self, node):
        items = [node.left, *node.comparators]
        for op, (left, right) in zip(node.ops, zip(items, items[1:])):
            if not isinstance(op, (ast.Eq, ast.NotEq)):
                continue
            if is_nan(left) or is_nan(right):
                self.add(node, "nan-compare", "error", "comparing with NaN is always False; use math.isnan or np.isnan")
            elif is_float_literal(left) or is_float_literal(right):
                self.add(node, "float-equality", "warning",
                         "exact equality with a float; use math.isclose or np.isclose with a stated tolerance")
        self.generic_visit(node)

    def visit_Call(self, node):
        name = dotted(node.func) or ""
        short = name.split(".")[-1]
        if short == "isclose" and name.startswith("math") and len(node.args) >= 2:
            other = node.args[1]
            zero = isinstance(other, ast.Constant) and other.value == 0
            if zero and not any(k.arg == "abs_tol" for k in node.keywords):
                self.add(node, "isclose-zero", "error",
                         "math.isclose(x, 0) uses only a relative tolerance, so it is true only for exact 0; pass abs_tol")
        for keyword in node.keywords:
            if keyword.arg == "dtype":
                self.check_dtype(node, dtype_name(keyword.value))
        if short == "astype" and node.args:
            self.check_dtype(node, dtype_name(node.args[0]))
        if short in SMALL_INTS | LOW_FLOATS and name.split(".")[0] in {"np", "numpy", "torch"}:
            self.check_dtype(node, short)
        self.generic_visit(node)

    def check_dtype(self, node, dtype):
        if dtype in SMALL_INTS:
            self.add(node, "small-int", "warning",
                     f"{dtype} wraps around silently past {INT_MAX[dtype]}; accumulate in int64 or float64")
        elif dtype in LOW_FLOATS:
            self.add(node, "low-precision", "info",
                     f"{dtype} keeps about {3 if dtype in {'float16', 'half'} else 7} significant digits; "
                     "check that is enough, especially in sums")


def python_files(root):
    root = Path(root)
    if root.is_file():
        return [root]
    skip = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", ".lake"}
    return sorted(p for p in root.rglob("*.py") if not any(part in skip for part in p.parts))


def scan(root):
    root = Path(root)
    findings, unparsed = [], []
    for path in python_files(root):
        rel = path.name if root.is_file() else path.relative_to(root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (SyntaxError, UnicodeError, OSError):
            unparsed.append(rel)
            continue
        scanner = Scanner(rel, source.splitlines())
        scanner.visit(tree)
        findings += scanner.findings
    return findings, unparsed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.path.exists():
        parser.error(f"{args.path} does not exist")
    findings, unparsed = scan(args.path)
    if args.json:
        print(json.dumps({"findings": findings, "unparsed": unparsed}, indent=2))
    else:
        for f in findings:
            print(f"{f['file']}:{f['line']} [{f['rule']}, {f['severity']}] {f['message']}\n    {f['text']}")
        for rel in unparsed:
            print(f"{rel}: could not parse; not scanned")
        print(f"{len(findings)} finding(s).")
    return 1 if any(f["severity"] != "info" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
