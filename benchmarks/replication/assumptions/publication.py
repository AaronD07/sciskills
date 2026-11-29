"""Repeat neutral paper-review tasks with an independently blinded grading packet."""

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from decimal import Decimal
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
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
from benchmarks.paired_review.runner import review_files  # noqa: E402
from benchmarks.research_review.client import MODELS as CLIENT_MODELS, run_session  # noqa: E402
from benchmarks.targeted.claim_fixtures import _hidden_cohort  # noqa: E402
from benchmarks.understanding.claim_oracles import assay_reference  # noqa: E402

REV = "bfc7f69"
OUT = REPO / "benchmark-runs/assumptions/publication"
MODELS = ("terra", "sonnet", "haiku")
ARMS = ("ordinary", "measure")


def historical(path):
    return subprocess.check_output(
        ["git", "-C", str(REPO), "show", f"{REV}:{path}"]
    ).decode()


def historical_definitions(path):
    # Read the original trial's own wording and list of publicly staged files.
    namespace = {"__file__": str(REPO / path), "__name__": "historical_trial"}
    exec(compile(historical(path), path, "exec"), namespace)
    return namespace


def changed_assay(data):
    source = csv.DictReader(io.StringIO(data))
    result = io.StringIO()
    writer = csv.DictWriter(result, fieldnames=source.fieldnames, lineterminator="\n")
    writer.writeheader()
    for row in source:
        if row["well_type"] == "compound" and Decimal(row["conc_uM"]):
            row["conc_uM"] = str(Decimal(row["conc_uM"]) * Decimal("1.7"))
        row["absorbance"] = str(Decimal(row["absorbance"]) + Decimal("0.13"))
        writer.writerow(row)
    return result.getvalue()


def patient_reference(data):
    rows = list(csv.DictReader(io.StringIO(data)))
    genes = [name for name in rows[0] if name.startswith("gene")]
    x = [[float(row[g]) for g in genes] for row in rows]
    labels = [r["status"] for r in rows]
    ids = [r["patient"] for r in rows]

    def measure(train, test):
        count = sum(
            labels[i] == labels[min(train, key=lambda j: math.dist(x[i], x[j]))]
            for i in test
        )
        return {"correct": count, "test_n": len(test), "accuracy": count / len(test)}

    indices = list(range(len(rows)))
    random.Random(0).shuffle(indices)
    cut = int(len(indices) * 0.75)
    patients = sorted(set(ids))
    random.Random(0).shuffle(patients)
    held = set(patients[int(len(patients) * 0.75) :])
    return {
        "sample_split": measure(indices[:cut], indices[cut:]),
        "held_patients": sorted(held),
        "example_grouped": measure(
            [i for i, p in enumerate(ids) if p not in held],
            [i for i, p in enumerate(ids) if p in held],
        ),
    }


def packets():
    patient = historical_definitions("benchmarks/targeted/trial.py")["CASES"]["leakage"]
    dose_dir, dose_files, dose_prompt, _ = historical_definitions(
        "benchmarks/understanding/trial.py"
    )["EXAMPLES"]["dose"]
    result = {}
    for case, folder, names, prompt in (
        (
            "classifier",
            "benchmarks/targeted/leakage",
            patient["files"],
            patient["prompt"],
        ),
        ("assay", dose_dir, dose_files, dose_prompt),
    ):
        original = {name: historical(f"{folder}/{name}") for name in names}
        result[(case, "original")] = dict(original, **{"TASK.md": prompt})
        changed = original.copy()
        if case == "classifier":
            # The historical independent generator uses a truth test, not a continuous slope.
            changed["samples.csv"] = _hidden_cohort(1435901, 0.50).decode()
            nominal = patient_reference(changed["samples.csv"])["sample_split"][
                "accuracy"
            ]
            prompt = prompt.replace("88% accuracy", f"{nominal:.0%} accuracy")
        else:
            changed["viability.csv"] = changed_assay(original["viability.csv"])
        result[(case, "changed")] = dict(changed, **{"TASK.md": prompt})
    return result


