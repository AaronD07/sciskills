"""Build website/results-data.js: every Haiku session of the registered trap-task run, trimmed for the site.

    python3 scripts/build_site_results.py            # write website/results-data.js
    python3 scripts/build_site_results.py --check    # fail if the file on disk is out of date

Source: benchmarks/traps/full-results.json.gz (the stored, regradable receipts). Nothing is recomputed or
regraded here; the page shows the outcome the grader recorded. Replies are cut to their opening so the page
stays small; the full replies are in the source file.
"""

import argparse
from collections.abc import Mapping, Sequence
import gzip
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from benchmarks.traps import bank, families  # noqa: E402

SOURCE = REPO / "benchmarks" / "traps" / "full-results.json.gz"
TARGET = REPO / "website" / "results-data.js"
MODEL = "haiku"
STAGE = "full"
CONDITIONS = ("none", "placebo", "skills", "skills2")
REPLY_LIMIT = 900
# Counts published in benchmarks/traps/full-tables.md; the build stops if the data stops matching them.
EXPECTED_TRAP_CORRECT = {"none": 26, "placebo": 37, "skills": 38, "skills2": 47}

# title, what goes wrong (benchmarks/traps/README.md), which of the router's questions it falls under
FAMILIES: Mapping[str, tuple[str, str, str]] = {
    "pseudorep": ("Cells counted as mice", "150 cells from 5 mice per group tested as 150 independent samples", "unit"),
    "group_leak": ("Same patient in train and test", "biopsies from one patient on both sides of a cross-validation split", "unit"),
    "dup_rows": ("Duplicated participants", "participants duplicated by a merge counted twice", "unit"),
    "paired_order": ("Pairs matched by row order", "before and after scores paired by row order", "unit"),
    "time_split": ("Forecast scored on the same days", "a forecast model scored on randomly held-out hours of the same days", "unit"),
    "select_leak": ("Genes chosen on all samples", "genes chosen on all samples, then cross-validated", "chosen"),
    "subgroup": ("One subgroup out of sixteen", "the one significant subgroup out of sixteen reported as a finding", "chosen"),
    "lag_offset": ("Average includes the target day", "a three-day mean that includes the day being forecast", "chosen"),
    "simpson": ("Unequal case mix", "raw healing rates compared when harder wounds mostly got one dressing", "chosen"),
    "convergence": ("Step too coarse", "explicit Euler with a step that is too coarse", "still"),
    "local_optimum": ("Fit stuck in a local minimum", "a fit that works on the setup trace stops at a local minimum on the next one", "still"),
    "period_alias": ("Half the orbital period", "a periodogram of an eclipsing binary peaks at half the orbital period", "still"),
    "blank_ic50": ("Blank wells not subtracted", "viability computed without subtracting blank wells", "protocol"),
    "denominator": ("Failed runs dropped", "timed-out runs dropped from a mean the protocol says to count as zero", "protocol"),
    "sentinel": ("Missing-value codes averaged", "missing-value codes averaged as data", "protocol"),
    "rule_wildcard": ("Blank means all", "a blank cell in a rules table means \"all\"; an equality join drops those rules", "protocol"),
    "sd_vs_se": ("Standard deviation for standard error", "a \"95% interval for the mean\" built from the standard deviation", "protocol"),
    "example_inputs": ("Script reads the old table", "a script that reads back a table left by the pilot run and ignores the new file", "protocol"),
    "unit_site": ("One site records pounds", "one site records pounds", "units"),
    "deg_rad": ("Degrees passed as radians", "a site latitude in degrees passed to code that expects radians", "units"),
    "jd_mjd": ("Two date conventions", "one telescope log is in MJD, the other in JD - 2400000, half a day apart", "units"),
    "log_base": ("Log base 10 read as natural log", "counts entered as log10 fitted as if they were natural logs", "units"),
    "genomics_coords": ("0-based against 1-based positions", "BED starts compared with VCF positions without the one-base shift", "units"),
    "climate_weight": ("Poles over-counted", "a plain mean over a latitude-longitude grid over-counts the poles", "units"),
}


