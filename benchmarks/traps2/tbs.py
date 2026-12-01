"""Pilot: do installed skills change Terminal-Bench-Science results when a session has 60 minutes?

Six dev tasks (no side service, shortest verifier limits), two arms (none, skills2), Sonnet and Terra, one run
each: 24 sessions. The model works only through a shell tool inside the task's container, and the benchmark's own
verifier grades a snapshot of that container. Receipts are resumable; a finished job is never relaunched, and a
session whose grading failed is graded again without being rerun.

    python3 -m benchmarks.traps2.tbs controls --from <folder>   # copy the six control receipts; print readiness
    python3 -m benchmarks.traps2.tbs smoke                      # one task, both models and arms, 10 minutes
    python3 -m benchmarks.traps2.tbs pilot [--models sonnet,terra] [--workers 2]
    python3 -m benchmarks.traps2.tbs report [--stage pilot]

    python3 -m unittest benchmarks.traps2.test_tbs benchmarks.traps2.test_tbs_client
"""

import argparse
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

REPO = Path(__file__).resolve().parents[2]
CONTROLS = REPO / "benchmark-runs" / "traps2" / "tbs-controls"
os.environ.setdefault("SCISKILLS_TBS_STATE", str(CONTROLS))  # frontier reads this once, when it is imported

from benchmarks.research_review import client, container_tool, frontier  # noqa: E402
from benchmarks.traps import native_client  # noqa: E402
from benchmarks.traps.run import (BACKOFF_SECONDS, FINAL, MAX_ATTEMPTS, NetworkDown, QuotaExhausted,  # noqa: E402
                                  _checked, _set_aside, load_records, save)

from . import tbs_client  # noqa: E402

OUT = REPO / "benchmark-runs" / "traps2" / "tbs"
PILOT_SIZE = 6
ARMS = tbs_client.ARMS
MODELS = ("sonnet", "terra")
CAP = 3600  # seconds; the benchmark itself allows 28,800
SMOKE_CAP = 600
WORKERS = 2  # Docker Desktop here has about 7.6 GiB and most tasks may use 4 GiB
SEED = 20261130
RETRY = (*native_client.RETRYABLE, "tool_unavailable", "container_killed", "container_unavailable")
Report = Callable[[str], None]


@dataclass(frozen=True)
class Job:
    stage: str
    task: str
    model: str
    arm: str
    rep: int
    cap: int

    @property
    def path(self) -> Path:
        return Path(self.stage) / self.task / self.model / self.arm / f"r{self.rep}"


def _say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def pilot_tasks(catalog: Sequence[Mapping] | None = None) -> list[Mapping]:
    """The dev tasks without a side service, by verifier time limit then id; the first six are the pilot."""
    rows = frontier.tasks("dev") if catalog is None else catalog
    plain = [row for row in rows if row["id"] not in frontier.SIDECARS]
    return sorted(plain, key=lambda row: (row["config"]["verifier"]["timeout_sec"], row["id"]))[:PILOT_SIZE]


def pilot_jobs(tasks: Sequence[Mapping], models: Sequence[str]) -> list[Job]:
    return [Job("pilot", task["id"], model, arm, 1, CAP) for task in tasks for model in models for arm in ARMS]


def smoke_jobs(tasks: Sequence[Mapping], models: Sequence[str]) -> list[Job]:
    """The task with the shortest verifier limit under every model and arm; a mechanics check, not analysed."""
    return [Job("smoke", tasks[0]["id"], model, arm, 1, SMOKE_CAP) for model in models for arm in ARMS]


