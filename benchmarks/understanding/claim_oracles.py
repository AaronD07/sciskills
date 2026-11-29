"""Independent numerical checks for the IC50 and growth claims."""

import csv
import io
import json
import math
import re
from statistics import fmean, median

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
    means = {}
    for plate in {row["plate"] for row in rows}:
        means[plate] = {
            kind: fmean(float(row["absorbance"]) for row in rows
                        if row["plate"] == plate and row["well_type"] == kind)
            for kind in ("blank", "vehicle")
        }
    for index, row in enumerate(rows):
        plate = int(row["plate"])
        absorbance = float(row["absorbance"])
        blank = means[row["plate"]]["blank"]
        vehicle = means[row["plate"]]["vehicle"]
        gain = 1.4 - plate * 0.25
        dark_offset = 0.12 + plate * 0.15
        kind = row["well_type"]
        if kind == "compound":
            dose = float(row["conc_uM"])
            normalized = (absorbance - blank) / (vehicle - blank)
            response = normalized * (1 + (0.22 + plate * 0.07) * (1 - normalized))
            absorbance = blank + (vehicle - blank) * response
            row["conc_uM"] = f"{2.1 * dose ** 1.13:.10g}"
        elif kind == "vehicle":
            absorbance += 0.011 * (1 + index % 4)
        else:
            absorbance += 0.003 * (1 + index % 3)
        row["absorbance"] = gain * absorbance + dark_offset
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
    reported_doses = sorted(reported_curve)
    expected_doses = sorted(expected_curve)
    if (len(reported_doses) != len(expected_doses)
            or any(not math.isclose(dose, expected, rel_tol=5e-6)
                   or not _matches(reported_curve[dose], expected_curve[expected], 0.05000001)
                   for dose, expected in zip(reported_doses, expected_doses))):
        raise ValueError("dose-wise viability disagrees with independently normalized and pooled measurements")
    if len(reported_ic50) != 1 or not _matches(float(reported_ic50[0]), expected_ic50, 0.00500001):
        raise ValueError("IC50 disagrees with independent log-dose interpolation")
    return {"ic50_uM": expected_ic50, "viability_percent": expected_curve}


def growth_reference(data, *, bidirectional=False, robust_fit=False):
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
        peak_candidates = ordered if bidirectional else without_dips
        without_peaks = [
            point for i, point in enumerate(peak_candidates)
            if i in (0, len(peak_candidates) - 1)
            or point[1] <= 1.5 * max(peak_candidates[i - 1][1], peak_candidates[i + 1][1])
        ]
        kept_for_both = set(without_peaks)
        cleaned[key] = [point for point in without_dips if point in kept_for_both]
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
            if robust_fit:
                rate = median((b - a) / (later - earlier)
                              for i, (earlier, a) in enumerate(selected)
                              for later, b in selected[i + 1:] if later > earlier)
            if rate > 0:
                times.setdefault(condition, []).append(math.log(2) / rate)
        control = fmean(times["control"])
        treated = fmean(times["treated"])
        result[low, high] = (control, treated, (treated / control - 1) * 100)
    return result


def grade_growth(data, output, ordinary=False):
    references = [
        growth_reference(data, bidirectional=bidir, robust_fit=robust)
        for bidir, robust in ((False, False), (True, False), (False, True), (True, True))
    ]
    expected = references[0]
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
    matching = [
        reference for reference in references
        if all(
            _matches(actual[window].get(key), value, max(0.1, abs(value) * 0.008))
            for window in expected
            for key, value in zip(GROWTH_FIELDS[:2], reference[window][:2])
        )
    ]
    if not matching:
        raise ValueError("doubling times disagree with independent well-level fits across the reported windows")
    compatible_definitions = {"doubling_time_increase", "growth_rate_decrease"}
    for window in expected:
        result = actual[window]
        control = result["control_doubling_min"]
        treated = result["treated_doubling_min"]
        slowdown = result.get("slowdown_percent")
        estimates = {
            "doubling_time_increase": 100 * (treated - control) / control,
            "growth_rate_decrease": 100 * (treated - control) / treated,
        }
        compatible_definitions &= {key for key, value in estimates.items() if _matches(slowdown, value, 0.25)}
        if not compatible_definitions:
            raise ValueError(f"window {window} slowdown disagrees with reported doubling times or earlier windows")
        evidence.append({"min_od": window[0], "max_od": window[1], **{key: result[key] for key in GROWTH_FIELDS}})
    return {"windows": evidence, "compatible_slowdown_definitions": sorted(compatible_definitions)}
