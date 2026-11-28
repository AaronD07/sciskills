"""Qualify two previously unused science tasks without opening them to model agents."""

import argparse
import tomllib

from . import frontier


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


def qualify(name):
    case = task(name)
    if frontier.ready(case):
        record = frontier._read_control(case)
    else:
        record = frontier.preflight(case)
    print(name, record["status"], flush=True)
    return record["ready"] is True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=TASKS)
    raise SystemExit(0 if qualify(parser.parse_args().name) else 1)
