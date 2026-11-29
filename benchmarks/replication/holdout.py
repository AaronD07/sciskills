"""Run the reserved track only after its completed development comparison qualifies."""

import argparse
from contextlib import contextmanager
import fcntl
from functools import partial
import json
from pathlib import Path
import random
import tomllib
from uuid import uuid4

from .decision import MODELS, TASKS, public_rows, screen
from . import routing
from .trial import (
    HERE,
    OUT,
    claim_provenance,
    client,
    docker,
    frontier,
    save,
    sha,
    skill,
)


def admit(audit):
    rows = public_rows(OUT)
    _, revision = claim_provenance()
    for r in rows:
        if r["track"] == "claim" and r["grader_revision"] != revision:
            raise ValueError(
                "Regrade all claim submissions with the current grader before admission"
            )
        text = skill(r["case"], r["arm"])
        if (sha(text) if text else None) != r["skill"]:
            raise ValueError(
                "Development treatment differs from the proposed holdout skill"
            )
    signatures = {
        (r["case"], r["model"], r["repetition"]): r["signature"] for r in audit
    }
    choices = []
    for track in TASKS:
        result = screen(rows, track, signatures)
        if result["complete"] != result["expected"]:
            raise ValueError(f"Development comparison incomplete for {track}")
        arm = result["winner"]
        if arm:
            choices.append(
                (result["candidates"][arm]["net"], arm == "existing", track, arm)
            )
    return max(choices)[2:] if choices else None


def reserve_task(entry, commit):
    frontier.fetch()
    source, path = frontier.SOURCE, entry["path"]

    def git(*args):
        return frontier.command(
            "git", "-C", str(source), *args, timeout=600
        ).stdout.strip()

    if (
        git("rev-parse", "HEAD") != commit
        or git("rev-parse", "HEAD:" + path) != entry["git_tree"]
    ):
        raise ValueError("Reserved task source changed")
    git("sparse-checkout", "add", path)
    if git("status", "--porcelain", "--untracked-files=all", "--", path):
        raise ValueError("Reserved source has local changes")
    folder = source / path
    config = tomllib.loads((folder / "task.toml").read_text())
    if config["verifier"]["environment_mode"] != "separate":
        raise ValueError("Scientific evaluation requires an independent verifier")
    return {
        **entry,
        "phase": "holdout",
        "config": config,
        "agent_timeout_sec": int(config["agent"]["timeout_sec"]),
        "prompt": (folder / "instruction.md").read_text(),
    }


@contextmanager
def participant(task, image, is_mip):
    if not is_mip:
        with frontier.temporary_container(task, image) as container:
            yield container
        return
    container = (
        docker(
            "run",
            "-d",
            "--network",
            "none",
            "--cpus",
            "2",
            "--memory",
            "2g",
            "--entrypoint",
            "sleep",
            image,
            "infinity",
        )
        .stdout.decode()
        .strip()
    )
    try:
        yield container
    finally:
        docker("rm", "-f", container)


def attempt(
    folder,
    name,
    model,
    task,
    base,
    history,
    instruction,
    seconds,
    is_mip,
    *,
    routed=None,
    check_project=False,
):
    path = folder / (name + ".json")
    if path.exists():
        row = json.loads(path.read_text())
        if row["base"] != base or row["instruction"] != sha(instruction or ""):
            raise ValueError("Held-out assignment lineage or treatment changed")
        if row.get("image"):
            return row
        path.rename(folder / (name + "-unscored-" + uuid4().hex + ".json"))
    files = {"TASK.md": task["prompt"]}
    if history:
        files["PRIOR_WORK.json"] = json.dumps(
            [call for s in history for call in s["calls"]]
        )
        files["PRIOR_REPLY.txt"] = "\n\n".join(s["reply"] for s in history)
    if check_project:
        pointer = "AGENTS.md" if model == "terra" else "CLAUDE.md"
        files["TASK.md"] += (
            f"\nFollow the project instructions in {pointer} if present."
        )
    if instruction:
        files["SKILL.md"] = instruction
    with participant(task, base, is_mip) as container:
        if history and task.get("track") == "claim":
            docker("exec", container, "mkdir", "-p", "/opt/review/scripts")
            helper = (
                HERE.parents[1]
                / "packs/understanding/skills/teach-back/scripts/teachback.py"
            )
            docker("cp", str(helper), container + ":/opt/review/scripts/teachback.py")
        marker = routing.install_candidate(container, model, routed) if routed else None
        session = client.run_session(
            model,
            files,
            "review" if history else "draft",
            folder / (name + "-" + uuid4().hex),
            timeout=seconds,
            container=container,
        )
        valid = session["status"] == "submitted" or (
            session["status"] == "timeout" and session["calls"]
        )
        snapshot = (
            (session["cutoff_image"] or frontier.snapshot(container)) if valid else None
        )
    row = {
        "session": session,
        "image": snapshot,
        "base": base,
        "instruction": sha(instruction or ""),
    }
    if marker:
        row.update(
            installed=sha(routed),
            observed_skill_read=routing.observed_read(session, marker),
        )
    save(path, row)
    if not snapshot:
        raise RuntimeError("Unscored subscription session: " + session["status"])
    return row


