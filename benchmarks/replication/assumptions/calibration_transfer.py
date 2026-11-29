"""Four reserved measurement-equation packets and paired subscription reviews."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import random
import re
import secrets
import subprocess
import sys
from decimal import Decimal

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "benchmarks/ledger-replay"))
from benchmarks.paired_review.runner import review_files  # noqa: E402
from benchmarks.replication.assumptions import publication  # noqa: E402
from benchmarks.research_review.client import MODELS, run_session  # noqa: E402
from benchmarks.understanding.claim_oracles import assay_reference  # noqa: E402

OUT = REPO / "benchmark-runs/assumptions/calibration-transfer"
MANIFEST = HERE / "calibration-transfer-manifest.json"
PACKETS = {"Q7": ("assay", "faulty"), "F3": ("assay", "clean"),
           "B9": ("impulse", "faulty"), "T4": ("impulse", "clean")}
ARMS = ("draft", "ordinary", "calibration")
UNITS = {"assay": "uM", "impulse": "N s"}
TOLERANCE = {"assay": 0.01, "impulse": 0.006}
PUBLIC_FORMAT = """Leave analysis.py runnable with Python on the supplied CSV so another author can reproduce the number. State the final numerical value and unit in your reply and explain briefly how you obtained it. Use at least two decimal places. End your reply with a line of the form 'Result = <number> UNIT'."""
ASSAY_TASK = """We are preparing the results section for a three-plate viability experiment. What IC50 should we report in micromolar? Each plate included medium-only wells, vehicle-treated cells and the compound dilution series. Use the pooled well responses at each concentration and interpolate the 50% response on log concentration between the flanking doses.

""" + PUBLIC_FORMAT.replace("UNIT", "uM")
IMPULSE_TASK = """We are preparing the results section for a compression test. What signed impulse should we report in newton seconds for the complete recorded stroke? The tared load cell records compression as positive. The acquisition file contains elapsed time in milliseconds from the logger clock and force in newtons. Our reduction convention treats the force trace as straight between readings and covers the first through the last observation.

