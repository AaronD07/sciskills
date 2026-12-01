"""Freeze what a full run depends on, and check it has not moved.

    python3 -m benchmarks.traps.reservation skills     # step 1: both skill versions, before held-out tasks exist
    python3 -m benchmarks.traps.reservation tasks      # step 2: tasks, grader, client and analysis, before any session
    python3 -m benchmarks.traps.reservation check
    python3 -m benchmarks.traps.reservation amend run.py "why the file had to change"

A part is written once. A harness file that has to change after the freeze (a runner fault, say) is not
re-frozen: the change is appended as an amendment with its reason, so it stays visible. Skills and tasks
cannot be amended.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

from scripts import install

from . import bank, families
from .native_client import EFFORT, MODEL_IDS, REPO

HERE = Path(__file__).resolve().parent
FILE = HERE / "reservation.json"
HARNESS = ("task.py", "grade.py", "native_client.py", "conditions.py", "pyenv.py", "run.py", "bank.py",
           "families/__init__.py", "analysis.py", "stats.py")
HELDOUT_FAMILIES = 8
FULL_TASKS = 96


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tree_digest(root: Path) -> str:
    """One hash for every file under root, by relative path and content."""
    parts = [f"{path.relative_to(root)}\n{hashlib.sha256(path.read_bytes()).hexdigest()}"
             for path in sorted(root.rglob("*")) if path.is_file() and "__pycache__" not in path.parts]
    return digest("\n".join(parts))


def skills_state() -> dict:
    return {"shipped_packs": tree_digest(REPO / "packs"), "shipped_pointer": digest(install.POINTER_TEXT),
            "installer": digest((REPO / "scripts" / "install.py").read_text(encoding="utf-8")),
            "revised_router": digest((HERE / "revision" / "sciskills-start-here.SKILL.md").read_text(encoding="utf-8")),
            "revised_pointer": digest((HERE / "revision" / "pointer.txt").read_text(encoding="utf-8"))}


def harness_state() -> dict[str, str]:
    return {name: digest((HERE / name).read_text(encoding="utf-8")) for name in HARNESS}


def tasks_state() -> dict:
    return {"tasks": {task.task_id: bank.fingerprint(task) for task in bank.full_tasks()},
            "harness": harness_state(), "models": dict(MODEL_IDS), "effort": EFFORT}


def load(file: Path = FILE) -> dict:
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def _write(state: Mapping, file: Path) -> None:
    file.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def size_problems(heldout: Sequence[str], task_ids: Sequence[str]) -> list[str]:
    """The registered design is eight held-out families and 96 tasks; anything else must not be frozen."""
    found = []
    if len(heldout) != HELDOUT_FAMILIES:
        found.append(f"{len(heldout)} held-out families are registered, the protocol names {HELDOUT_FAMILIES}")
    if len(task_ids) != FULL_TASKS:
        found.append(f"the full run has {len(task_ids)} tasks, the protocol names {FULL_TASKS}")
    return found


def freeze(part: str, file: Path = FILE) -> dict:
    saved = load(file)
    if part in saved:
        raise RuntimeError(f"{part} is already frozen; a reservation is written once")
    state = skills_state() if part == "skills" else tasks_state()
    if part == "tasks":
        wrong = size_problems(families.HELDOUT, tuple(state["tasks"]))
        if wrong:
            raise RuntimeError("; ".join(wrong))
    _write({**saved, part: state}, file)
    return {**saved, part: state}


def amend(name: str, reason: str, file: Path = FILE) -> dict:
    """Record a change to one harness file after the freeze, with the reason."""
    saved = load(file)
    if "tasks" not in saved or name not in saved["tasks"]["harness"]:
        raise RuntimeError(f"{name} is not a frozen harness file")
    if not reason.strip():
        raise RuntimeError("an amendment needs a reason")
    entry = {"file": name, "was": expected_harness(saved)[name], "now": harness_state()[name], "reason": reason,
             "when": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if entry["was"] == entry["now"]:
        raise RuntimeError(f"{name} has not changed")
    state = {**saved, "amendments": [*saved.get("amendments", []), entry]}
    _write(state, file)
    return state


def expected_harness(saved: Mapping) -> dict[str, str]:
    """Frozen harness hashes with every recorded amendment applied in order."""
    hashes = dict(saved["tasks"]["harness"])
    for entry in saved.get("amendments", []):
        hashes = {**hashes, entry["file"]: entry["now"]}
    return hashes


def problems(file: Path = FILE) -> list[str]:
    """Everything that differs from the reservation. An empty list means the full run may start or resume."""
    saved = load(file)
    found = [f"{part} has not been frozen" for part in ("skills", "tasks") if part not in saved]
    if "skills" in saved:
        now = skills_state()
        found += [f"skills: {key} changed" for key, value in saved["skills"].items() if now[key] != value]
    if "tasks" in saved:
        now = tasks_state()
        frozen = {"tasks": saved["tasks"]["tasks"], "harness": expected_harness(saved),
                  "models": saved["tasks"]["models"]}
        for group, values in frozen.items():
            found += [f"{group}: {key} changed" for key, value in values.items() if now[group].get(key) != value]
            found += [f"{group}: {key} was added" for key in now[group] if key not in values]
        if now["effort"] != saved["tasks"]["effort"]:
            found.append("effort changed")
    return found


def main(argv: Sequence[str]) -> int:
    command = argv[1] if len(argv) > 1 else "check"
    if command in ("skills", "tasks"):
        freeze(command)
        sys.stdout.write(f"froze {command} in {FILE.name}\n")
        return 0
    if command == "amend":
        amend(argv[2], " ".join(argv[3:]))
        sys.stdout.write(f"recorded an amendment for {argv[2]} in {FILE.name}\n")
        return 0
    found = problems()
    sys.stdout.write("\n".join(found or ["reservation holds"]) + "\n")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
