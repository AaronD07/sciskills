"""Compare a computed result with an independent estimate and name likely culprits.

    python3 oom_check.py --expected 1.5e11 --actual 1.496e8
    python3 oom_check.py --expected 9.8 --actual 0.0098 --tolerance 3
    python3 oom_check.py --expected 300 --actual 5.24 --json

The estimate should come from a back-of-envelope calculation, a textbook value
or a limiting case, never from the code being checked. If the ratio between the
two is outside the tolerance (default: a factor of 10), the script lists the
conversion factors and common slips whose size matches the ratio, alone or in
pairs. A match is a lead to investigate, not a diagnosis. Standard library only.
"""
import argparse
from itertools import combinations_with_replacement
import json
import math
import sys

# (factor, explanation). A factor f explains actual/expected ≈ f or ≈ 1/f.
CULPRITS = [
    (2.0, "a missing or extra factor of 2 (1/2 in kinetic energy, radius vs diameter, two-sided vs one-sided)"),
    (math.sqrt(2), "sqrt(2): RMS vs peak amplitude, or a diagonal"),
    (math.pi, "pi: a missing pi (area of a circle, a period)"),
    (2 * math.pi, "2*pi: angular frequency vs frequency (rad/s vs Hz), or h vs hbar"),
    (4 * math.pi, "4*pi: a sphere's surface area, Gaussian vs SI units"),
    (180 / math.pi, "57.3: degrees vs radians"),
    (math.log(10), "2.303: natural log vs base-10 log"),
    (math.log(2), "0.693: natural log vs base-2 log, or half-life vs mean lifetime"),
    (math.e, "e: exp vs a power of 10"),
    (1e3, "1000: a milli or kilo prefix (ms/s, g/kg, mm/m, mL/L, kJ/J)"),
    (1e6, "10^6: micro or mega, a squared milli (mm^2 vs m^2), or multiplying by 1000 where dividing was meant"),
    (1e9, "10^9: nano or giga, or a cubed milli (mm^3 vs m^3)"),
    (10.0, "10: a misplaced decimal point, or deci (dL vs L)"),
    (1e2, "100: centi (cm vs m), or a percent vs a fraction"),
    (1e4, "10^4: a squared centi (cm^2 vs m^2)"),
    (60.0, "60: seconds vs minutes, or minutes vs hours"),
    (3600.0, "3600: seconds vs hours"),
    (86400.0, "86400: seconds vs days"),
    (365.25, "365: days vs years"),
    (3.156e7, "3.16e7: seconds vs years"),
    (9.80665, "9.81: kg-force vs newtons, or g left out"),
    (4.184, "4.184: calories vs joules"),
    (1.602176634e-19, "1.6e-19: eV vs joules"),
    (6.02214076e23, "6.02e23: per molecule vs per mole"),
    (1.380649e-23, "1.38e-23: Boltzmann's constant left out or doubled (J/K vs per kelvin)"),
    (8.314, "8.314: R vs k_B, or per mole vs per molecule with energies"),
    (101325.0, "101325: atmospheres vs pascals"),
    (1e5, "10^5: bar vs pascals"),
    (760.0, "760: atmospheres vs mmHg"),
    (1.8, "1.8: Fahrenheit vs Celsius degrees"),
    (2.54, "2.54: inches vs centimetres"),
    (12.0, "12: feet vs inches, or months vs years"),
    (3.28084, "3.28: metres vs feet"),
    (1.609344, "1.61: miles vs kilometres"),
    (2.20462, "2.2: kilograms vs pounds"),
    (3.6, "3.6: m/s vs km/h"),
    (1.496e11, "1.5e11: astronomical units vs metres"),
    (3.0857e16, "3.1e16: parsecs vs metres"),
    (2.998e8, "3e8: a missing speed of light"),
]


def is_power_of_ten(f):
    return abs(math.log10(f) - round(math.log10(f))) < 1e-9


def explain(ratio, tolerance=0.03, limit=4, pairs=True):
    """Factors whose size matches the ratio, in either direction, within `tolerance`.
    Pairs (products or quotients of two factors) are tried only when no single
    factor fits, more strictly, and never two powers of ten (those are just
    another power of ten)."""
    target = abs(math.log(ratio))
    singles = sorted((abs(abs(math.log(f)) - target), f, why) for f, why in CULPRITS
                     if abs(abs(math.log(f)) - target) <= math.log(1 + tolerance))
    if singles or not pairs:
        return [{"factor": f, "explanation": why} for _, f, why in singles[:limit]]
    found = []
    for (f1, w1), (f2, w2) in combinations_with_replacement(CULPRITS, 2):
        if is_power_of_ten(f1) and is_power_of_ten(f2):
            continue
        for size, sign in ((f1 * f2, "times"), (max(f1, f2) / min(f1, f2), "divided by")):
            if size > 1 + 1e-9 and abs(math.log(size) - target) <= math.log(1.01):
                found.append((abs(math.log(size) - target), size, f"{w1}, {sign} {w2}"))
    return [{"factor": f, "explanation": why} for _, f, why in sorted(found)[:limit]]


def check(expected, actual, tolerance=10.0):
    if not (math.isfinite(expected) and math.isfinite(actual)):
        return {"verdict": "invalid", "message": "both values must be finite numbers"}
    if expected == 0 or actual == 0:
        return {"verdict": "invalid", "message": "a zero value has no order of magnitude; compare a scale instead"}
    result = {"expected": expected, "actual": actual}
    if (expected > 0) != (actual > 0):
        result.update(verdict="sign", message="the signs differ: check direction conventions before magnitudes")
        return result
    ratio = actual / expected
    result.update(ratio=ratio, log10_ratio=math.log10(abs(ratio)))
    if 1 / tolerance <= abs(ratio) <= tolerance:
        result.update(verdict="consistent",
                      message=f"within a factor of {tolerance:g} of the estimate (ratio {ratio:.3g})")
    else:
        result.update(verdict="inconsistent",
                      message=f"off by a factor of {abs(ratio):.3g} ({result['log10_ratio']:+.2f} orders of magnitude)",
                      culprits=explain(abs(ratio)))
    if result["verdict"] == "consistent" and not 1 / 1.5 <= abs(ratio) <= 1.5:
        result["near_misses"] = explain(abs(ratio), tolerance=0.01, pairs=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--expected", type=float, required=True, help="independent estimate")
    parser.add_argument("--actual", type=float, required=True, help="value the code produced")
    parser.add_argument("--tolerance", type=float, default=10.0, help="allowed factor either way (default 10)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.tolerance <= 1 or not math.isfinite(args.tolerance):
        parser.error("tolerance must be a finite factor greater than 1")
    result = check(args.expected, args.actual, args.tolerance)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['verdict'].upper()}: {result['message']}")
        for key, title in (("culprits", "Factors of that size"), ("near_misses", "Within tolerance, but the ratio matches")):
            if result.get(key):
                print(f"{title}:")
                for c in result[key]:
                    print(f"  x{c['factor']:.4g}  {c['explanation']}")
    return 0 if result["verdict"] == "consistent" else 1


if __name__ == "__main__":
    sys.exit(main())
