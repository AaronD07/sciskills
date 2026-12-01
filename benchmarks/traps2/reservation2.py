"""Freeze what the round-2 proof of concept depends on, and check it has not moved.

    python3 -m benchmarks.traps2.reservation2 freeze     # once, after the key review and before any session
    python3 -m benchmarks.traps2.reservation2 freeze-escalation    # once, before any escalation session
    python3 -m benchmarks.traps2.reservation2 check
    python3 -m benchmarks.traps2.reservation2 amend run2.py "why the file had to change"

Tasks, hints and skills cannot be amended. A harness file that has to change after the freeze is recorded as
an amendment with its reason, so the change stays visible.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from benchmarks.traps import reservation
from benchmarks.traps.native_client import EFFORT, MODEL_IDS
from benchmarks.traps.reservation import digest

from . import bank2, families2, run2

HERE = Path(__file__).resolve().parent
ROUND_ONE = HERE.parent / "traps"
FILE = HERE / "reservation2.json"
HARNESS = ("screen.py", "bank2.py", "arms.py", "run2.py", "analysis2.py", "project.py", "families2/__init__.py",
           "replay2.py", "reservation2.py", "tbs.py", "tbs_client.py")
ROUND_ONE_HARNESS = ("task.py", "grade.py", "native_client.py", "conditions.py", "pyenv.py", "stats.py", "run.py",
                     "bank.py", "reservation.py")
GROUPS = ("tasks", "hints", "skills", "models", "harness")
SCALARS = ("effort", "time_limit", "libraries")
FIXED = ("tasks", "hints", "skills")


def harness_state() -> dict[str, str]:
    files = {name: HERE / name for name in HARNESS}
    files.update({f"traps/{name}": ROUND_ONE / name for name in ROUND_ONE_HARNESS})
    return {name: digest(path.read_text(encoding="utf-8")) for name, path in files.items()}


def state() -> dict:
    families = tuple(families2.get(name) for name in families2.PROBES)
    tasks = bank2.screen_tasks(families) + bank2.dev_tasks(families)
    return {"tasks": {task.task_id: bank2.fingerprint(task) for task in tasks},
            "hints": {family.NAME: digest(family.HINT) for family in families},
            "skills": reservation.skills_state(), "harness": harness_state(),
            "models": {model: MODEL_IDS[model] for model in run2.MODELS},
            "effort": EFFORT, "time_limit": run2.TIME_LIMIT, "libraries": bank2.LIBRARIES}


def escalation_state() -> dict:
    """The framed families of the escalation: every screening and development task, and the framing sentences."""
    from .families2 import pressured
    families = tuple(families2.get(name) for name in families2.ESCALATION)
    tasks = bank2.screen_tasks(families) + bank2.dev_tasks(families)
    return {"tasks": {task.task_id: bank2.fingerprint(task) for task in tasks},
            "framings": {"rush": digest(pressured.RUSH), "signoff": digest(pressured.SIGNOFF),
                         "seed_shift": digest(str(pressured.SEED_SHIFT))}}


def load(file: Path = FILE) -> dict:
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}


def _write(saved: Mapping, file: Path) -> None:
    file.write_text(json.dumps(saved, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def freeze(file: Path = FILE, now: Mapping | None = None) -> dict:
    if load(file):
        raise RuntimeError("the proof of concept is already frozen; a reservation is written once")
    saved = {"frozen": dict(now or state()), "amendments": []}
    _write(saved, file)
    return saved


def freeze_escalation(file: Path = FILE, now: Mapping | None = None) -> dict:
    """Add the escalation to an existing reservation. Written once, like the first part."""
    saved = load(file)
    if not saved:
        raise RuntimeError("freeze the proof of concept before its escalation")
    if "escalation" in saved:
        raise RuntimeError("the escalation is already frozen")
    updated = {**saved, "escalation": dict(now or escalation_state())}
    _write(updated, file)
    return updated


def expected_harness(saved: Mapping) -> dict[str, str]:
    """Frozen harness hashes with every recorded amendment applied in order."""
    hashes = dict(saved["frozen"]["harness"])
    for entry in saved.get("amendments", []):
        hashes = {**hashes, entry["file"]: entry["now"]}
    return hashes


def amend(name: str, reason: str, file: Path = FILE, now: Mapping | None = None) -> dict:
    """Record a change to one harness file after the freeze, with the reason."""
    saved = load(file)
    if not saved or name not in saved["frozen"]["harness"]:
        raise RuntimeError(f"{name} is not a frozen harness file")
    if not reason.strip():
        raise RuntimeError("an amendment needs a reason")
    current = dict(now or {"harness": harness_state()})["harness"][name]
    was = expected_harness(saved)[name]
    if was == current:
        raise RuntimeError(f"{name} has not changed")
    entry = {"file": name, "was": was, "now": current, "reason": reason,
             "when": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    updated = {**saved, "amendments": [*saved.get("amendments", []), entry]}
    _write(updated, file)
    return updated


def _moved(label: str, frozen: Mapping, current: Mapping) -> list[str]:
    return ([f"{label}: {key} changed" for key, value in frozen.items() if current.get(key) != value]
            + [f"{label}: {key} was added" for key in current if key not in frozen])


def problems(file: Path = FILE, now: Mapping | None = None, escalation_now: Mapping | None = None) -> list[str]:
    """Everything that differs from the reservation. An empty list means sessions may start or resume."""
    saved = load(file)
    if not saved:
        return ["the proof of concept has not been frozen"]
    current = dict(now or state())
    frozen = {**saved["frozen"], "harness": expected_harness(saved)}
    found = []
    for group in GROUPS:
        found += _moved(group, frozen[group], current[group])
    found += [f"{name} changed" for name in SCALARS if current[name] != frozen[name]]
    if "escalation" in saved:
        escalation = dict(escalation_now or escalation_state())
        for group, values in saved["escalation"].items():
            found += _moved(f"escalation {group}", values, escalation[group])
    return found


def main(argv: Sequence[str]) -> int:
    command = argv[1] if len(argv) > 1 else "check"
    if command == "freeze":
        frozen = freeze()["frozen"]
        sys.stdout.write(f"froze {len(frozen['tasks'])} tasks and {len(frozen['harness'])} harness files in "
                         f"{FILE.name}\n")
        return 0
    if command == "freeze-escalation":
        frozen = freeze_escalation()["escalation"]
        sys.stdout.write(f"froze {len(frozen['tasks'])} escalation tasks in {FILE.name}\n")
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
