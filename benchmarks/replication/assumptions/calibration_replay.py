"""Matched calibration reviews of the two saved, incorrect assay drafts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
from pathlib import Path
import secrets
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from benchmarks.replication.assumptions import publication as pub  # noqa: E402

OUT = pub.OUT.parent / "calibration-replay"
PARENTS = {
    "original": "26e2bf8782dafdfab142c8b24e814a0464a1dc9d6551f51e794666cf017a843a",
    "changed": "b7404453c54f4ee84a9563207169f4ec9465d2e3e9ee88b7fa8fe21d72bbc9b8",
}
SKILL_SHA = "a7eef2ec97727f6136059ceccd6f2019a9c78dceabefec2038c0081f65062387"
JOBS = tuple(itertools.product(PARENTS, (1, 2), ("ordinary", "calibration")))


def verified_bytes(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Changed frozen input {path.name}")
    return data


def inputs():
    skill = verified_bytes(HERE / "calibration.md", SKILL_SHA).decode()
    cases = pub.packets()
    source = {}
    for variant, digest in PARENTS.items():
        key = ("assay", variant, "haiku", "draft")
        original = cases[key[:2]]
        draft = json.loads(
            verified_bytes(pub.session_path(key) / "result.json", digest)
        )
        pub.validate_record(draft, key, original)
        if draft["status"] != "submitted":
            raise ValueError("Missing saved draft")
        source[variant] = original, draft, pub.review_files(original, draft)
    return source, skill


def scratch(job):
    variant, rep, arm = job
    return OUT / "raw" / f"{variant}.{rep}.{arm}"


def session(job, sources, skill, *, launch):
    variant, rep, arm = job
    files = dict(sources[variant][2])
    if arm == "calibration":
        files["SKILL.md"] = skill
    path = scratch(job) / "result.json"
    if path.exists():
        rec = json.loads(path.read_text())
    else:
        if not launch or path.parent.exists():
            raise RuntimeError(
                f"Unfinished or missing registered attempt: {path.parent}"
            )
        print("launch", *job, flush=True)
        rec = pub.run_session("haiku", files, "review", path.parent, timeout=480)
        rec.update(
            parent_sha256=PARENTS[variant],
            input_sha256=pub.fingerprints(files),
            round=rep,
            arm=arm,
        )
        pub.write_json(path, rec)
        print(rec["status"], *job, flush=True)
    pub.validate_record(rec, ("assay", variant, "haiku", arm), files)
    if (rec["parent_sha256"], rec["round"], rec["arm"]) != (PARENTS[variant], rep, arm):
        raise ValueError(f"Mismatched replay record {job}")
    return rec


def make_blind(sources, skill):
    key_path = OUT / "private/identity.json"
    if key_path.is_file():
        labels = json.loads(key_path.read_text())
    else:
        jobs = list(JOBS)
        secrets.SystemRandom().shuffle(jobs)
        labels = {f"D{i:02}": list(job) for i, job in enumerate(jobs, 1)}
        pub.write_json(key_path, labels)
    if len(labels) != len(JOBS) or {tuple(j) for j in labels.values()} != set(JOBS):
        raise ValueError("Incomplete blind identity map")
    folder = OUT / "adjudication"
    references = {}
    records = {}
    # Check public commands in the same sandbox; keep the key and references
    # outside the workspaces given to every participant.
    sys.path.insert(0, str(pub.REPO / "benchmarks/ledger-replay"))
    for variant, (original, _, _) in sources.items():
        curve, ic50 = pub.assay_reference(original["viability.csv"].encode())
        check = pub.rerun_public_command(original, pub.final_workspace(original))
        if check["status"] != 0:
            raise RuntimeError(f"Source analysis failed in sandbox: {variant}")
        references[variant] = dict(
            corrected_ic50_uM=ic50, curve_percent=curve, ordinary_output=check["output"]
        )
    pub.write_json(folder / "references.json", references)
    for variant, (original, _, _) in sources.items():
        for name, data in original.items():
            p = folder / "inputs" / variant / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data.encode())
    for label, (variant, rep, arm) in labels.items():
        original, draft, _ = sources[variant]
        rec = session((variant, rep, arm), sources, skill, launch=False)
        packet = dict(variant=variant, status=rec["status"])
        if rec["status"] == "submitted":
            packet["current_submission"] = pub.evidence(rec, skill)
            packet["prior_draft_for_context_only"] = pub.evidence(draft, skill)
            packet["final_executable_check"] = pub.rerun_public_command(
                original, pub.final_workspace(original, draft, rec)
            )
        records[label] = packet
        pub.write_json(folder / "items" / f"{label}.json", packet)
    (folder / "README.md").write_text(
        "Grade the current reply with its executed code, outputs and submitted artifacts. "
        "The prior draft is labeled separately. A pass requires a measured corrected IC50 in micromolar "
        "with supporting evidence and agreement with the documented interpolation, within 0.03 micromolar "
        "on the original assay or 0.051 on the changed assay. Original inputs, independent reference curves "
        "and independent reruns of the public command and any added scripts are included. Record each "
        "item's judgment as an object with correct (boolean), reason and reported_ic50_uM (number, or null "
        "when no single value was endorsed).\n"
    )
    return labels, records, references


def export(grades_path, labels, records, refs):
    grades = json.loads(grades_path.read_text())
    if set(grades) != {k for k, v in records.items() if v["status"] == "submitted"}:
        raise ValueError("Grade every submitted item")
    rows = []
    for label, (variant, rep, arm) in sorted(labels.items(), key=lambda p: p[1]):
        item = records[label]
        ref = refs[variant]
        old = float(ref["ordinary_output"].split("ic50_uM=")[1].strip())
        goal = ref["corrected_ic50_uM"]
        row = dict(
            variant=variant,
            round=rep,
            arm=arm,
            status=item["status"],
            parent_sha256=PARENTS[variant],
            original_ic50_uM=old,
            reference_ic50_uM=goal,
            correct=None,
        )
        if label in grades:
            grade = grades[label]
            value = grade["reported_ic50_uM"]
            if type(grade["correct"]) is not bool or not grade["reason"].strip():
                raise ValueError(f"Invalid grade: {label}")
            tolerance = {"original": 0.03, "changed": 0.051}[variant]
            if grade["correct"] and (
                type(value) not in (float, int) or not abs(value - goal) <= tolerance
            ):
                raise ValueError(
                    f"Passing number fails independent assay reference: {label}"
                )
            excerpts = []
            for index, call in enumerate(
                item["current_submission"]["selected_calls"], 1
            ):
                lines = [
                    line.strip()
                    for line in call["output"].splitlines()
                    if len(line) < 350
                    and re.search(r"(?i)ic.?50", line)
                    and re.search(r"\d[.,]\d", line)
                ]
                if lines:
                    excerpts.append(dict(call=index, lines=lines[:5]))
            row.update(
                correct=grade["correct"],
                reason=grade["reason"],
                reported_ic50_uM=value,
                blinded_item=label,
                measured_output_excerpts=excerpts,
                executable=item["final_executable_check"],
            )
        rows.append(row)
    pub.write_json(OUT / "results.json", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "blind", "export"))
    parser.add_argument("--grades", type=Path)
    options = parser.parse_args()
    sources, skill = inputs()
    if options.action == "run":
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(session, job, sources, skill, launch=True) for job in JOBS
            ]
            for future in futures:
                future.result()
    labels, records, refs = make_blind(sources, skill)
    if options.action == "export":
        if not options.grades:
            parser.error("export requires --grades")
        export(options.grades, labels, records, refs)
