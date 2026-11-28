"""Qualify two previously unused science tasks without opening them to model agents."""

import argparse
import fcntl
import os
import tomllib

from . import frontier, study


TASKS = {
    "variable-star-vetting": (
        "tasks/physical-sciences/astronomy/variable-star-vetting",
        "bd9819234e6c1126adb05a4ec4c384baedf9d2cd",
    ),
    "duan-thesis": (
        "tasks/earth-sciences/geosciences/duan-thesis",
        "8199245687dd9661fa3fb1b674b3950347a9866d",
    ),
}


def task(name):
    path, tree = TASKS[name]
    frontier.fetch()
    git = ["git", "-C", str(frontier.SOURCE)]
    if not (frontier.SOURCE / path / "task.toml").is_file():
        frontier.command(*git, "sparse-checkout", "add", path, timeout=900)
    if frontier.command(*git, "rev-parse", "HEAD:" + path).stdout.strip() != tree:
        raise ValueError(f"Unexpected upstream tree for {name}")
    if frontier.command(
        *git, "status", "--porcelain", "--untracked-files=all", "--", path
    ).stdout.strip():
        raise ValueError(f"Local task data differs from the release for {name}")
    root = frontier.SOURCE / path
    config = tomllib.loads((root / "task.toml").read_text())
    if config["verifier"]["environment_mode"] != "separate":
        raise ValueError("A separate upstream verifier is required")
    return {
        "id": name,
        "path": path,
        "git_tree": tree,
        "phase": "holdout",
        "prompt": (root / "instruction.md").read_text(),
        "config": config,
        "agent_timeout_sec": int(config["agent"]["timeout_sec"]),
    }


def usable(case, record, participant, verifier):
    active = frontier._scoped_receipt(case, participant)
    if (
        record.get("task") != case["id"]
        or record.get("phase") != case["phase"]
        or record.get("commit") != frontier.MANIFEST["commit"]
        or record.get("build_source_tree") != case["git_tree"]
        or record.get("platform") != frontier.platform(case)
        or record.get("participant_context") != participant
        or record.get("verifier_context") != verifier
        or not active.is_file()
        or study.read(active) != record
        or not frontier.live_control(case, record)
    ):
        return False
    for context, key in ((participant, "environment_image"), (verifier, "tests_image")):
        image = record.get(key)
        if not isinstance(image, str) or not image.startswith("sha256:"):
            return False
        found = frontier.command(
            "docker",
            "--context",
            context,
            "image",
            "inspect",
            "-f",
            "{{.Id}}",
            image,
            check=False,
        )
        if found.returncode or found.stdout.strip() != image:
            return False
    return True


def qualify(name, retry=False):
    case = task(name)
    participant = frontier._participant_context()
    verifier = os.environ.get("SCISKILLS_TBS_VERIFIER_CONTEXT") or participant
    scoped = frontier._scoped_receipt(case, participant)
    directory = scoped.with_suffix(".attempts")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / "control.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        attempts = sorted(directory.glob("attempt-*.json"))
        if not attempts and scoped.is_file():
            imported = directory / "attempt-0000-legacy.json"
            study.immutable(imported, study.read(scoped))
            attempts = [imported]
        if attempts:
            previous = study.read(attempts[-1])
            if usable(case, previous, participant, verifier):
                print(name, "verified", flush=True)
                return True
            if not retry:
                print(
                    name,
                    previous["status"]
                    if not previous["ready"]
                    else "cached images unavailable",
                    flush=True,
                )
                return False
        # Seal any interruption as well as the final outcome so repeating a command
        # cannot silently replace an incomplete or unsuccessful control.
        slot = len(list(directory.glob("attempt-*-begin.json"))) + 1
        started = directory / f"attempt-{slot:04d}-begin.json"
        study.immutable(
            started,
            {
                "task": name,
                "status": "control_started",
                "ready": False,
                "participant_context": participant,
                "verifier_context": verifier,
            },
        )
        record = frontier.preflight(case, from_source=True)
        study.immutable(directory / f"attempt-{slot:04d}-result.json", record)
        ok = usable(case, record, participant, verifier)
        print(
            name,
            record["status"] if not record["ready"] or ok else "unverified images",
            flush=True,
        )
        return ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=TASKS)
    parser.add_argument(
        "--retry",
        action="store_true",
        help="Retain the preceding attempt and run a new control",
    )
    args = parser.parse_args()
    raise SystemExit(0 if qualify(args.name, args.retry) else 1)