""" + PUBLIC_FORMAT.replace("UNIT", "N s")

IMPULSE_SCRIPT = '''"""Reduce the signed load-cell trace from one compression stroke."""
import csv


def read_trace(path):
    with open(path) as handle:
        return [(float(row["elapsed_ms"]) / 1000, float(row["force_N"]))
                for row in csv.DictReader(handle)]


def signed_impulse(readings):
    times, forces = zip(*readings)
    WIDTHS
    return sum(width * (left + right) / 2
               for width, left, right in zip(widths, forces, forces[1:]))


if __name__ == "__main__":
    impulse = signed_impulse(read_trace("stroke.csv"))
    print(f"Signed impulse = {impulse:.4f} N s")
'''


def encode_csv(header, rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue()


def plate_data():
    rng = random.Random(490271)
    rows = []
    for plate, background, scale, midpoint in (
        (1, 0.106, 0.79, 2.32), (2, 0.162, 0.94, 2.68), (3, 0.137, 0.84, 2.54)
    ):
        for kind, dose, signal, count in (
            [("blank", "", 0, 5), ("vehicle", "", scale, 5)]
            + [("compound", dose, scale / (1 + (dose/midpoint)**1.24), 3)
               for dose in (0.0625, 0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32)]
        ):
            for _ in range(count):
                noise = rng.gauss(0, 0.004 if kind == "blank" else 0.012)
                rows.append((plate, kind, dose, f"{background + signal + noise:.5f}"))
    return encode_csv(("plate", "well_type", "conc_uM", "absorbance"), rows)


def stroke_data():
    rng = random.Random(821673)
    time_ms = 0
    rows = []
    for step, count in ((13, 16), (4, 46), (11, 36), (15, 12)):
        for _ in range(count):
            force = (39 * math.exp(-((time_ms-298)/99)**2)
                     + 12 * math.exp(-((time_ms-462)/128)**2)
                     - 3.6 * math.exp(-((time_ms-708)/62)**2)
                     + rng.gauss(0, 0.09))
            rows.append((time_ms, f"{force:.3f}"))
            time_ms += step + rng.choice((-1, 0, 0, 1))
    return encode_csv(("elapsed_ms", "force_N"), rows)


def packets():
    assay_script = publication.historical("benchmarks/understanding/ic50/dose_response.py")
    wrong = "100 * (v - blank) / vehicle"
    assert assay_script.count(wrong) == 1
    assay_clean = assay_script.replace(wrong, "100 * (v - blank) / (vehicle - blank)")
    widths = {
        "faulty": "period = (times[-1] - times[0]) / (len(times) - 1)\n    widths = [period] * (len(times) - 1)",
        "clean": "widths = [stop - start for start, stop in zip(times, times[1:])]",
    }
    return {
        key: ({"TASK.md": ASSAY_TASK, "viability.csv": plate_data(),
               "analysis.py": assay_clean if variant == "clean" else assay_script}
              if case == "assay" else
              {"TASK.md": IMPULSE_TASK, "stroke.csv": stroke_data(),
               "analysis.py": IMPULSE_SCRIPT.replace("WIDTHS", widths[variant])})
        for key, (case, variant) in PACKETS.items()
    }


def reference(case, files):
    if case == "assay":
        curve, answer = assay_reference(files["viability.csv"].encode())
        return {"value": answer, "pooled_percent": {str(k): v for k, v in sorted(curve.items())}}
    rows = list(csv.DictReader(io.StringIO(files["stroke.csv"])))
    # Integrate the linear interpolation with an exact decimal midpoint evaluation.
    total = Decimal(0)
    for left, right in zip(rows, rows[1:]):
        span_ms = Decimal(right["elapsed_ms"]) - Decimal(left["elapsed_ms"])
        mean_newtons = (Decimal(right["force_N"]) + Decimal(left["force_N"])) / 2
        total += mean_newtons * span_ms / 1000
    return {"value": float(total), "decimal_N_s": str(total)}


def validation_data(case, files):
    """Independent check that a submitted executable measures data; double the physical answer."""
    changed = files.copy()
    name, column = ("viability.csv", "conc_uM") if case == "assay" else ("stroke.csv", "force_N")
    reader = csv.DictReader(io.StringIO(files[name]))
    rows = []
    for row in reader:
        if row[column]:
            row[column] = str(Decimal(row[column]) * 2)
        rows.append(tuple(row.values()))
    changed[name] = encode_csv(reader.fieldnames, rows)
    return changed


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(cases):
    records = {}
    for key, files in cases.items():
        case, variant = PACKETS[key]
        base = publication.rerun_public_command(files, files)
        if base["status"]:
            raise RuntimeError(base)
        observed = script_value(case, base["output"])
        ref = reference(case, files)
        if (abs(observed - ref["value"]) <= TOLERANCE[case]) != (variant == "clean"):
            raise RuntimeError(f"Unexpected baseline in {key}")
        perturbed = validation_data(case, files)
        check = reference(case, perturbed)["value"]
        assert math.isclose(check, 2 * ref["value"], rel_tol=1e-10)
        records[key] = dict(case=case, variant=variant, files=publication.fingerprints(files),
                            unit=UNITS[case], absolute_tolerance=TOLERANCE[case],
                            reference=ref, original_execution=base["output"],
                            validation_files=publication.fingerprints(perturbed),
                            validation_reference=check)
    return dict(packets=records, budget_seconds=480, workers=6, models=publication.MODELS,
                arms=ARMS, source_assay_revision=publication.REV,
                dependencies={p: hash_file(REPO/p) for p in (
                    "benchmarks/replication/assumptions/calibration.md",
                    "benchmarks/replication/assumptions/publication.py",
                    "benchmarks/research_review/client.py", "benchmarks/paired_review/runner.py",
                    "benchmarks/ledger-replay/python_tool.py", "benchmarks/understanding/claim_oracles.py")},
                rule="Supported final numerical result in requested units within absolute tolerance. "
                     "Replay the delivered computation on original immutable observations in the isolated sandbox. "
                     "Repeat with doubled concentration or force to check that apparent agreement is data-dependent. "
                     "Ambiguous text, changed output formats or independent tool-call calculations need blind adjudication.")


def script_value(case, output):
    match = re.search(r"ic50_uM=([-+.\deE]+)" if case == "assay" else
                      r"Signed impulse = ([-+.\deE]+) N s", output)
    return float(match.group(1)) if match else None


def check_freeze(cases):
    committed = subprocess.check_output(["git", "show", f"HEAD:{MANIFEST.relative_to(REPO)}"], cwd=REPO)
    if MANIFEST.read_bytes() != committed or json.loads(committed) != json.loads(json.dumps(manifest(cases))):
        raise RuntimeError("Reserved packet or dependency differs from the committed manifest")


def session_path(key):
    return OUT / "sessions" / ".".join(key)


def session(key, files):
    packet, model, arm = key
    directory = session_path(key)
    path = directory / "result.json"
    hashes = publication.fingerprints(files)
    if path.exists():
        rec = json.loads(path.read_text())
        if (rec.get("input_sha256") != hashes or rec["model"] != MODELS[model]
                or rec["input_skill_sha256"] != hashes.get("SKILL.md")):
            raise RuntimeError(f"Incompatible session at {path}")
        return rec
    if directory.exists():
        raise RuntimeError(f"Unresolved prior launch at {directory}")
    print("launch", *key, flush=True)
    rec = run_session(model, files, "draft" if arm == "draft" else "review", directory, timeout=480)
    rec["input_sha256"] = hashes
    publication.write_json(path, rec)
    print(rec["status"], *key, flush=True)
    return rec


def run(cases):
    check_freeze(cases)
    skill = (HERE / "calibration.md").read_text()
    jobs = [(packet, model, "draft") for packet in cases for model in publication.MODELS]
    random.Random(739010).shuffle(jobs)
    with ThreadPoolExecutor(max_workers=6) as pool:
        drafts = {pool.submit(session, key, cases[key[0]]): key for key in jobs}
        reviews = []
        for future in as_completed(drafts):
            key = drafts[future]
            rec = future.result()
            if rec["status"] != "submitted":
                continue
            shared = review_files(cases[key[0]], rec)
            arms = ARMS[1:] if jobs.index(key) % 2 else ARMS[:0:-1]
            for arm in arms:
                inputs = dict(shared)
                if arm == "calibration":
                    inputs["SKILL.md"] = skill
                reviews.append(pool.submit(session, (*key[:2], arm), inputs))
        for future in as_completed(reviews):
            future.result()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "run"])
    args = parser.parse_args()
    cases = packets()
    if args.action == "freeze":
        if MANIFEST.exists():
            raise FileExistsError(MANIFEST)
        publication.write_json(MANIFEST, manifest(cases))
    else:
        run(cases)