def run_pair(folder, task, model, rep, champion, base, is_mip, evaluator, probe=False):
    folder.mkdir(parents=True, exist_ok=True)
    seconds = task["agent_timeout_sec"]
    with (folder / "lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        draft = attempt(folder, "draft", model, task, base, [], None, seconds, is_mip)
        finals = {"draft": draft}
        order = ["ordinary", "extended", "skill"]
        random.Random(f"{task['id']}/{model}/{rep}").shuffle(order)
        for arm in order:
            current = draft
            history = [draft["session"]]
            steps = 1 if arm == "ordinary" else 2
            for i in range(steps):
                label = arm if i == steps - 1 else arm + "-first-pass"
                current = attempt(
                    folder,
                    label,
                    model,
                    task,
                    current["image"],
                    history,
                    champion if arm == "skill" else None,
                    seconds // steps,
                    is_mip,
                )
                history.append(current["session"])
            finals[arm] = current
        grades = {name: evaluator(row["image"]) for name, row in finals.items()}
        flags = [g["correct"] for g in grades.values()]
        if all(type(flag) is bool for flag in flags) and len(set(flags)) > 1:
            for name, row in finals.items():
                if evaluator(row["image"])["correct"] != grades[name]["correct"]:
                    raise RuntimeError("Discordant independent regrade")
        save(folder / "grades.json", grades)
        if probe:
            discovery = {}
            for label, routed in (
                ("project-ordinary", None),
                ("project-installed", champion),
            ):
                result = attempt(
                    folder,
                    label,
                    model,
                    task,
                    draft["image"],
                    [draft["session"]],
                    None,
                    seconds,
                    is_mip,
                    routed=routed,
                    check_project=True,
                )
                discovery[label] = {
                    "observed_skill_read": result.get("observed_skill_read"),
                    "grade": evaluator(result["image"]),
                }
            save(folder / "routing.json", discovery)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audit", type=Path, required=True)
    args = p.parse_args()
    selection = admit(json.loads(args.audit.read_text()))
    if not selection:
        print("No candidate qualified. Holdouts remain unopened.")
        return
    track, arm = selection
    reserve = json.loads((HERE / "reservations.json").read_text())
    champion = skill(TASKS[track][0], arm)
    root = OUT / "holdout"
    root.mkdir(parents=True, exist_ok=True)
    design = {
        "track": track,
        "arm": arm,
        "skill": sha(champion),
        "reservations": sha((HERE / "reservations.json").read_text()),
        "models": list(MODELS),
        "repetitions": 2,
    }
    frozen = root / "design.json"
    if frozen.exists() and json.loads(frozen.read_text()) != design:
        raise ValueError("A different holdout design was already opened")
    save(frozen, design)
    for index, entry in enumerate(reserve["tracks"][track]):
        folder = root / entry["id"]
        folder.mkdir(exist_ok=True)
        is_mip = entry["source"] == "MIPLIB"
        if is_mip:
            from . import miplib

            controls = miplib.preflight(entry)
            if controls["ready"]:
                base, prompt = miplib.prepare(entry)
                task = {**entry, "prompt": prompt, "agent_timeout_sec": 3600}
                evaluator = partial(miplib.grade, entry)
        else:
            task = reserve_task(entry, reserve["tbs_commit"])
            controls = frontier._read_control(task)
            if controls.get("build_source_tree") != entry[
                "git_tree"
            ] or not frontier.live_control(task, controls):
                controls = frontier.preflight(task, from_source=True)
            base = controls.get("environment_image")
            evaluator = partial(frontier.grade, task)
        save(folder / "control.json", controls)
        if not controls["ready"]:
            continue
        task["track"] = track
        for rep in (1, 2):
            for model in MODELS:
                run_pair(
                    folder / model / str(rep),
                    task,
                    model,
                    rep,
                    champion,
                    base,
                    is_mip,
                    evaluator,
                    probe=index < 2 and rep == 1,
                )


if __name__ == "__main__":
    main()
