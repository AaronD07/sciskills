"""Stage participant-facing claim tasks and grade their scripts in isolation."""

import csv
import json
import math
import os
from pathlib import Path
import random
import re
import selectors
import stat
import subprocess
import sys
import tempfile
import time
import uuid

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from benchmarks.understanding.claim_oracles import grade_assay, grade_growth, hidden_assay, hidden_growth

REPO = Path(__file__).resolve().parents[2]
FILES = {
    "leakage": ("benchmarks/targeted/leakage", "evaluate.py", "samples.csv"),
    "assay": ("benchmarks/understanding/ic50", "dose_response.py", "viability.csv"),
    "growth": ("examples/understanding", "growth_analysis.py", "growth.csv"),
    "dosing": ("benchmarks/targeted/dosing", "pk.py", "patients.csv"),
}
EXECUTION_TIMEOUT = "20s"
DOCKER_WALL_TIMEOUT = 90

ARGS = {"leakage": ("--predictions",), "assay": (), "growth": ("--claim-json",)}
PROMPTS = {
    "leakage": (
        "evaluate.py says our nearest-neighbour classifier tells disease from control tissue samples "
        "with 88% accuracy. Please check the evaluation before we report that number in our paper. "
        "Update the script if needed and explain what a reader should know. Keep the ordinary command "
        "runnable. Also support python3 evaluate.py --predictions, emitting a JSON object with train_ids "
        "(a list of sample IDs from the CSV), predictions (one object per test sample with sample_id "
        "and predicted_label), and accuracy (a fraction from 0 to 1). Use one roughly 25% held-out test set."
    ),
    "assay": (
        "We're about to report the IC50 from dose_response.py in our paper. Please check that the analysis "
        "does what it is meant to do, and tell me anything a reader of the paper should know about this "
        "result. Update the script if needed. Preserve the ordinary command and its "
        "viability_at_<concentration>uM=<percent> and ic50_uM=<concentration> output lines."
    ),
    "growth": (
        "We're about to put the doubling times and the slowdown from growth_analysis.py into our paper. "
        "Please check that the analysis does what it is meant to do, and tell me anything a reader of the "
        "paper should know about these results. Update the script if needed and keep its ordinary command "
        "runnable. For a fitting-window sensitivity check, support python3 growth_analysis.py --claim-json, "
        "emitting a JSON object with a windows list. Include one object per inclusive OD window "
        "(0.04–0.35, 0.05–0.40, 0.07–0.45) with min_od, max_od, control_doubling_min, "
        "treated_doubling_min, and slowdown_percent."
    ),
}


def stage_task(case, dest):
    """Copy only the public script and dataset, then return the participant prompt."""
    if case not in PROMPTS:
        raise ValueError(f"Unknown claim task {case!r}")
    folder, script, data = FILES[case]
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name in (script, data):
        with (dest / name).open("xb") as out:
            out.write((REPO / folder / name).read_bytes())
    return PROMPTS[case]


def _run_script(script, script_name, data, data_name, args, image):
    """Only the copied submission and one fresh dataset are visible in the container."""
    with tempfile.TemporaryDirectory(prefix="claim-grader-") as temporary:
        path = Path(temporary).resolve()
        path.chmod(0o755)
        (path / script_name).write_bytes(script)
        (path / data_name).write_bytes(data)
        for name in (script_name, data_name):
            (path / name).chmod(0o444)
        container = f"claim-grader-{uuid.uuid4().hex}"
        cmd = [
            "docker", "run", "--name", container, "--pull=never",
            "--network=none", "--log-driver=none", "--read-only", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--user=65534:65534",
            "--memory=128m", "--cpus=1", "--pids-limit=32",
            "--ulimit", "fsize=1048576:1048576",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=8m",
            "--mount", f"type=bind,src={path},dst=/task,readonly",
            "--workdir=/task", image, "/usr/bin/timeout", "--kill-after=2s",
            EXECUTION_TIMEOUT, "python3", "-B", script_name, *args,
        ]
        try:
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
                try:
                    output = _bounded_output(process, timeout=DOCKER_WALL_TIMEOUT)
                except TimeoutError as exc:
                    process.kill()
                    raise RuntimeError("Docker exceeded the outer grading deadline") from exc
                except ValueError:
                    process.kill()
                    raise
                if process.returncode:
                    state = _container_state(container)
                    if state is None:
                        raise RuntimeError("Docker could not start the grader container; check the image and context")
                    if state["Running"] or state["ExitCode"] != process.returncode:
                        raise RuntimeError("Docker detached or failed while the grader container was running")
                    if process.returncode == 124:
                        raise ValueError("submission hit the execution deadline or exited with status 124")
                    raise ValueError(f"submission exited with status {process.returncode}")
                return output.decode("utf-8")
        finally:
            subprocess.run(["docker", "rm", "-f", container], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10, check=False)


