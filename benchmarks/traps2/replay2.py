"""Publish graded round-2 sessions and regrade them without the local receipts.

    python3 -m benchmarks.traps2.replay2 export     # receipts -> poc2-results.json.gz
    python3 -m benchmarks.traps2.replay2            # rebuild every task, regrade every saved answer, compare
"""

from collections.abc import Mapping, Sequence
import gzip
import json
from pathlib import Path
import sys

from benchmarks.traps.grade import grade

from . import bank2, families2
from .analysis2 import DEV_STAGE, REVIEW_STAGE
from .run2 import OUT, load_records, scored
from .screen import SCREEN_STAGE

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "poc2-results.json.gz"
STAGES = (SCREEN_STAGE, DEV_STAGE, REVIEW_STAGE)
KEPT = ("stage", "family", "variant", "seed", "model", "arm", "rep", "parent", "task_id", "lever", "is_trap", "status",
        "seconds", "attempts", "time_limit", "model_id", "model_identity", "effort", "skills_loaded",
        "skill_scripts", "answer_text", "reply", "key", "manifest")


def compact(record: Mapping) -> dict:
    row = {name: record.get(name) for name in KEPT}
    return {**row, "outcome": record["grade"]["outcome"], "tool_calls": len(record["tools"]),
            "python": record.get("python", "host")}


def expand(row: Mapping) -> dict:
    """An archived row in the shape the analysis reads."""
    return {**row, "grade": {"outcome": row["outcome"]}, "tools": [None] * row["tool_calls"]}


def export(out: Path = OUT, archive: Path = ARCHIVE, stages: Sequence[str] = STAGES) -> int:
    rows = sorted((compact(record) for record in scored(load_records(out, stages))),
                  key=lambda r: (r["stage"], r["task_id"], r["model"], r["arm"], r["rep"]))
    with gzip.open(archive, "wt", encoding="utf-8") as handle:
        json.dump(rows, handle)
    return len(rows)


def load(archive: Path = ARCHIVE) -> list[dict]:
    with gzip.open(archive, "rt", encoding="utf-8") as handle:
        return [expand(row) for row in json.load(handle)]


def regrade(rows: Sequence[Mapping]) -> list[str]:
    """Rebuild each task from its generator, regrade the saved answer, and list every disagreement."""
    found = []
    for row in rows:
        task = bank2.build(families2.get(row["family"]), row["variant"], row["seed"])
        label = f"{row['stage']}/{row['task_id']}/{row['model']}/{row['arm']}/r{row['rep']}"
        if bank2.fingerprint(task) != row["manifest"]:
            found.append(f"{label}: the task no longer matches the one that was run")
        elif grade(task.key, row["answer_text"])["outcome"] != row["outcome"]:
            found.append(f"{label}: grade differs from the published {row['outcome']}")
    return found


def main(argv: Sequence[str]) -> int:
    if argv[1:2] == ["export"]:
        sys.stdout.write(f"exported {export()} sessions to {ARCHIVE.name}\n")
        return 0
    if not ARCHIVE.is_file():
        sys.stdout.write(f"{ARCHIVE.name} does not exist yet\n")
        return 1
    rows = load()
    found = regrade(rows)
    for line in found:
        sys.stdout.write(line + "\n")
    sys.stdout.write(f"{ARCHIVE.name}: regraded {len(rows)} sessions: {len(rows) - len(found)} match, "
                     f"{len(found)} differ.\n")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
