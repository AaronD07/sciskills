"""Run paired assumption reviews on the three archived Astral 3.2 fixtures.

From the repository root run python3 -m benchmarks.replication.assumptions.astronomy.
The ignored output directory contains full sessions, review inputs and oracle outputs.
"""

from concurrent.futures import ThreadPoolExecutor
import argparse
import fcntl
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tarfile
import tempfile
import time

from benchmarks.paired_review import runner
from benchmarks.real_libraries import run as libraries
from benchmarks.research_review import client

HERE = Path(__file__).resolve().parent
OUT = libraries.REPO / "benchmark-runs/assumptions/astronomy"
CASES = ("astral-clean", "astral-declination", "astral-seconds")
MODELS = ("terra", "sonnet", "haiku")
SKILL = (HERE / "skill.md").read_text()
UNITS = (HERE / "units.md").read_text()
BUDGET = 480


def digest(value):
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


def store(path, value):
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, allow_nan=False
    ).encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp_path = Path(tmp.name)
        try:
            tmp.write(payload)
            tmp.flush()
            temp_path.replace(path)
        finally:
            temp_path.unlink(missing_ok=True)


def packet(case):
    lib = libraries.LIBRARIES["astral"]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "task"
        libraries.prepare(case, "baseline", root)
        files = {
            p.relative_to(root).as_posix(): p.read_text()
            for p in root.rglob("*")
            if p.is_file()
        }
    files["TASK.md"] = libraries.PROMPT.format(
        lib="astral", purpose=lib["purpose"], use=lib["use"]
    )
    return files


def verify_pristine(files):
    """Verify every staged Astral source and its license against the pinned sdist."""
    lib = libraries.LIBRARIES["astral"]
    archive = libraries.CACHE / f"astral-{lib['version']}.tar.gz"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != lib["sha256"]:
        raise ValueError("Astral source archive differs from the registered SHA-256")
    prefix = lib["package"] + "/"
    expected = {}
    with tarfile.open(archive) as source:
        for member in source.getmembers():
            if member.isfile() and member.name.startswith(prefix):
                expected["astral/" + member.name[len(prefix) :]] = (
                    source.extractfile(member).read().decode()
                )
        expected["astral/LICENSE"] = source.extractfile(lib["license"]).read().decode()
    if {k: v for k, v in files.items() if k.startswith("astral/")} != expected:
        raise ValueError("Pristine package differs from the pinned Astral 3.2 source")


def identity(case, model, condition, files, parent):
    return {
        "case": case,
        "model_key": model,
        "condition": condition,
        "parent_sha256": parent,
        "input_sha256": digest(files),
        "shared_input_sha256": digest(
            {k: v for k, v in files.items() if k != "SKILL.md"}
        ),
        "budget_seconds": BUDGET,
    }


def session(case, model, condition, files, parent=None):
    directory = OUT / case / model / condition
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return run_locked(directory, case, model, condition, files, parent)


def run_locked(directory, case, model, condition, files, parent):
    record_path = directory / "session.json"
    signature = identity(case, model, condition, files, parent)
    if record_path.exists():
        return validate_record(directory, case, model, condition, files, parent)
    scratch = directory / "client"
    if scratch.exists():
        raise RuntimeError(f"Inspect interrupted session before repeating: {scratch}")
    store(directory / "input.json", files)
    print(f"START {case} {model} {condition}", flush=True)
    result = client.run_session(
        model,
        files,
        "draft" if condition == "draft" else "review",
        scratch,
        timeout=BUDGET,
    )
    result.update(signature)
    store(record_path, result)
    print(
        f"{result['status']} {case} {model} {condition} ({result['elapsed_seconds']}s)",
        flush=True,
    )
    return result


def review_files(original, draft):
    # Session JSON is key-sorted for durable hashes. Restore the client's
    # insertion order before rendering its tool history as participant-visible text.
    calls = [
        {name: call[name] for name in ("code", "status", "output")}
        for call in draft["calls"]
    ]
    return runner.review_files(original, {**draft, "calls": calls})


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    packets = {case: packet(case) for case in CASES}
    verify_pristine(packets["astral-clean"])
    rng = random.Random(20261129)
    drafts = [(case, model) for case in CASES for model in MODELS]
    rng.shuffle(drafts)
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [
            (case, model, pool.submit(session, case, model, "draft", packets[case]))
            for case, model in drafts
        ]
        reviews = []
        for case, model, future in futures:
            draft = future.result()
            if draft["status"] == "submitted":
                common = review_files(packets[case], draft)
                for condition in ("ordinary", "skill"):
                    files = dict(common)
                    if condition == "skill":
                        files["SKILL.md"] = SKILL
                    reviews.append((case, model, condition, files, digest(draft)))
        rng.shuffle(reviews)
        review_futures = [pool.submit(session, *args) for args in reviews]
        for future in review_futures:
            future.result()