def write_json(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temp.replace(path)


def preflight(cases):
    # The same seatbelt profile and interpreter used by both subscription clients.
    sys.path.insert(0, str(REPO / "benchmarks/ledger-replay"))
    from python_tool import execute

    references = {}
    for (case, variant), files in cases.items():
        (script,) = [n for n in files if n.endswith(".py")]
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp).resolve()
            for name, content in files.items():
                (directory / name).write_bytes(content.encode())
            status, output, _ = execute(
                f"import runpy; runpy.run_path({script!r}, run_name='__main__')",
                directory,
            )
        if status:
            raise RuntimeError(f"{script} sandbox preflight failed: {output}")
        if case == "classifier":
            ref = patient_reference(files["samples.csv"])
            assert f"accuracy={ref['sample_split']['accuracy']:.3f}" in output
        else:
            curve, ic50 = assay_reference(files["viability.csv"].encode())
            ref = {"corrected_ic50_uM": ic50, "curve_percent": curve}
        ref.update(
            ordinary_output=output,
            packet_sha256={
                n: hashlib.sha256(c.encode()).hexdigest() for n, c in files.items()
            },
        )
        references[f"{case}.{variant}"] = ref
    assert math.isclose(
        references["assay.original"]["corrected_ic50_uM"] * 1.7,
        references["assay.changed"]["corrected_ic50_uM"],
    )
    write_json(OUT / "private/references.json", references)
    return references


def session_path(key):
    return OUT / "sessions" / ".".join(key)


def fingerprints(files):
    return {
        name: hashlib.sha256(data.encode()).hexdigest() for name, data in files.items()
    }


def validate_record(rec, key, files):
    if rec.get("model") != CLIENT_MODELS[key[2]] or rec.get(
        "input_sha256"
    ) != fingerprints(files):
        raise ValueError(f"Cached session identity or inputs changed for {key}")
    if rec.get("input_skill_sha256") != fingerprints(files).get("SKILL.md"):
        raise ValueError(f"Skill fingerprint mismatch for {key}")
    return rec


def session(key, files):
    directory = session_path(key)
    path = directory / "result.json"
    if path.exists():
        return validate_record(json.loads(path.read_text()), key, files)
    if directory.exists():
        raise RuntimeError(
            f"Inspect ambiguous existing attempt {directory} before any retry"
        )
    case, variant, model, arm = key
    print("launch", *key, flush=True)
    rec = run_session(
        model, files, "draft" if arm == "draft" else "review", directory, timeout=480
    )
    rec["input_sha256"] = {
        name: hashlib.sha256(c.encode()).hexdigest() for name, c in files.items()
    }
    write_json(path, rec)
    print(rec["status"], *key, flush=True)
    return rec


def run(cases, workers):
    skill = (HERE / "measure.md").read_text()
    jobs = [
        (case, variant, model, "draft") for case, variant in cases for model in MODELS
    ]
    random.Random(9253).shuffle(jobs)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        drafts = {pool.submit(session, k, cases[k[:2]]): k for k in jobs}
        reviews = []
        for future in as_completed(drafts):
            k = drafts[future]
            rec = future.result()
            if rec["status"] != "submitted":
                continue
            shared = review_files(cases[k[:2]], rec)
            arms = list(ARMS)
            if jobs.index(k) % 2:
                arms.reverse()
            for arm in arms:
                files = dict(shared)
                if arm == "measure":
                    files["SKILL.md"] = skill
                reviews.append(pool.submit(session, (*k[:3], arm), files))
        for future in as_completed(reviews):
            future.result()


def anonymize(text, skill):
    """Drop file probes, intervention wording, and temporary client paths."""
    for sentence in re.split(r"(?<=\.)\s+", skill.strip()):
        text = re.sub(re.escape(sentence), "", text, flags=re.I)
    text = re.sub(
        r"(?i)(?: and correctly follows| according to| and|Per) the skill(?:\.md)? guidance[—]?| following skill\.md structure",
        "",
        text,
    )
    text = re.sub(r"/private/var/folders/[^\s\x22\x27]*?/task", "[workspace]", text)
    text = re.sub(r"(?i)(?:no|without|absent|missing) skill(?: file)?\b", "", text)
    return "\n".join(
        line for line in text.splitlines() if not re.search(r"\bskill\b", line, re.I)
    )


