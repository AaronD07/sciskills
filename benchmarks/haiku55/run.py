"""Rerun the 64 round-one trap tasks on Claude Haiku 4.5's successor, Haiku 5.5, with no skills and with router v2.

    python3 -m benchmarks.haiku55.run smoke             # one development task, both arms
    python3 -m benchmarks.haiku55.run run --workers 128 # the 128 sessions, all at once
    python3 -m benchmarks.haiku55.run report            # counts, and paired comparisons with Haiku 4.5

Everything but the model is the round-one full run (benchmarks/traps, protocol-full.md): the same tasks and seeds,
session harness, grader and timeout, and router v2 built from the packs at the commit where that run's freeze last
held in full. Nothing under benchmarks/traps is edited; this module adds the model to the harness at runtime.
Receipts go to benchmark-runs/traps-haiku55, so the round-one analysis never reads them.
"""

import argparse
from collections.abc import Mapping, Sequence
from pathlib import Path
import statistics
import tempfile

from benchmarks.external.tbs_arms import export_packs, git_text, resolve_commit
from benchmarks.traps import bank, conditions, native_client, stats
from benchmarks.traps.run import FINAL, Job, load_records, run_jobs

MODEL = "haiku55"
MODEL_ID = "claude-haiku-5-5"
FREEZE = "96fcdb4"  # round one's reservation holds in full here; later commits only edited the shipped packs
STAGE = "haiku55"
ARMS = ("none", "skills2")
OUT = native_client.REPO / "benchmark-runs" / "traps-haiku55"
ROUND_ONE = native_client.REPO / "benchmark-runs" / "traps"
LABELS = {"none": "No skills", "skills2": "Router v2"}


def register() -> None:
    """Add Haiku 5.5 to the harness's model tables and pin router v2 to the frozen packs. Safe to call twice."""
    native_client.MODEL_IDS.setdefault(MODEL, MODEL_ID)
    native_client.PROVIDERS.setdefault(MODEL, "claude")
    with conditions._lock:
        if not conditions._revised:
            conditions._revised.append(_frozen_revision())


def _frozen_revision() -> Path:
    commit = resolve_commit(FREEZE)
    root = Path(tempfile.mkdtemp(prefix="sciskills-haiku55-revision-"))
    export_packs(commit, root)
    router = git_text(commit, "benchmarks/traps/revision/sciskills-start-here.SKILL.md")
    (root / conditions.ROUTER).write_text(router, encoding="utf-8")
    return root


def jobs() -> list[Job]:
    """The 64 trap tasks of the full run, once under each arm."""
    return [Job(STAGE, t.family, t.variant, t.seed, MODEL, arm, 1)
            for t in bank.full_tasks() if t.has_trap for arm in ARMS]


def smoke_jobs() -> list[Job]:
    """A development task (not one of the 64), once under each arm."""
    return [Job("smoke", "pseudorep", "L1", bank.POC_SEED, MODEL, arm, 1) for arm in ARMS]


def _scored(records: Sequence[Mapping], arm: str) -> dict[str, Mapping]:
    return {r["task_id"]: r for r in records
            if r["condition"] == arm and r["status"] in FINAL and r.get("has_trap", True)}


def compare(new: Sequence[Mapping], old: Sequence[Mapping], arm: str, base_arm: str | None = None) -> dict:
    """Paired comparison of one arm in `new` against one arm in `old`, over tasks scored in both."""
    mine, theirs = _scored(new, arm), _scored(old, base_arm or arm)
    shared = sorted(set(mine) & set(theirs))
    pairs = [(mine[t]["grade"]["outcome"] == "correct", theirs[t]["grade"]["outcome"] == "correct") for t in shared]
    by_family: dict[str, list] = {}
    for task, pair in zip(shared, pairs):
        by_family.setdefault(mine[task]["family"], []).append(pair)
    only_new = sum(a and not b for a, b in pairs)
    only_old = sum(b and not a for a, b in pairs)
    return {"tasks": len(shared), "new": sum(a for a, _ in pairs), "old": sum(b for _, b in pairs),
            "only_new": only_new, "only_old": only_old, "p": stats.mcnemar(only_new, only_old),
            "interval": stats.bootstrap(by_family) if pairs else None}


def _arm_line(records: Sequence[Mapping], arm: str) -> str:
    rows = [r for r in records if r["condition"] == arm]
    scored = list(_scored(records, arm).values())
    outcomes = {name: sum(r["grade"]["outcome"] == name for r in scored) for name in ("correct", "trap", "other",
                                                                                     "missing")}
    seconds = statistics.median(r["seconds"] for r in scored) if scored else 0
    loaded = sum(bool(r.get("skills_loaded")) for r in scored)
    return (f"| {LABELS[arm]} | {len(rows)} | {len(scored)} | {outcomes['correct']} | {outcomes['trap']} | "
            f"{outcomes['other']} | {outcomes['missing']} | {seconds:.0f} | {loaded} |")


def _compare_line(name: str, got: Mapping) -> str:
    low_high = got["interval"]
    interval = f"{low_high[0]:+.0f} to {low_high[1]:+.0f}" if low_high else "-"
    diff = 100 * (got["new"] - got["old"]) / got["tasks"] if got["tasks"] else 0
    return (f"| {name} | {got['tasks']} | {got['new']} | {got['old']} | {got['only_new']} / {got['only_old']} | "
            f"{diff:+.1f} | {got['p']:.4f} | {interval} |")


def report(out: Path = OUT, round_one: Path = ROUND_ONE) -> str:
    new = [r for r in load_records(out, (STAGE,)) if r["model"] == MODEL]
    old = [r for r in load_records(round_one, ("full",)) if r["model"] == "haiku"]
    lines = ["## Haiku 5.5 on the 64 trap tasks", "",
             "| Arm | Records | Scored | Correct | Fell for the trap | Other wrong | No answer | Median s | "
             "Loaded a skill |", "|---|---|---|---|---|---|---|---|---|"]
    lines += [_arm_line(new, arm) for arm in ARMS]
    lines += ["", "## Paired comparisons (first minus second; bootstrap resamples families)", "",
              "| Comparison | Tasks | First right | Second right | Only first / only second | Difference (pp) | "
              "Exact p | 95% interval (pp) |", "|---|---|---|---|---|---|---|---|"]
    lines.append(_compare_line("5.5 router v2 vs 5.5 no skills", compare(new, new, "skills2", "none")))
    lines.append(_compare_line("5.5 no skills vs 4.5 no skills", compare(new, old, "none")))
    lines.append(_compare_line("5.5 router v2 vs 4.5 router v2", compare(new, old, "skills2")))
    lines.append(_compare_line("5.5 router v2 vs 4.5 no skills", compare(new, old, "skills2", "none")))
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("smoke", "run", "report"))
    parser.add_argument("--workers", type=int, default=128)
    parser.add_argument("--seed", type=int, default=20261201)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if args.command == "report":
        print(report(args.out))
        return 0
    register()
    chosen = smoke_jobs() if args.command == "smoke" else jobs()
    print(f"{len(chosen)} jobs on {MODEL_ID}, {args.workers} at once", flush=True)
    return run_jobs(chosen, args.out, claude_workers=args.workers, codex_workers=1, seed=args.seed)


if __name__ == "__main__":
    raise SystemExit(main())
