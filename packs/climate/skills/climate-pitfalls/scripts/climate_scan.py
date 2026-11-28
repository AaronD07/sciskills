"""Scan climate and Earth-science code for common gridded-data mistakes.

    python3 climate_scan.py path/to/project_or_file.py [--json]

Rules:
  unweighted-mean    a mean over latitude (or over lat and lon together) with no
                     area weights: high latitudes are over-counted
  precip-factor      a bare 86400 next to a precipitation or flux name, hiding a
                     kg m-2 s-1 <-> mm/day conversion
  longitude-wrap     a bare 360 or 180 applied to a longitude name, converting between
                     0..360 and -180..180 inline
  kelvin-offset      a bare 273.15 (better: a named constant, or let the units library do it)
  fill-as-data       comparisons or arithmetic with typical fill values (1e20, -999, 9.96921e36)
                     that should have been masked when the data were read

Patterns only: a clean scan does not mean the analysis is right. Standard library only.
"""
import argparse
import ast
import json
from pathlib import Path
import re
import sys

LAT_NAMES = {"lat", "latitude", "y", "nlat", "lats"}
PRECIP = re.compile(r"(pr|precip|rain|snow|flux|evap|runoff|mrro|tp)", re.I)
LON = re.compile(r"(^|_)(lon|longitude|lons)(_|$)", re.I)
FILL_VALUES = {1e20, -999, -999.0, -9999, -9999.0, 9.96921e36, 9.969209968386869e36, -32768, 32767}


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return None


def name_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return name_of(node.value)
    if isinstance(node, ast.Call):
        return name_of(node.func)
    return None


def number(node):
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = number(node.operand)
        return -value if value is not None else None
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
        and not isinstance(node.value, bool) else None


def mentions_lat(node):
    """True if a dim= argument names latitude, as a string or a list of strings."""
    values = node.elts if isinstance(node, (ast.List, ast.Tuple)) else [node]
    return any(isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value.lower() in LAT_NAMES for v in values)


class Scanner(ast.NodeVisitor):
    def __init__(self, path, lines):
        self.path, self.lines, self.findings = path, lines, []

    def add(self, node, rule, message):
        line = getattr(node, "lineno", 0)
        self.findings.append({"file": self.path, "line": line, "rule": rule, "message": message,
                              "text": self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""})

    def visit_Call(self, node):
        func = dotted(node.func) or ""
        if func.endswith(".mean") or func.endswith(".sum"):
            dims = [k.value for k in node.keywords if k.arg == "dim"]
            receiver = node.func.value if isinstance(node.func, ast.Attribute) else None
            weighted = isinstance(receiver, ast.Call) and (dotted(receiver.func) or "").endswith(".weighted")
            if dims and mentions_lat(dims[0]) and not weighted:
                self.add(node, "unweighted-mean",
                         "mean over latitude without area weights; use .weighted(np.cos(np.deg2rad(ds.lat))).mean(...)")
        self.generic_visit(node)

    def visit_BinOp(self, node):
        sides = (node.left, node.right)
        values = [number(s) for s in sides]
        names = [name_of(s) or "" for s in sides]
        if isinstance(node.op, (ast.Mult, ast.Div)) and 86400 in values and any(PRECIP.search(n) for n in names):
            self.add(node, "precip-factor", "bare 86400 on a precipitation or flux: name the conversion (kg m-2 s-1 to mm/day)")
        if isinstance(node.op, (ast.Add, ast.Sub, ast.Mod)) and any(v in (360, 180) for v in values) \
                and any(LON.search(n) for n in names):
            self.add(node, "longitude-wrap", "inline longitude wrap; convert once with a named function and check the grid order")
        if isinstance(node.op, (ast.Add, ast.Sub)) and any(v is not None and abs(v - 273.15) < 1e-9 for v in values):
            self.add(node, "kelvin-offset", "bare 273.15; use a named constant or a units library")
        if any(v in FILL_VALUES for v in values if v is not None):
            self.add(node, "fill-as-data", "arithmetic with a typical fill value; mask it when reading (xarray does via _FillValue)")
        self.generic_visit(node)

    def visit_Compare(self, node):
        for comparator in [node.left, *node.comparators]:
            value = number(comparator)
            if value is not None and value in FILL_VALUES:
                self.add(node, "fill-as-data", f"comparison with {value}: mask fill values when reading instead")
        self.generic_visit(node)


def files(root):
    root = Path(root)
    return [root] if root.is_file() else sorted(p for p in root.rglob("*.py") if ".git" not in p.parts)


def scan(root):
    root = Path(root)
    found, unparsed = [], []
    for path in files(root):
        rel = path.name if root.is_file() else path.relative_to(root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source)
        except (SyntaxError, UnicodeError, OSError):
            unparsed.append(rel)
            continue
        scanner = Scanner(rel, source.splitlines())
        scanner.visit(tree)
        found += scanner.findings
    return found, unparsed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.path.exists():
        parser.error(f"{args.path} does not exist")
    found, unparsed = scan(args.path)
    if args.json:
        print(json.dumps({"findings": found, "unparsed": unparsed}, indent=2))
    else:
        for f in found:
            print(f"{f['file']}:{f['line']} [{f['rule']}] {f['message']}\n    {f['text']}")
        print(f"{len(found)} finding(s).")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
