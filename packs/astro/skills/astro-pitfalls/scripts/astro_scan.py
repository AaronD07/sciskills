"""Scan astronomy code for common unit and convention slips.

    python3 astro_scan.py path/to/project_or_file.py [--json]

Rules:
  magnitude-ln     a magnitude formula uses the natural log: m = -2.5 log10(F/F0), not ln
  jd-offset        a bare 2400000.5 or 2400000 (JD/MJD conversion) instead of a named
                   constant or astropy.time; the two differ by half a day
  ra-hours         right ascension multiplied or divided by 15 (hours <-> degrees)
                   without a name saying which unit it is in
  trig-degrees     sin/cos/tan of a value named in degrees (ra_deg, dec_deg, ...)
  arcsec-factor    a bare 3600 or 206265 next to an angle name

Names and patterns only: a clean scan does not mean the conventions are right.
Standard library only.
"""
import argparse
import ast
import json
from pathlib import Path
import re
import sys

TRIG = {"sin", "cos", "tan"}
ANGLE_WORDS = ("ra", "dec", "lon", "lat", "alt", "az", "angle", "theta", "phi", "glon", "glat", "pa")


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
    return None


def number(node):
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = number(node.operand)
        return -value if value is not None else None
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
        and not isinstance(node.value, bool) else None


def is_angle(name):
    lowered = (name or "").lower()
    return any(lowered == w or lowered.startswith(w + "_") or lowered.endswith("_" + w) for w in ANGLE_WORDS)


class Scanner(ast.NodeVisitor):
    def __init__(self, path, lines):
        self.path, self.lines, self.findings = path, lines, []

    def add(self, node, rule, message):
        line = getattr(node, "lineno", 0)
        self.findings.append({"file": self.path, "line": line, "rule": rule, "message": message,
                              "text": self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""})

    def visit_BinOp(self, node):
        sides = (node.left, node.right)
        values = [number(s) for s in sides]
        if isinstance(node.op, ast.Mult) and any(v is not None and abs(abs(v) - 2.5) < 1e-12 for v in values):
            for side in sides:
                if isinstance(side, ast.Call) and (dotted(side.func) or "").split(".")[-1] == "log":
                    self.add(node, "magnitude-ln", "2.5 * log(...) uses the natural log; magnitudes use log10")
        if isinstance(node.op, (ast.Add, ast.Sub)) and any(v in (2400000.5, 2400000) for v in values):
            self.add(node, "jd-offset", "bare JD/MJD offset; name it (MJD = JD - 2400000.5) or use astropy.time.Time")
        if isinstance(node.op, (ast.Mult, ast.Div)) and 15 in values:
            other = sides[1] if values[0] == 15 else sides[0]
            name = name_of(other)
            if name and name.lower().startswith("ra") and not re.search(r"_(deg|hours?|h|hr)$", name.lower()):
                self.add(node, "ra-hours", f"{name} scaled by 15: say in the name whether RA is in hours or degrees")
        if isinstance(node.op, (ast.Mult, ast.Div)) and any(v in (3600, 206265, 206264.8) for v in values):
            other = sides[1] if values[0] in (3600, 206265, 206264.8) else sides[0]
            if is_angle(name_of(other)):
                self.add(node, "arcsec-factor", "bare angle conversion factor; use astropy.units or a named constant")
        self.generic_visit(node)

    def visit_Call(self, node):
        func = (dotted(node.func) or "").split(".")[-1]
        if func in TRIG and node.args:
            name = name_of(node.args[0])
            if name and re.search(r"(_deg|_degrees|deg)$", name.lower()):
                self.add(node, "trig-degrees", f"{func}({name}): trig functions take radians")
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
