"""Scan Python source for likely unit mistakes.

    python3 unit_scan.py path/to/project_or_file.py [--json]

Looks for:
  mixed-units      adding, subtracting or comparing names whose suffixes name
                   different units of the same quantity (t_ms + t_s, d_km < d_m)
  trig-degrees     sin/cos/tan of a name that says it is in degrees
  inverse-trig     asin/acos/atan/atan2 assigned to a name that says degrees
  magic-factor     a bare conversion factor (1000, 3600, 2.54, 273.15, 4.184 ...)
                   in arithmetic, which hides a unit conversion in the middle of a formula
  temperature-mix  adding Celsius and Kelvin names

It reads names, not values, so it finds only what the names reveal. A clean
scan does not mean the units are right. Standard library only.
"""
import argparse
import ast
import json
from pathlib import Path
import sys

# suffix -> (quantity, unit). Longest suffixes are tried first.
UNITS = {
    # time
    "ns": ("time", "ns"), "us": ("time", "us"), "ms": ("time", "ms"), "s": ("time", "s"),
    "sec": ("time", "s"), "secs": ("time", "s"), "seconds": ("time", "s"), "min": ("time", "min"),
    "mins": ("time", "min"), "minutes": ("time", "min"), "hr": ("time", "h"), "hrs": ("time", "h"),
    "hours": ("time", "h"), "h": ("time", "h"), "days": ("time", "day"), "day": ("time", "day"),
    "yr": ("time", "yr"), "years": ("time", "yr"),
    # length
    "nm": ("length", "nm"), "um": ("length", "um"), "mm": ("length", "mm"), "cm": ("length", "cm"),
    "m": ("length", "m"), "km": ("length", "km"), "in": ("length", "in"), "inch": ("length", "in"),
    "ft": ("length", "ft"), "mi": ("length", "mi"), "au": ("length", "au"), "pc": ("length", "pc"),
    "ly": ("length", "ly"),
    # mass
    "mg": ("mass", "mg"), "g": ("mass", "g"), "kg": ("mass", "kg"), "lb": ("mass", "lb"),
    "ug": ("mass", "ug"),
    # angle
    "deg": ("angle", "deg"), "degs": ("angle", "deg"), "degrees": ("angle", "deg"),
    "rad": ("angle", "rad"), "rads": ("angle", "rad"), "radians": ("angle", "rad"),
    # temperature
    "c": ("temperature", "C"), "celsius": ("temperature", "C"), "k": ("temperature", "K"),
    "kelvin": ("temperature", "K"), "f": ("temperature", "F"), "fahrenheit": ("temperature", "F"),
    # energy
    "j": ("energy", "J"), "kj": ("energy", "kJ"), "cal": ("energy", "cal"), "kcal": ("energy", "kcal"),
    "ev": ("energy", "eV"), "kev": ("energy", "keV"), "mev": ("energy", "MeV"), "kwh": ("energy", "kWh"),
    # pressure
    "pa": ("pressure", "Pa"), "kpa": ("pressure", "kPa"), "mpa": ("pressure", "MPa"),
    "bar": ("pressure", "bar"), "atm": ("pressure", "atm"), "psi": ("pressure", "psi"),
    "torr": ("pressure", "Torr"), "mmhg": ("pressure", "mmHg"),
    # amount and concentration
    "mol": ("amount", "mol"), "mmol": ("amount", "mmol"), "umol": ("amount", "umol"),
    "molar": ("concentration", "M"),
    # frequency
    "hz": ("frequency", "Hz"), "khz": ("frequency", "kHz"), "mhz": ("frequency", "MHz"), "ghz": ("frequency", "GHz"),
    # volume
    "ml": ("volume", "mL"), "l": ("volume", "L"), "ul": ("volume", "uL"),
}
# Short suffixes are ambiguous as plain words; only trust them after an underscore.
AMBIGUOUS = {"s", "m", "g", "h", "c", "k", "f", "j", "l", "in", "mi", "min", "day", "au", "pc", "ly"}

TRIG = {"sin", "cos", "tan", "sec", "csc", "cot", "sinh", "cosh", "tanh"}
INVERSE_TRIG = {"asin", "acos", "atan", "atan2", "arcsin", "arccos", "arctan", "arctan2"}