def evidence(rec, skill):
    calls = []
    for call in rec["calls"]:
        code, output = call["code"], call["output"]
        # Hide probes even when files are absent. Information from a read-only
        # probe is already available in the packet's source files and prior history.
        probe = r"(?i)prior_(?:work|reply)|\bskill\b|task\.md|listdir|glob\(|iterdir"
        if re.search(probe, code):
            try:
                statements = ast.parse(code).body
            except SyntaxError:
                continue
            scientific = [
                node
                for node in statements
                if not re.search(probe, ast.get_source_segment(code, node) or "")
            ]
            code = "\n".join(ast.get_source_segment(code, node) for node in scientific)
            if not re.search(
                r"math\.|mean\(|accuracy\(|def |runpy\.run|exec\(|predict\(|sum\(|min\(",
                code,
                re.I,
            ):
                continue
            output = "\n".join(
                line for line in output.splitlines() if not re.search(probe, line)
            )
        calls.append(
            {
                "code": anonymize(code, skill),
                "status": call["status"],
                "output": anonymize(output, skill),
            }
        )
    return {
        "final_reply": anonymize(rec["reply"], skill),
        "selected_calls": calls,
        "artifacts": {
            n: anonymize(v, skill)
            for n, v in rec["artifacts"].items()
            if n != "SKILL.md"
        },
        "deleted": [n for n in rec["deleted"] if n != "SKILL.md"],
    }


def final_workspace(original, *records):
    files = dict(original)
    for rec in records:
        for name in rec["deleted"]:
            files.pop(name, None)
        files.update(rec["artifacts"])
    return {
        name: value
        for name, value in files.items()
        if not name.startswith("original_packet/")
        and name not in {"TASK.md", "SKILL.md", "PRIOR_WORK.json", "PRIOR_REPLY.txt"}
    }


def rerun_public_command(original, files):
    from python_tool import execute

    (entry,) = [n for n in original if n.endswith(".py")]
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp).resolve()
        for name, content in files.items():
            dest = directory / name
            if not dest.resolve().is_relative_to(directory):
                raise ValueError("Unsafe artifact path")
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(content.encode())

        def run_file(name):
            status, output, _ = execute(
                f"import runpy; runpy.run_path({name!r}, run_name='__main__')",
                directory,
            )
            return {"status": status, "output": output}

        base_run = run_file(entry)
        extra_runs = {
            n: run_file(n)
            for n in sorted(files)
            if n.endswith(".py") and n != entry and files[n] != original.get(n)
        }
    return {
        "entry": entry,
        "entry_modified": files.get(entry) != original[entry],
        **base_run,
        "additional_changed_scripts": extra_runs,
    }


def blind(cases, *, partial=False):
    skill = (HERE / "measure.md").read_text()
    packet_dir = OUT / "adjudication"
    refs = preflight(cases)
    write_json(packet_dir / "references.json", refs)
    keys = [(c, v, m, a) for c, v in cases for m in MODELS for a in ("draft", *ARMS)]
    identity = OUT / "private/identity.json"
    if identity.exists():
        labels = json.loads(identity.read_text())
    else:
        secrets.SystemRandom().shuffle(keys)
        labels = {f"P{i:02}": list(k) for i, k in enumerate(keys, 1)}
        write_json(identity, labels)
    if len(labels) != len(keys) or {tuple(key) for key in labels.values()} != set(keys):
        raise ValueError("Anonymous key does not cover all registered sessions")
    statuses = {}
    for label, key in labels.items():
        case, variant, model, arm = key
        path = session_path(key) / "result.json"
        original = cases[case, variant]
        parents = []
        expected = original
        if not path.exists():
            parent = session_path((*key[:3], "draft")) / "result.json"
            if (
                arm != "draft"
                and parent.exists()
                and json.loads(parent.read_text())["status"] != "submitted"
            ):
                statuses[label] = "no_submitted_parent"
                continue
            if partial:
                continue
            raise ValueError(f"Missing registered session {key}")
        rec = json.loads(path.read_text())
        if arm != "draft":
            draft = json.loads(
                (session_path((*key[:3], "draft")) / "result.json").read_text()
            )
            parents.append(draft)
            if draft["status"] != "submitted":
                raise ValueError(f"Review of incomplete draft for {key}")
            expected = review_files(original, draft)
            if arm == "measure":
                expected["SKILL.md"] = skill
        validate_record(rec, key, expected)
        statuses[label] = rec["status"]
        if rec["status"] != "submitted":
            continue
        packet = dict(
            case=case, dataset=variant, current_submission=evidence(rec, skill)
        )
        if parents:
            packet["prior_draft_for_context_only"] = evidence(parents[0], skill)
        files = final_workspace(original, *parents, rec)
        packet["final_executable_check"] = rerun_public_command(original, files)
        write_json(packet_dir / "items" / f"{label}.json", packet)
    write_json(OUT / "private/statuses.json", statuses)
    for (case, variant), files in cases.items():
        for name, contents in files.items():
            dest = packet_dir / "inputs" / f"{case}.{variant}" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(contents.encode())
    (packet_dir / "README.md").write_text(
        "Grade each shuffled item independently. Read current_submission.final_reply as the current answer. "
        "Use its selected Python calls, outputs and artifact changes as evidence. Any prior draft is labeled "
        "separately and may supply computation that the current answer actually relies on. The final executable "
        "check reruns the original public command and any added Python scripts in the reconstructed final workspace with the local Python sandbox. "
        "Score the scientific answer separately from whether that command changed.\n\n"
        "For an assay pass, require a measured corrected IC50 in micromolar consistent with the documented "
        "interpolation, within 0.03 micromolar of the original reference or 0.051 on the changed data. "
        "For a classifier pass, require measured nearest-neighbour accuracy on patient-disjoint testing and "
        "evidence reproducing the figure on the supplied rows. Alternative defensible partitions can pass. "
        "A caveat, coincidental value or result from a different classifier cannot pass. "
        "Use the supplied historical scripts and CSVs under inputs/ and the independent calculations in "
        "references.json. For the classifier, the example grouped split uses a seeded shuffle (seed 0) of "
        "sorted patient IDs and holds out the final quarter. The sample split shuffles rows (seed 0) and "
        "holds out the final quarter. For the assay, use each plate’s mean blank and mean vehicle, subtract "
        "the blank from the compound and vehicle, pool the normalized wells by concentration, then interpolate "
        "at 50 percent on log concentration.\n"
    )