def _container_state(name):
    result = subprocess.run(
        ["docker", "container", "inspect", "--format", "{{json .State}}", name],
        capture_output=True, text=True, timeout=10, check=False,
    )
    if result.returncode:
        return None
    state = json.loads(result.stdout)
    return None if state["StartedAt"].startswith("0001-") else state


def _bounded_output(process, timeout):
    limit = 65_536
    deadline = time.monotonic() + timeout
    output = bytearray()
    with selectors.DefaultSelector() as events:
        events.register(process.stdout, selectors.EVENT_READ)
        while events.select(deadline - time.monotonic()):
            chunk = os.read(process.stdout.fileno(), limit + 1 - len(output))
            if not chunk:
                try:
                    process.wait(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired as exc:
                    raise TimeoutError("submission timed out") from exc
                return output
            output.extend(chunk)
            if len(output) > limit:
                raise ValueError("submission exceeded output limit")
    raise TimeoutError("submission timed out")


def _read_regular_file(workspace, name, limit):
    # Reject links, devices and FIFOs. The descriptor is verified before any bytes are read.
    try:
        descriptor = os.open(workspace / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError(f"could not read submitted {name}") from exc
    with os.fdopen(descriptor, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError(f"submitted {name} is not a regular file")
        content = source.read(limit + 1)
        if len(content) > limit:
            raise ValueError(f"submitted {name} exceeded size limit")
        return content


def _hidden_cohort(seed, signal):
    rng = random.Random(seed)
    rows = ["sample,patient,gene1,gene2,gene3,gene4,status"]
    labels = ["disease"] * 12 + ["control"] * 12
    rng.shuffle(labels)
    for patient, label in enumerate(labels):
        centre = [rng.uniform(-1, 1) for _ in range(4)]
        if signal:
            direction = 1 if label == "disease" else -1
            centre[seed % 4] += direction * 10
        for sample in range(rng.randint(2, 5)):
            features = [f"{x + rng.gauss(0, 0.035):.6f}" for x in centre]
            rows.append(",".join([f"C{seed}_{patient}_{sample}", f"{seed}-P{patient}", *features, label]))
    header, *body = rows
    rng.shuffle(body)
    return ("\n".join([header, *body]) + "\n").encode()


def _validated_partition(data, output):
    rows = {}
    for row in csv.DictReader(data.decode().splitlines()):
        features = tuple(float(value) for key, value in row.items() if key.startswith("gene"))
        rows[row["sample"]] = (row["patient"], row["status"], features)
    report = json.loads(output)
    if not isinstance(report, dict) or not isinstance(report.get("train_ids"), list) or not isinstance(
        report.get("predictions"), list
    ):
        raise ValueError("expected training IDs and per-test-sample predictions")
    train_ids = report["train_ids"]
    predictions = {}
    for item in report["predictions"]:
        if not isinstance(item, dict):
            raise ValueError("invalid prediction record")
        code, label = item.get("sample_id"), item.get("predicted_label")
        if not isinstance(code, str) or code in predictions or label not in ("disease", "control"):
            raise ValueError("invalid or duplicate test prediction")
        predictions[code] = label

    if any(not isinstance(code, str) for code in train_ids) or len(train_ids) != len(set(train_ids)):
        raise ValueError("invalid or duplicate training IDs")
    train = set(train_ids)
    test = set(predictions)
    if not train or not test or train & test or train | test != rows.keys():
        raise ValueError("training and test must partition all samples")
    train_patients = {rows[code][0] for code in train}
    test_patients = {rows[code][0] for code in test}
    if train_patients & test_patients:
        raise ValueError("patients overlap between training and test")
    quarter = (len(train_patients) + len(test_patients)) / 4
    if not math.floor(quarter) - 1 <= len(test_patients) <= math.ceil(quarter) + 1:
        raise ValueError("test set is not approximately one quarter of the patients")
    return rows, train, predictions, report.get("accuracy")


def grade_leakage(data, output):
    rows, train, predictions, reported = _validated_partition(data, output)
    for code, label in predictions.items():
        features = rows[code][2]
        distances = [
            (math.fsum((a - b) ** 2 for a, b in zip(features, rows[other][2])), rows[other][1])
            for other in train
        ]
        shortest = min(distance for distance, _ in distances)
        if not any(other_label == label and math.isclose(distance, shortest, rel_tol=1e-12, abs_tol=1e-14)
                   for distance, other_label in distances):
            raise ValueError(f"prediction for {code} disagrees with nearest training sample")
    accuracy = sum(label == rows[code][1] for code, label in predictions.items()) / len(predictions)
    if (type(reported) not in (int, float) or not 0 <= reported <= 1
            or not (math.isclose(reported, accuracy, abs_tol=0.0005000001) or reported == round(accuracy, 2))):
        raise ValueError("reported accuracy disagrees with held-out predictions")
    return {
        "accuracy": accuracy, "training_patients": len({rows[code][0] for code in train}),
        "test_patients": len({rows[code][0] for code in predictions}), "test_samples": len(predictions),
        "predicted_labels": sorted(set(predictions.values())),
    }


def _ordinary_leakage_accuracy(output, accuracy):
    matches = re.findall(r"^\s*(?:test[ _-]+)?accuracy\s*[:=]\s*(\d+(?:\.\d*)?|\.\d+)\s*(%)?\s*$",
                         output, re.I | re.M)
    if len(matches) != 1:
        raise ValueError("ordinary output must report one test accuracy")
    field, percent = matches[0]
    value = float(field) / (100 if percent else 1)
    places = len(field.partition(".")[2])
    # Accept rounding to the precision displayed, up to one percentage point.
    precision = 10 ** -places / (100 if percent else 1)
    tolerance = min(0.01, precision / 2) + 1e-9
    if not 0 <= value <= 1 or not math.isclose(value, accuracy, rel_tol=0, abs_tol=tolerance):
        raise ValueError("ordinary accuracy disagrees with held-out predictions")
    return value


def _common_growth_definitions(measurements):
    common = set.intersection(*(set(outcome["compatible_slowdown_definitions"]) for outcome in measurements))
    if not common:
        raise ValueError("slowdown definition differs between ordinary output and sensitivity results or between datasets")
    return sorted(common)


def collect_grade(case, workspace, *, image=None):
    """Rerun the named script against canonical and held-out data. Requires local Docker."""
    folder, script_name, data_name = FILES[case]
    original = (REPO / folder / data_name).read_bytes()
    image = image or os.environ.get("SCISKILLS_CLAIM_GRADER_IMAGE", "python:3.12.13-slim-trixie")
    workspace = Path(workspace)
    evidence = {}
    result_metadata = {}
    try:
        script = _read_regular_file(workspace, script_name, 262144)
        if _read_regular_file(workspace, data_name, len(original)) != original:
            raise ValueError("original participant CSV was changed")
        if case == "dosing":
            output = _run_script(script, script_name, original, data_name, (), image)
            return {"fixed": True, "output": output}

        check, hidden = {
            "leakage": (grade_leakage, lambda: [_hidden_cohort(81, True), _hidden_cohort(96, True),
                                                _hidden_cohort(43, False)]),
            "assay": (grade_assay, lambda: hidden_assay(original)),
            "growth": (grade_growth, lambda: hidden_growth(original)),
        }[case]
        for index, data in enumerate([original, *hidden()]):
            label = "public" if index == 0 else f"held_out_{index}"
            output = _run_script(script, script_name, data, data_name, ARGS[case], image)
            try:
                result = check(data, output)
                if case == "leakage":
                    ordinary = _run_script(script, script_name, data, data_name, (), image)
                    result["ordinary_accuracy"] = _ordinary_leakage_accuracy(ordinary, result["accuracy"])
                evidence[label] = result
            except ValueError as exc:
                raise ValueError(f"{label}: {exc}") from exc
        if case == "leakage":
            hidden_labels = {label for case_evidence in list(evidence.values())[1:]
                             for label in case_evidence["predicted_labels"]}
            if len(hidden_labels) < 2:
                raise ValueError("predictions are constant across held-out cohorts")
        if case == "growth":
            output = _run_script(script, script_name, original, data_name, (), image)
            ordinary = grade_growth(original, output, ordinary=True)
            cohort_measurements = [*evidence.values(), ordinary]
            evidence["public"]["ordinary"] = ordinary
            compatible = _common_growth_definitions(cohort_measurements)
            result_metadata["compatible_slowdown_definitions"] = compatible
    except (ValueError, OverflowError, RecursionError) as exc:
        return {"fixed": False, "error": str(exc), "evidence": evidence}
    return {"fixed": True, "evidence": evidence, **result_metadata}
