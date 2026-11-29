"""Run one blinded same-draft comparison through a subscription CLI."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import inspect
import os
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

from benchmarks.research_review import client, frontier

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "benchmark-runs" / "replication"
OPT = ("noisy-blackbox-optimization", "traffic-flux-inversion")
CLAIM = ("growth", "assay", "leakage")
PYTHON_IMAGE = "python:3.12.13-slim-trixie"
LIMITS = {"optimization": 900, "claim": 360}
EXTENDED = "Use the whole review opportunity. Make one substantive review pass, then take a second independent pass before delivering your final work."


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, allow_nan=False))
    tmp.replace(path)


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def skill(case, arm):
    if arm in {"draft", "ordinary", "extended"}:
        return None
    if case in OPT:
        name = "repair-original.md" if arm == "existing" else "repair-refined.md"
        return (HERE / "skills" / name).read_text()
    if arm == "existing":
        return (HERE / "skills" / "teach-back-blind.md").read_text()
    return (HERE / "skills/claim-refined.md").read_text()


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, capture_output=True, **kwargs)


@contextmanager
def workspace(case, parent):
    if case in OPT:
        task = next(t for t in frontier.tasks("dev") if t["id"] == case)
        if not frontier.ready(task):
            raise RuntimeError(
                f"Run the upstream positive and negative controls for {case} first"
            )
        # Both forks receive a fresh unlimited public instrument with identical data.
        image = parent["image"] if parent else None
        with frontier.temporary_container(task, image_id=image) as container:
            yield container, task["prompt"], task
        return
    from benchmarks.targeted.claim_fixtures import stage_task

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "work"
        path.mkdir()
        prompt = (
            stage_task(case, path)
            + " Submit a single self-contained standard-library Python script. Preserve the source CSV."
        )
        image = parent["image"] if parent else PYTHON_IMAGE
        container = (
            docker(
                "run",
                "-d",
                "--network",
                "none",
                "--cpus",
                "1",
                "--memory",
                "768m",
                "-w",
                "/work",
                "--entrypoint",
                "sleep",
                image,
                "infinity",
            )
            .stdout.decode()
            .strip()
        )
        try:
            if not parent:
                docker("cp", str(path) + "/.", container + ":/work/")
            if parent:
                docker("exec", container, "mkdir", "-p", "/opt/review/scripts")
                helper = (
                    ROOT / "packs/understanding/skills/teach-back/scripts/teachback.py"
                )
                docker(
                    "cp", str(helper), container + ":/opt/review/scripts/teachback.py"
                )
            yield container, prompt, None
        finally:
            docker("rm", "-f", container)


def claim_provenance():
    from benchmarks.targeted import claim_fixtures
    from benchmarks.understanding import claim_oracles

    tag = os.environ.get("SCISKILLS_CLAIM_GRADER_IMAGE", PYTHON_IMAGE)
    image = docker("image", "inspect", "-f", "{{.Id}}", tag).stdout.decode().strip()
    fingerprint = hashlib.sha256(image.encode())
    for module in (claim_fixtures, claim_oracles):
        fingerprint.update(Path(module.__file__).read_bytes())
    fingerprint.update(inspect.getsource(grade).encode())
    for case in sorted(CLAIM):
        folder, _, csv = claim_fixtures.FILES[case]
        fingerprint.update((ROOT / folder / csv).read_bytes())
    return image, fingerprint.hexdigest()


def grade(case, snapshot, task, *, grader_image=None):
    if task:
        return frontier.grade(task, snapshot)
    from benchmarks.targeted.claim_fixtures import collect_grade, FILES

    folder, script, data = FILES[case]
    files = [(script, 262144), (data, (ROOT / folder / data).stat().st_size)]
    with tempfile.TemporaryDirectory() as tmp:
        # Read bounded regular files only, without extracting an agent archive on the host.
        for name, limit in files:
            cmd = 'test -f "$1" && test ! -L "$1" && head -c "$2" "$1"'
            result = subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--network",
                    "none",
                    "--memory",
                    "128m",
                    "--entrypoint",
                    "sh",
                    snapshot,
                    "-c",
                    cmd,
                    "sh",
                    "/work/" + name,
                    str(limit + 1),
                ],
                capture_output=True,
                timeout=30,
            )
            if result.returncode in (125, 126, 127):
                raise RuntimeError("Cannot read the submission image")
            if result.returncode or len(result.stdout) > limit:
                return {"correct": False, "status": "invalid_artifact", "file": name}
            (Path(tmp) / name).write_bytes(result.stdout)
        evidence = collect_grade(case, Path(tmp), image=grader_image)
        return {"correct": evidence["fixed"], "evidence": evidence}


def run(case, model, rep, arm):
    rowdir = OUT / case / model / str(rep)
    rowdir.mkdir(parents=True, exist_ok=True)
    path = rowdir / (arm + ".json")
    with (rowdir / (arm + ".lock")).open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        row = json.loads(path.read_text()) if path.exists() else {}
        if row and not row.get("image"):
            # Preserve the unscored receipt and allow an explicit fresh attempt.
            path.rename(rowdir / (arm + "-unscored-" + uuid4().hex + ".json"))
            row = {}
        if not row:
            parent = (
                None
                if arm == "draft"
                else json.loads((rowdir / "draft.json").read_text())
            )
            if parent and not parent.get("image"):
                raise RuntimeError("Draft has no validated image")
            track = "optimization" if case in OPT else "claim"
            with workspace(case, parent) as (container, prompt, task):
                files = {"TASK.md": prompt}
                if parent:
                    files["PRIOR_WORK.json"] = json.dumps(parent["session"]["calls"])
                    files["PRIOR_REPLY.txt"] = parent["session"]["reply"]
                if arm == "extended":
                    files["TASK.md"] += "\n\n" + EXTENDED
                text = skill(case, arm)
                if text:
                    files["SKILL.md"] = text
                session = client.run_session(
                    model,
                    files,
                    "review" if parent else "draft",
                    rowdir / (arm + "-client-" + uuid4().hex),
                    timeout=LIMITS[track],
                    container=container,
                )
                valid = session["status"] == "submitted" or (
                    session["status"] == "timeout" and session["calls"]
                )
                image = (
                    (session["cutoff_image"] or frontier.snapshot(container))
                    if valid
                    else None
                )
                row = dict(
                    case=case,
                    model=model,
                    repetition=rep,
                    arm=arm,
                    image=image,
                    parent_image=parent["image"] if parent else None,
                    prompt_sha256=sha(files["TASK.md"]),
                    session=session,
                )
                save(path, row)
        if row.get("image") and row.get("grade", {}).get("correct") is None:
            task = (
                next((t for t in frontier.tasks("dev") if t["id"] == case), None)
                if case in OPT
                else None
            )
            if task:
                row["grade"] = grade(case, row["image"], task)
            else:
                grader_image, revision = claim_provenance()
                row["grade"] = grade(
                    case, row["image"], task, grader_image=grader_image
                )
                row["grader_revision"] = revision
            save(path, row)
        print(
            case,
            model,
            rep,
            arm,
            row["session"]["status"],
            row.get("grade", {}).get("correct"),
            flush=True,
        )

        return type(row.get("grade", {}).get("correct")) is bool


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=OPT + CLAIM)
    p.add_argument("model", choices=("terra", "sonnet", "haiku"))
    p.add_argument("rep", type=int, choices=(1, 2, 3))
    p.add_argument(
        "arm", choices=("draft", "ordinary", "existing", "refined", "extended")
    )
    a = p.parse_args()
    raise SystemExit(0 if run(a.case, a.model, a.rep, a.arm) else 1)
