"""Publish graded sessions and regrade them without the local receipts.

    python3 -m benchmarks.traps.replay export          # proof of concept -> poc-results.json.gz
    python3 -m benchmarks.traps.replay export full     # full run -> full-results.json.gz
    python3 -m benchmarks.traps.replay                 # regrade every saved answer in each archive and compare
"""

from collections.abc import Mapping, Sequence
import gzip
import json
from pathlib import Path
import sys

from . import bank, families
from .grade import grade
from .run import FULL_STAGES, OUT, POC_STAGES, load_records, scored

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "poc-results.json.gz"
FULL_ARCHIVE = HERE / "full-results.json.gz"
SETS = {"poc": (ARCHIVE, POC_STAGES), "full": (FULL_ARCHIVE, FULL_STAGES)}
KEPT = ("stage", "family", "variant", "seed", "model", "condition", "rep", "parent", "task_id", "mode", "has_trap",
        "status", "seconds", "attempts", "model_id", "model_identity", "effort", "skills_loaded", "skill_scripts",
        "answer_text", "reply", "manifest")


def compact(record: Mapping) -> dict:
    row = {key: record.get(key) for key in KEPT}
    return {**row, "outcome": record["grade"]["outcome"], "tool_calls": len(record["tools"]),
            "python": record.get("python", "host")}


def export(out: Path = OUT, archive: Path = ARCHIVE, stages: Sequence[str] = POC_STAGES) -> int:
    rows = sorted((compact(r) for r in scored(load_records(out, stages))),
                  key=lambda r: (r["stage"], r["task_id"], r["model"], r["condition"], r["rep"]))
    with gzip.open(archive, "wt", encoding="utf-8") as handle:
        json.dump(rows, handle)
    return len(rows)


def load(archive: Path = ARCHIVE) -> list[dict]:
    with gzip.open(archive, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def regrade(rows: Sequence[Mapping]) -> list[str]:
    """Rebuild each task from its generator, regrade the saved answer, and list every disagreement."""
    problems = []
    for row in rows:
        task = families.get(row["family"]).build(row["variant"], row["seed"])
        if bank.fingerprint(task) != row["manifest"]:
            problems.append(f"{row['task_id']}: the task no longer matches the one that was run")
        elif grade(task.key, row["answer_text"])["outcome"] != row["outcome"]:
            problems.append(f"{row['stage']}/{row['task_id']}/{row['model']}/{row['condition']}/r{row['rep']}: "
                            f"grade differs from the published {row['outcome']}")
    return problems


def main(argv: Sequence[str]) -> int:
    if argv[1:2] == ["export"]:
        archive, stages = SETS[argv[2] if len(argv) > 2 else "poc"]
        sys.stdout.write(f"exported {export(OUT, archive, stages)} sessions to {archive.name}\n")
        return 0
    failed = False
    for archive, _ in SETS.values():
        if not archive.is_file():
            continue
        rows = load(archive)
        problems = regrade(rows)
        failed = failed or bool(problems)
        for line in problems:
            sys.stdout.write(line + "\n")
        sys.stdout.write(f"{archive.name}: regraded {len(rows)} sessions: {len(rows) - len(problems)} match, "
                         f"{len(problems)} differ.\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