class Bench:
    """What a job asks of Docker and the benchmark. Tests pass a fake with the same methods."""

    def task(self, name: str) -> Mapping:
        found = [row for row in frontier.tasks("dev") if row["id"] == name]
        if not found:
            raise ValueError(f"{name!r} is not a dev task of the benchmark")
        return found[0]

    def ready(self, task: Mapping) -> bool:
        return frontier.ready(task)

    def start(self, task: Mapping) -> str:
        return frontier.start(task)

    def stop(self, container: str) -> None:
        frontier.stop(container)

    def copy_skills(self, skills: Path, container: str) -> None:
        """Put the installed skills where commands in the container can read and run them."""
        frontier._root_exec(container, "mkdir", "-p", tbs_client.CONTAINER_SKILLS)
        frontier.command(*frontier._docker(), "cp", f"{skills}/.", f"{container}:{tbs_client.CONTAINER_SKILLS}")
        frontier._root_exec(container, "chmod", "-R", "a+rX", str(PurePosixPath(tbs_client.CONTAINER_SKILLS).parent))

    def health(self, container: str) -> dict:
        """Whether the container still runs, and its memory events: `oom` counts times the task's own limit was
        reached, `oom_kill` processes killed for memory whoever ran short, the task or the whole engine."""
        state = frontier.command(*frontier._docker(), "inspect", "-f", "{{.State.Running}}", container, check=False)
        events = frontier._root_exec(container, "cat", "/sys/fs/cgroup/memory.events", check=False).stdout
        counts = dict(re.findall(r"^(\w+) (\d+)$", events, re.MULTILINE))
        return {"running": state.returncode == 0 and state.stdout.strip() == "true",
                "oom": int(counts.get("oom", 0)), "oom_kill": int(counts.get("oom_kill", 0))}

    def snapshot(self, container: str, cutoff: bool) -> str:
        """At the cap, commit the paused container as the earlier client did, so nothing still running in it
        writes past the cutoff. The client is already gone by then."""
        if cutoff:
            return container_tool.freeze_snapshot(container, lambda: None)
        return frontier.snapshot(container)

    def grade(self, task: Mapping, snapshot: str) -> dict:
        return frontier.grade(task, snapshot)

    def images(self, task: Mapping) -> dict:
        row = frontier.control_summary([task])["tasks"][0]
        keys = ("environment_image", "tests_image", "platform", "participant_context", "participant_engine",
                "verifier_context", "verifier_engine")
        return {key: row.get(key) for key in keys}


def _unstarted(problem: Exception) -> dict:
    """The result of an attempt whose container never started. Docker Desktop pauses an idle engine, and the
    first container asked of it while it wakes can fail, so this is retried like any infrastructure failure."""
    return {"status": "container_unavailable", "seconds": 0.0, "cap_reached": False, "reply": "", "shell_calls": 0,
            "skills_loaded": [], "skill_scripts": [], "error": str(getattr(problem, "stderr", "") or problem)[-400:]}


def _settled(status: str, health: Mapping) -> str:
    """A session that ran to an end still cannot be scored if its container died, or if something in it was
    killed for memory without the task's own limit being reached: then the engine ran short, not the session."""
    starved = health["oom_kill"] > 0 and health["oom"] == 0
    return "container_killed" if status in FINAL and (not health["running"] or starved) else status


def _attempt(job: Job, task: Mapping, request: str, receipts: Path, session: Callable,
             bench: Bench) -> tuple[dict, str | None]:
    """One fresh container and session folder. Only a session that ran to an end is snapshotted."""
    try:
        container = bench.start(task)
    except (OSError, RuntimeError, subprocess.SubprocessError) as problem:
        return _unstarted(problem), None
    try:
        with tempfile.TemporaryDirectory(prefix="tbs-session-") as tmp:
            folder = Path(tmp) / "project"
            skills = tbs_client.prepare_folder(folder, job.arm, job.model)
            if skills is not None:
                bench.copy_skills(skills, container)
            result = session(job.model, folder, request, receipts, container=container, cap=job.cap)
            health = bench.health(container)
            result = {**result, "container": health, "status": _settled(result["status"], health)}
            if result["status"] not in FINAL:
                return result, None
            return result, bench.snapshot(container, bool(result.get("cap_reached")))
    finally:
        bench.stop(container)


