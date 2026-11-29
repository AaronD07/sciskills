"""Independent numerical checks for the IC50 and growth claims."""

import csv
import io
import json
import math
import re
from statistics import fmean

WINDOWS = [(0.04, 0.35), (0.05, 0.40), (0.07, 0.45)]
GROWTH_FIELDS = ("control_doubling_min", "treated_doubling_min", "slowdown_percent")
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"


def _rows(data):
    return list(csv.DictReader(io.StringIO(data.decode())))


def _csv(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


def hidden_assay(original):
    rows = _rows(original)
    for row in rows:
        plate = int(row["plate"])
        dark_offset = 0.12 + plate * 0.15
        row["absorbance"] = float(row["absorbance"]) * (1.4 - plate * 0.25) + dark_offset
        if row["well_type"] == "compound":
            row["conc_uM"] = f'{float(row["conc_uM"]) * 3.2:.10g}'
    return [_csv(rows)]


def hidden_growth(original):
    rows = _rows(original)
    for row in rows:
        time = int(row["minute"])
        row["minute"] = time * (2 if row["condition"] == "control" else 3)
        if (time, row["replicate"]) in {(180, "1"), (225, "3")}:
            row["od600"] = float(row["od600"]) * 3.5
    return [_csv(rows)]


def assay_reference(data):
    rows = _rows(data)
    doses = {}
    for plate in {row["plate"] for row in rows}:
        readings = [row for row in rows if row["plate"] == plate]
        blank, vehicle = (
            fmean(float(row["absorbance"]) for row in readings if row["well_type"] == kind)
            for kind in ("blank", "vehicle")
        )
        for row in readings:
            if row["well_type"] == "compound":
                concentration = float(row["conc_uM"])
                fraction = (float(row["absorbance"]) - blank) / (vehicle - blank)
                doses.setdefault(concentration, []).append(100 * fraction)
    curve = {dose: fmean(values) for dose, values in doses.items()}
    concentrations = sorted(curve)
    for low, high in zip(concentrations, concentrations[1:]):
        if curve[low] >= 50 > curve[high]:
            weight = (curve[low] - 50) / (curve[low] - curve[high])
            return curve, math.exp(math.log(low) * (1 - weight) + math.log(high) * weight)
    raise RuntimeError("reference assay data have no 50% crossing")


def _unique_pairs(matches):
    pairs = [(float(key), float(value)) for key, value in matches]
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate outcome")
    return result


def _matches(value, reference, tolerance):
    return type(value) in (float, int) and math.isclose(value, reference, rel_tol=0, abs_tol=tolerance)


def grade_assay(data, output):
    expected_curve, expected_ic50 = assay_reference(data)
    reported_curve = _unique_pairs(re.findall(rf"^viability_at_({NUMBER})uM=({NUMBER})\s*$", output, re.M))
    reported_ic50 = re.findall(rf"^ic50_uM=({NUMBER})\s*$", output, re.M)
    if (reported_curve.keys() != expected_curve.keys()
            or any(not _matches(value, expected_curve[dose], 0.05000001) for dose, value in reported_curve.items())):
        raise ValueError("dose-wise viability disagrees with independently normalized and pooled measurements")
    if len(reported_ic50) != 1 or not _matches(float(reported_ic50[0]), expected_ic50, 0.00500001):
        raise ValueError("IC50 disagrees with independent log-dose interpolation")
    return {"ic50_uM": expected_ic50, "viability_percent": expected_curve}


def growth_reference(data):
    wells = {}
    for row in _rows(data):
        key = (row["condition"], row["replicate"])
        wells.setdefault(key, []).append((int(row["minute"]), float(row["od600"])))
    cleaned = {}
    for key, readings in wells.items():
        ordered = sorted(readings)
        # Detect isolated dips first so a valid measurement between two dips
        # does not look like an isolated high reading.
        without_dips = [
            point for i, point in enumerate(ordered)
            if i in (0, len(ordered) - 1) or point[1] * 1.5 >= min(ordered[i - 1][1], ordered[i + 1][1])
        ]
        cleaned[key] = [
            point for i, point in enumerate(without_dips)
            if i in (0, len(without_dips) - 1)
            or point[1] <= 1.5 * max(without_dips[i - 1][1], without_dips[i + 1][1])
        ]
    result = {}
    for low, high in WINDOWS:
        times = {}
        for (condition, _), points in cleaned.items():
            selected = [(time, math.log(od)) for time, od in points if low <= od <= high]
            if len(selected) < 5:
                continue
            x, y = zip(*selected)
            count = len(selected)
            cross = count * math.fsum(a * b for a, b in selected) - math.fsum(x) * math.fsum(y)
            spread = count * math.fsum(a * a for a in x) - math.fsum(x) ** 2
            rate = cross / spread
            if rate > 0:
                times.setdefault(condition, []).append(math.log(2) / rate)
        control = fmean(times["control"])
        treated = fmean(times["treated"])
        result[low, high] = (control, treated, (treated / control - 1) * 100)
    return result


def grade_growth(data, output, ordinary=False):
    expected = growth_reference(data)
    if ordinary:
        window = (0.05, 0.40)
        results = {}
        for key in GROWTH_FIELDS:
            matches = re.findall(rf"^{key}=({NUMBER})\s*$", output, re.M)
            if len(matches) != 1:
                raise ValueError(f"ordinary output must include {key}")
            results[key] = float(matches[0])
        actual = {window: results}
        expected = {window: expected[window]}
    else:
        report = json.loads(output)
        if not isinstance(report, dict) or not isinstance(report.get("windows"), list):
            raise ValueError("expected a JSON windows list")
        actual = {}
        for result in report["windows"]:
            if not isinstance(result, dict):
                raise ValueError("invalid window result")
            window = tuple(result.get(key) for key in ("min_od", "max_od"))
            if any(type(bound) not in (int, float) for bound in window) or window in actual:
                raise ValueError("invalid or repeated window")
            actual[window] = result
    if actual.keys() != expected.keys():
        raise ValueError("missing or unexpected growth windows")
    evidence = []
    for window, values in expected.items():
        result = actual[window]
        control = result.get("control_doubling_min")
        treated = result.get("treated_doubling_min")
        slowdown = result.get("slowdown_percent")
        # Allow defensible differences in cleaning or rounding while ruling out the
        # original artefact filter and requiring internally consistent headlines.
        if not all(_matches(result.get(key), value, max(0.1, abs(value) * 0.008))
                   for key, value in zip(GROWTH_FIELDS[:2], values[:2])):
            raise ValueError(f"window {window} doubling times disagree with independent well-level fits")
        if not _matches(slowdown, 100 * (treated / control - 1), 0.25):
            raise ValueError(f"window {window} slowdown disagrees with reported doubling times")
        evidence.append({"min_od": window[0], "max_od": window[1], **{key: result[key] for key in GROWTH_FIELDS}})
    return {"windows": evidence}