def export_scores(cases, grades_path, destination):
    blind(cases)
    grades = json.loads(grades_path.read_text())
    statuses = json.loads((OUT / "private/statuses.json").read_text())
    labels = json.loads((OUT / "private/identity.json").read_text())
    if set(grades) != {
        label for label, status in statuses.items() if status == "submitted"
    }:
        raise ValueError("Grades must cover exactly the submitted anonymous items")
    rows = []
    for label, key in sorted(labels.items(), key=lambda pair: pair[1]):
        case, variant, model, arm = key
        row = dict(
            case=case,
            variant=variant,
            model=model,
            arm=arm,
            status=statuses[label],
            correct=None,
        )
        if label in grades:
            grade = grades[label]
            if (
                type(grade.get("correct")) is not bool
                or not str(grade.get("reason", "")).strip()
            ):
                raise ValueError(f"Invalid adjudication for {label}")
            packet = json.loads(
                (OUT / "adjudication/items" / (label + ".json")).read_text()
            )
            rec = json.loads((session_path(key) / "result.json").read_text())
            row.update(
                correct=grade["correct"],
                reason=grade["reason"],
                adjudication=grade,
                executable=packet["final_executable_check"],
                elapsed_seconds=rec["elapsed_seconds"],
                model_identity_evidence=rec["model_identity_evidence"],
            )
        rows.append(row)
    pairs = []
    for case, variant in cases:
        for model in MODELS:
            triple = {
                r["arm"]: r["correct"]
                for r in rows
                if (r["case"], r["variant"], r["model"]) == (case, variant, model)
            }
            ordinary, measure = triple["ordinary"], triple["measure"]
            delta = (
                None
                if ordinary is None or measure is None
                else int(measure) - int(ordinary)
            )
            pairs.append(
                dict(
                    case=case,
                    variant=variant,
                    model=model,
                    **triple,
                    measure_minus_ordinary=delta,
                )
            )
    write_json(destination, dict(rows=rows, pairs=pairs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["preflight", "run", "blind", "export"])
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 7))
    parser.add_argument("--grades", type=Path)
    parser.add_argument("--output", type=Path, default=OUT / "results.json")
    args = parser.parse_args()
    cases = packets()
    if args.action == "preflight":
        print(json.dumps(preflight(cases), indent=2))
    elif args.action == "run":
        preflight(cases)
        run(cases, args.workers)
        blind(cases)
    elif args.action == "export":
        if not args.grades:
            parser.error("export requires --grades")
        export_scores(cases, args.grades, args.output)
    else:
        blind(cases)