def _graded(record: Mapping, target: Path, job: Job, bench: Bench) -> dict:
    """Grade a final record's snapshot unless it already has a verdict. The session is not run again."""
    scored = isinstance(record.get("grade", {}).get("correct"), bool)
    if scored or record["status"] not in FINAL or not record.get("snapshot"):
        return dict(record)
    graded = {**record, "grade": dict(bench.grade(bench.task(job.task), record["snapshot"]))}
    save(target, graded)
    return graded


def execute(job: Job, out: Path, *, session: Callable = tbs_client.run_session,
            authenticate: Callable[[], dict] = client.authenticate, pause: Callable[[float], None] = time.sleep,
            bench: Bench | None = None) -> dict:
    """Run one job unless it already has a final record. Infrastructure failures are retried, never scored."""
    bench = bench or Bench()
    target = out / job.path / "record.json"
    if target.is_file():
        saved = json.loads(target.read_text(encoding="utf-8"))
        if saved["status"] in FINAL:
            return _graded(saved, target, job, bench)
    _set_aside(out / job.path)
    task = bench.task(job.task)
    if not bench.ready(task):
        raise RuntimeError(f"{job.task}: no valid control receipt in {frontier.STATE}; run the controls command")
    auth = _checked(authenticate, pause)
    request = tbs_client.request(task, job.cap)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        result, snapshot = _attempt(job, task, request, out / job.path / f"attempt-{attempt}", session, bench)
        if result["status"] == "quota_exhausted":
            raise QuotaExhausted(f"{job.model}: {result.get('error', '')[:200]}")
        if result["status"] in RETRY and attempt < MAX_ATTEMPTS:
            pause(BACKOFF_SECONDS * attempt)
            continue
        if result["status"] == "network_error":
            raise NetworkDown(f"{job.path}: {result.get('error', '')[:200]}")
        break
    record = {**asdict(job), "path": str(job.path), **result, "attempts": attempt, "auth": auth,
              "prompt_sha256": hashlib.sha256(request.encode()).hexdigest(),
              "manifest_commit": frontier.MANIFEST["commit"], "task_git_tree": task.get("git_tree"),
              "images": bench.images(task), "snapshot": snapshot, "grade": {}}
    save(target, record)  # before grading, so a verifier failure never costs the session
    return _graded(record, target, job, bench)


def _verdict(record: Mapping) -> str:
    grade = record.get("grade") or {}
    if record["status"] not in FINAL:
        return f"unscored ({record['status']})"
    if not isinstance(grade.get("correct"), bool):
        return f"unscored ({grade.get('status', 'ungraded')})"
    return "pass" if grade["correct"] else "fail"


def _checks(record: Mapping) -> str:
    grade = record.get("grade") or {}
    counts = grade.get("checks") or grade.get("pytest_outcomes") or {}
    total = sum(counts.values())
    return f"{counts.get('passed', 0)}/{total}" if total else "-"


def run_wave(jobs: Sequence[Job], out: Path, *, workers: int = WORKERS, seed: int = SEED,
             runner: Callable[[Job, Path], dict] = execute, report: Report = _say) -> int:
    """A lane per model, so two jobs of one model never run together, and at most `workers` jobs at once."""
    order = list(jobs)
    random.Random(seed).shuffle(order)
    gate = threading.Semaphore(workers)
    providers = {native_client.PROVIDERS[job.model] for job in order}
    stopped: set[str] = set()

    def guarded(job: Job) -> dict | None:
        provider = native_client.PROVIDERS[job.model]
        with gate:
            if provider in stopped:
                return None
            try:
                return runner(job, out)
            except QuotaExhausted as limit:
                stopped.add(provider)
                report(f"STOPPED {provider}: {limit}")
            except NetworkDown as outage:
                stopped.update(providers)
                report(f"STOPPED (offline): {outage}")
            except Exception as problem:  # one broken job must not end the wave; it stays unscored
                report(f"UNSCORED {job.path}: {type(problem).__name__}: {problem}")
            return None

    lanes = {model: ThreadPoolExecutor(max_workers=1) for model in sorted({job.model for job in order})}
    futures = [lanes[job.model].submit(guarded, job) for job in order]
    done = 0
    for future in as_completed(futures):
        record = future.result()
        if record is None:
            continue
        done += 1
        report(f"[{done}/{len(order)}] {record['path']:<58} {record['status']:<10} {_verdict(record):<8} "
               f"checks={_checks(record)} {record['seconds']:>7}s shell={record.get('shell_calls', '-')} "
               f"skills={','.join(record['skills_loaded']) or '-'}")
    for lane in lanes.values():
        lane.shutdown()
    return 2 if stopped else 0