# Bare numbers that are usually unit conversions.
FACTORS = {
    1000: "milli/kilo prefix (ms/s, g/kg, m/km, mL/L)", 0.001: "milli/kilo prefix",
    1e6: "micro/mega prefix", 1e-6: "micro/mega prefix", 1e9: "nano/giga prefix", 1e-9: "nano/giga prefix",
    60: "seconds per minute or minutes per hour", 3600: "seconds per hour", 86400: "seconds per day",
    3.6: "m/s to km/h", 2.54: "cm per inch", 0.3048: "m per foot", 1.609344: "km per mile",
    0.453592: "kg per pound", 2.20462: "pounds per kg", 273.15: "Celsius to Kelvin",
    4.184: "J per calorie", 4184: "J per kcal", 101325: "Pa per atm", 1.01325: "bar per atm",
    6894.76: "Pa per psi", 133.322: "Pa per mmHg", 1.602176634e-19: "J per eV",
    57.29577951308232: "degrees per radian", 0.017453292519943295: "radians per degree",
    1.8: "Fahrenheit/Celsius scale", 32: "Fahrenheit offset", 2.302585092994046: "ln(10), natural vs base-10 log",
}
# These turn up in ordinary code too often to flag on their own (loop bounds, defaults).
FACTOR_NEEDS_CONTEXT = {60, 32, 1.8, 3.6}


def unit_of(name):
    """Return (quantity, unit) if the identifier ends in a unit suffix, else None.
    Only `_suffix` counts (t_ms, angle_deg), or a whole name that is a unit word
    (seconds, kelvin): matching the end of arbitrary words gives false alarms."""
    lowered = name.lower()
    if "_" in lowered:
        suffix = lowered.rsplit("_", 1)[1]
        return UNITS.get(suffix)
    if len(lowered) >= 3 and lowered not in AMBIGUOUS:
        return UNITS.get(lowered)
    return None


def operand_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return operand_name(node.value)
    if isinstance(node, ast.Call):
        # A function named for its result's unit: flight_time_s(...), to_km(...).
        return operand_name(node.func)
    return None


def call_name(node):
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def number(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = number(node.operand)
        return -value if value is not None else None
    return None


def matching_factor(value):
    for factor, meaning in FACTORS.items():
        if value != 0 and abs(value - factor) <= 1e-9 * max(abs(factor), 1):
            return factor, meaning
    return None


class Scanner(ast.NodeVisitor):
    def __init__(self, path, source_lines):
        self.path, self.lines, self.findings = path, source_lines, []

    def add(self, node, rule, message):
        line = getattr(node, "lineno", 0)
        text = self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""
        self.findings.append({"file": self.path, "line": line, "rule": rule, "message": message, "text": text})

    def check_pair(self, node, left, right, verb):
        a, b = operand_name(left), operand_name(right)
        if not (a and b):
            return
        ua, ub = unit_of(a), unit_of(b)
        if ua and ub and ua[0] == ub[0] and ua[1] != ub[1]:
            rule = "temperature-mix" if ua[0] == "temperature" else "mixed-units"
            self.add(node, rule, f"{verb} {a} ({ua[1]}) and {b} ({ub[1]}): same quantity, different units")

    def visit_BinOp(self, node):
        if isinstance(node.op, (ast.Add, ast.Sub)):
            self.check_pair(node, node.left, node.right, "adds" if isinstance(node.op, ast.Add) else "subtracts")
        if isinstance(node.op, (ast.Mult, ast.Div)):
            for side in (node.left, node.right):
                value = number(side)
                found = matching_factor(abs(value)) if value is not None else None
                if found and found[0] not in FACTOR_NEEDS_CONTEXT:
                    self.add(node, "magic-factor",
                             f"bare factor {value} ({found[1]}); give it a name or convert once at the boundary")
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        if isinstance(node.op, (ast.Add, ast.Sub)):
            self.check_pair(node, node.target, node.value, "accumulates")
        self.generic_visit(node)

    def visit_Compare(self, node):
        items = [node.left, *node.comparators]
        for left, right in zip(items, items[1:]):
            self.check_pair(node, left, right, "compares")
        self.generic_visit(node)

    def visit_Call(self, node):
        name = call_name(node)
        if name in TRIG and node.args:
            arg = operand_name(node.args[0])
            unit = unit_of(arg) if arg else None
            if unit and unit[1] == "deg":
                self.add(node, "trig-degrees", f"{name}({arg}): trig functions take radians; convert with radians()/deg2rad()")
        self.generic_visit(node)

    def visit_Assign(self, node):
        if isinstance(node.value, ast.Call) and call_name(node.value) in INVERSE_TRIG:
            for target in node.targets:
                name = operand_name(target)
                unit = unit_of(name) if name else None
                if unit and unit[1] == "deg":
                    self.add(node, "inverse-trig",
                             f"{name} = {call_name(node.value)}(...): inverse trig returns radians, but the name says degrees")
        self.generic_visit(node)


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
            print(f"{f['file']}:{f['line']} [{f['rule']}] {f['message']}\n    {f['text']}")
        for rel in unparsed:
            print(f"{rel}: could not parse; not scanned")
        print(f"{len(findings)} finding(s). Names only: a clean scan does not prove the units are right.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