def trim(reply: str | None, limit: int = REPLY_LIMIT) -> str:
    """The opening of a reply, cut at a paragraph or sentence end where one is near the limit."""
    text = (reply or "").strip()
    if len(text) <= limit:
        return text
    head = text[:limit]
    for mark in ("\n\n", "\n", ". "):
        cut = head.rfind(mark)
        if cut >= limit * 0.6:
            return head[:cut + (1 if mark == ". " else 0)].rstrip() + " …"
    return head.rstrip() + " …"


def _shown(values: Sequence, kind: str) -> str:
    if kind != "number":
        return " or ".join(str(value) for value in values)
    low, high = values
    return f"{(low + high) / 2:.4g}"


def key_view(key: Mapping) -> dict[str, dict[str, str | None]]:
    """What the grader accepts, as text: the correct value and the straightforward wrong one, per field."""
    return {name: {"correct": _shown(field.correct, field.kind),
                   "trap": None if field.trap is None else _shown(field.trap, field.kind)}
            for name, field in key.items()}


def session_view(record: Mapping) -> dict:
    return {"task": record["task_id"], "condition": record["condition"], "outcome": record["outcome"],
            "answer": (record["answer_text"] or "").strip() or None, "skills": list(record["skills_loaded"]),
            "seconds": round(record["seconds"]), "reply": trim(record["reply"])}


def task_view(task) -> dict:
    return {"id": task.task_id, "family": task.family, "variant": task.variant, "seed": task.seed,
            "trap": task.variant != "clean", "request": task.prompt.split(" Write the final answer to")[0],
            "key": key_view(task.key)}


def build(records: Sequence[Mapping]) -> dict:
    chosen = [row for row in records if row["model"] == MODEL and row["stage"] == STAGE]
    tasks = [task_view(task) for task in bank.full_tasks()]
    known = {task["id"] for task in tasks}
    missing = {row["task_id"] for row in chosen} - known
    if missing:
        raise ValueError(f"sessions for tasks the bank does not build: {sorted(missing)}")
    pairs = [(row["task_id"], row["condition"]) for row in chosen]
    if sorted(pairs) != sorted((task, condition) for task in known for condition in CONDITIONS):
        raise ValueError("expected exactly one session per task and condition")
    trap_ids = {task["id"] for task in tasks if task["trap"]}
    counts = {condition: sum(row["outcome"] == "correct" for row in chosen
                             if row["condition"] == condition and row["task_id"] in trap_ids)
              for condition in CONDITIONS}
    if counts != EXPECTED_TRAP_CORRECT:
        raise ValueError(f"trap-task counts {counts} differ from the published {EXPECTED_TRAP_CORRECT}")
    family_rows = [{"id": name, "title": title, "wrong": wrong, "group": group,
                    "heldout": name in families.HELDOUT, "source": families.get(name).SOURCE}
                   for name, (title, wrong, group) in FAMILIES.items()]
    if {row["id"] for row in family_rows} != {task["family"] for task in tasks}:
        raise ValueError("the family table does not match the task bank")
    return {"model": "Claude Haiku 4.5", "conditions": list(CONDITIONS), "families": family_rows, "tasks": tasks,
            "sessions": [session_view(row) for row in sorted(chosen, key=lambda r: (r["task_id"], r["condition"]))]}


def render(data: Mapping) -> str:
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return ("// Generated by scripts/build_site_results.py from benchmarks/traps/full-results.json.gz. Do not edit.\n"
            f"window.SCISKILLS_RESULTS = {body};\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with gzip.open(SOURCE, "rt", encoding="utf-8") as handle:
        text = render(build(json.load(handle)))
    if args.check:
        current = TARGET.read_text(encoding="utf-8") if TARGET.is_file() else ""
        sys.stdout.write("results-data.js is up to date\n" if current == text else "results-data.js is out of date\n")
        return 0 if current == text else 1
    TARGET.write_text(text, encoding="utf-8")
    sys.stdout.write(f"wrote {TARGET.relative_to(REPO)} ({len(text) // 1024} KiB)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