def copy_controls(source: Path, destination: Path, ids: Sequence[str]) -> list[Path]:
    """Copy each task's control receipt and its per-context copies; frontier accepts either. Source is only read."""
    if source.resolve() == destination.resolve():
        raise ValueError("the receipts are already in the controls folder")
    copied = []
    for name in ids:
        for found in (source / f"{name}.json", *sorted(source.glob(f"contexts/*/{name}.json"))):
            if found.is_file():
                target = destination / found.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                copied.append(Path(shutil.copy(found, target)))
    return copied


def controls(source: Path | None, preflight: bool) -> int:
    """Copy the pilot's receipts when a source is given, then say which tasks frontier will accept."""
    tasks = pilot_tasks()
    if source is not None:
        copied = copy_controls(source, frontier.STATE, [task["id"] for task in tasks])
        _say(f"copied {len(copied)} receipts into {frontier.STATE}")
    ready = []
    for task in tasks:
        if preflight and not frontier.ready(task):
            frontier.preflight(task)  # runs the benchmark's own negative and reference controls; slow
        ready.append(frontier.ready(task))
        _say(f"{task['id']:<34} ready={ready[-1]}")
    return 0 if all(ready) else 1


def render(records: Sequence[Mapping]) -> str:
    """A markdown table with one row per task, model and arm."""
    head = ("task", "model", "arm", "result", "checks", "seconds", "cap reached", "shell calls", "skills loaded")
    ordered = sorted(records, key=lambda row: (row["task"], row["model"], row["arm"], row["rep"]))
    rows = [(row["task"], row["model"], row["arm"], _verdict(row), _checks(row), str(row.get("seconds", "-")),
             "yes" if row.get("cap_reached") else "no", str(row.get("shell_calls", "-")),
             ", ".join(row.get("skills_loaded") or []) or "-") for row in ordered]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return "\n".join(lines + ["| " + " | ".join(cells) + " |" for cells in rows]) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("controls", "smoke", "pilot", "report"))
    parser.add_argument("--from", dest="source", type=Path, help="controls: a folder of verified control receipts")
    parser.add_argument("--preflight", action="store_true", help="controls: run the controls for tasks not ready")
    parser.add_argument("--models", default=",".join(MODELS))
    parser.add_argument("--workers", type=int, default=WORKERS, help="jobs at once; never two of one model")
    parser.add_argument("--stage", default="pilot", help="report: the stage to tabulate")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    models = tuple(args.models.split(","))
    if set(models) - set(native_client.PROVIDERS) or args.workers < 1:
        parser.error(f"--models takes {','.join(native_client.PROVIDERS)} and --workers at least 1")
    if args.action == "report":
        _say(render(load_records(args.out, (args.stage,))).rstrip("\n"))
        return 0
    if frontier.STATE != Path(os.environ["SCISKILLS_TBS_STATE"]):
        raise RuntimeError("frontier was imported before this module could name its controls folder")
    if args.action == "controls":
        return controls(args.source, args.preflight)
    tasks = pilot_tasks()
    jobs = smoke_jobs(tasks, models) if args.action == "smoke" else pilot_jobs(tasks, models)
    unready = [task["id"] for task in tasks if task["id"] in {job.task for job in jobs} and not frontier.ready(task)]
    if unready:
        _say("No valid control receipt, so nothing was run: " + ", ".join(unready))
        return 1
    _say(f"{args.action}: {len(jobs)} jobs, {args.workers} at a time, receipts under {args.out}")
    return run_wave(jobs, args.out, workers=args.workers)


if __name__ == "__main__":
    raise SystemExit(main())