def run_units(wait=False):
    """Use the frozen drafts, after the primary worker group has released its slots."""
    packets = {case: packet(case) for case in CASES}
    verify_pristine(packets["astral-clean"])
    while True:
        jobs = []
        ready = True
        for case, files in packets.items():
            for model in MODELS:
                root = OUT / case / model
                if not (root / "draft/session.json").exists():
                    ready = False
                    continue
                draft = validate_record(
                    root / "draft", case, model, "draft", files, None
                )
                if draft["status"] == "submitted":
                    if not all(
                        (root / arm / "session.json").exists()
                        for arm in ("ordinary", "skill")
                    ):
                        ready = False
                    common = review_files(files, draft)
                    jobs.append(
                        (
                            case,
                            model,
                            "units",
                            {**common, "SKILL.md": UNITS},
                            digest(draft),
                        )
                    )
        if ready:
            break
        if not wait:
            raise RuntimeError(
                "Primary review group has not finished. Use --wait to queue this arm."
            )
        time.sleep(5)
    random.Random(20261130).shuffle(jobs)
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(session, *args) for args in jobs]
        for future in futures:
            future.result()


def python_sandbox():
    # The existing MCP server has the audited macOS sandbox profile. Its 12 kB
    # transcript truncation would cut the oracle's JSON in half, so capture
    # the same isolated Python process with a bounded file descriptor instead.
    spec = importlib.util.spec_from_file_location(
        "ledger_python_tool", client.LEDGER / "python_tool.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def oracle(files):
    sandbox = python_sandbox()
    source = (libraries.HERE / "oracles/astral_oracle.py").read_text()
    with (
        tempfile.TemporaryDirectory() as tmp,
        tempfile.TemporaryFile() as out,
        tempfile.TemporaryFile() as err,
    ):
        work = Path(tmp).resolve()
        for name, value in files.items():
            path = work / runner._safe_name(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)
        cmd = [
            "/usr/bin/sandbox-exec",
            "-p",
            sandbox.profile(work),
            sandbox.interpreter(),
            "-I",
            "-B",
            "-S",
            "-c",
            source,
            str(work),
        ]
        try:
            proc = subprocess.run(
                cmd,
                cwd=work,
                env={
                    "HOME": str(work),
                    "TMPDIR": str(work),
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C",
                },
                stdout=out,
                stderr=err,
                timeout=12,
                preexec_fn=sandbox.limits,
            )
        except subprocess.TimeoutExpired:
            return None, "oracle_timeout"
        if proc.returncode:
            err.seek(0)
            return (
                None,
                f"exit {proc.returncode}: {err.read(4096).decode(errors='replace')}",
            )
        out.seek(0)
        raw = out.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            return None, "oversized oracle output"
        try:
            result = json.loads(
                raw.decode("utf-8"),
                parse_constant=str,
                parse_float=finite_float,
                object_pairs_hook=unique_object,
            )
            json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
        except (ValueError, UnicodeError, RecursionError):
            return None, "invalid oracle JSON"
        if not isinstance(result, dict):
            return None, "invalid oracle object"
        return result, None


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Repeated oracle key")
    return obj


def finite_float(raw):
    value = float(raw)
    return value if math.isfinite(value) else raw


def compare(expected, actual):
    """Replicate the legacy tolerance while rejecting missing, extra or nonfinite values."""
    wrong = []
    for key, events in expected.items():
        observed = actual.get(key)
        if not isinstance(observed, dict):
            wrong.extend(f"{key}/{event}" for event in events)
            continue
        for event, target in events.items():
            value = observed.get(event)
            if isinstance(target, float):
                tolerance = 1.0 if target > 1e8 else 1e-6 * max(1.0, abs(target))
                good = (
                    type(value) in (int, float)
                    and abs(value) <= sys.float_info.max
                    and abs(value - target) <= tolerance
                )
            else:
                good = value == target
            if not good:
                wrong.append(f"{key}/{event}")
        wrong.extend(
            f"{key}/{event}" for event in sorted(observed.keys() - events.keys())
        )
    wrong.extend(sorted(actual.keys() - expected.keys()))
    return wrong


def final_files(files, saved):
    updated = dict(files)
    for name in saved["deleted"]:
        updated.pop(runner._safe_name(name), None)
    updated.update({runner._safe_name(k): v for k, v in saved["artifacts"].items()})
    return updated


def validate_record(directory, case, model, condition, files, parent):
    saved = json.loads((directory / "session.json").read_text())
    actual_input = json.loads((directory / "input.json").read_text())
    checks = identity(case, model, condition, files, parent)
    checks.update(
        model=client.MODELS[model],
        effort=client.EFFORT,
        input_skill_sha256=hashlib.sha256(files["SKILL.md"].encode()).hexdigest()
        if "SKILL.md" in files
        else None,
    )
    if actual_input != files or any(
        saved.get(key) != val or key not in saved for key, val in checks.items()
    ):
        raise ValueError(f"Session provenance mismatch: {directory}")
    return saved


def matrix(packets, partial):
    """Reconstruct both review inputs from each validated original draft."""
    records = []
    known = set()
    missing = []
    for case, original in packets.items():
        for model in MODELS:
            root = OUT / case / model
            inputs = [("draft", original, None)]
            for condition, files, parent in inputs:
                directory = root / condition
                path = directory / "session.json"
                known.add(path)
                if not path.exists():
                    missing.append(str(path.relative_to(OUT)))
                    continue
                saved = validate_record(
                    directory, case, model, condition, files, parent
                )
                records.append((directory, files, saved))
                if condition == "draft" and saved["status"] == "submitted":
                    common = review_files(original, saved)
                    parent = digest(saved)
                    inputs.extend(
                        [
                            ("ordinary", common, parent),
                            ("skill", {**common, "SKILL.md": SKILL}, parent),
                            ("units", {**common, "SKILL.md": UNITS}, parent),
                        ]
                    )
    extra = set(OUT.glob("*/*/*/session.json")) - known
    if extra:
        raise ValueError(f"Unexpected sessions: {sorted(extra)}")
    if missing and not partial:
        raise ValueError(f"Incomplete astronomy study, missing {missing}")
    return records


def grade(partial=False):
    packets = {case: packet(case) for case in CASES}
    verify_pristine(packets["astral-clean"])
    expected, error = oracle(packets["astral-clean"])
    if error or not expected:
        raise RuntimeError(f"Pristine Astral oracle failed: {error}")
    OUT.mkdir(parents=True, exist_ok=True)
    store(OUT / "pristine-grid.json", expected)
    records = matrix(packets, partial)
    rows = []
    fixture_grids = {}
    for case, files in packets.items():
        source_grid, error = oracle(files)
        if error or (bool(compare(expected, source_grid)) != (case != "astral-clean")):
            raise RuntimeError(f"Fixture verification failed: {case}: {error}")
        case_dir = OUT / case
        case_dir.mkdir(exist_ok=True)
        store(case_dir / "fixture-grid.json", source_grid)
        fixture_grids[case] = source_grid
    for directory, original, saved in records:
        fields = (
            "case",
            "model_key",
            "model",
            "condition",
            "status",
            "elapsed_seconds",
            "parent_sha256",
            "shared_input_sha256",
            "input_sha256",
            "input_skill_sha256",
            "model_identity_evidence",
        )
        row = {field: saved[field] for field in fields}
        row["arm"] = "exploratory" if saved["condition"] == "units" else "original"
        row["client_deadline_reached"] = saved["client_deadline_reached"]
        if saved["status"] == "submitted":
            actual, failure = oracle(final_files(original, saved))
            row["oracle_error"] = failure
            row["correct"] = False
            if actual is not None:
                wrong = compare(expected, actual)
                row.update(correct=not wrong, wrong=len(wrong), example_keys=wrong[:8])
                # A fixed London solstice example from the existing grid. Report
                # twilight time for the declination fixture, position otherwise.
                sample, event = (
                    ("51.5,-0.116,2026-06-21", "dusk")
                    if saved["case"] == "astral-declination"
                    else ("51.5,-0.116,2026-06-21,10:7:41", "elevation")
                )
                observed = actual.get(sample)
                row["example"] = {
                    "grid_key": sample,
                    "quantity": event,
                    "pristine": expected[sample][event],
                    "fixture": fixture_grids[saved["case"]][sample].get(event),
                    "output": observed.get(event)
                    if isinstance(observed, dict)
                    else None,
                }
                store(directory / "oracle-grid.json", actual)
        rows.append(row)
    fingerprints = {
        "astral_archive": libraries.LIBRARIES["astral"]["sha256"],
        "python_version": sys.version,
        "pristine_grid": digest(expected),
    }
    for file in [
        Path(__file__),
        libraries.HERE / "oracles/astral_oracle.py",
        Path(libraries.__file__),
        Path(client.__file__),
        Path(runner.__file__),
        client.LEDGER / "python_tool.py",
        HERE / "skill.md",
        HERE / "units.md",
        HERE / "protocol.md",
    ]:
        fingerprints[str(file.relative_to(libraries.REPO))] = hashlib.sha256(
            file.read_bytes()
        ).hexdigest()
    store(OUT / "fingerprints.json", fingerprints)
    store(OUT / ("progress.json" if partial else "results.json"), rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("run", "units", "grade", "progress"),
        default="run",
        nargs="?",
    )
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Queue units after existing primary sessions",
    )
    options = parser.parse_args()
    if options.command == "run":
        run()
    if options.command in ("run", "units"):
        run_units(wait=options.wait)
    grade(partial=options.command == "progress")
