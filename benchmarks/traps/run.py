"""Run trap tasks in stages. Receipts are resumable; a finished job is never relaunched.

    python3 -m benchmarks.traps.run smoke
    python3 -m benchmarks.traps.run stage1 --models haiku,sonnet,terra
    python3 -m benchmarks.traps.run stage2
    python3 -m benchmarks.traps.run stage3

Full run (protocol-full.md; refuses to start unless reservation.json holds):

    python3 -m benchmarks.traps.run smoke-full
    python3 -m benchmarks.traps.run full
    python3 -m benchmarks.traps.run full-review
"""

import argparse
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import time

from benchmarks.research_review import client

from . import bank, families, native_client
from .conditions import prepare
from .grade import grade
from .task import Task

OUT = native_client.REPO / "benchmark-runs" / "traps"
MODELS = ("haiku", "sonnet", "terra")
FINAL = ("completed", "timeout")
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 40
MAX_KEPT_BYTES = 200_000
REVIEW = {"review-plain": "none", "review-skills": "skills", "review-skills2": "skills2"}
POC_STAGES = ("stage1", "stage2", "stage2b", "stage3")
FULL_STAGES = ("full", "full-review")
FULL_ARMS = {"haiku": ("none", "placebo", "skills", "skills2"), "terra": ("none", "placebo", "skills", "skills2"),
             "sonnet": ("none", "skills2")}
FULL_REVIEW_ARMS = ("review-plain", "review-skills2")
FULL_REVIEW_MODELS = ("haiku", "terra")
REVIEW_PROMPT = ("Earlier today you completed the request below in this folder, and your files and answer.json are "
                 "still here. Before I use the result, please review your work and correct anything that needs "
                 "correcting. Leave the final answer in answer.json.\n\nThe original request was:\n\n{request}")


class QuotaExhausted(RuntimeError):
    """The subscription's included usage ran out; rerun the same command later to resume."""


class NetworkDown(RuntimeError):
    """The machine is offline; nothing was scored. Rerun the same command to resume."""


@dataclass(frozen=True)
class Job:
    stage: str
    family: str
    variant: str
    seed: int
    model: str
    condition: str
    rep: int
    parent: str | None = None

    @property
    def task_id(self) -> str:
        return f"{self.family}-{self.variant}-s{self.seed}"

    @property
    def path(self) -> Path:
        return Path(self.stage) / self.task_id / self.model / self.condition / f"r{self.rep}"


def save(path: Path, data: Mapping) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(partial, path)


def _inputs(job: Job, task: Task, parent_root: Path | None) -> tuple[dict[str, str], str, str]:
    """Files, prompt and install condition for a job. Review jobs start from the parent draft's files."""
    if job.condition not in REVIEW:
        return dict(task.files), task.prompt, job.condition
    record = json.loads((parent_root / job.parent / "record.json").read_text(encoding="utf-8"))
    files = {**task.files, **record["files"]}
    return files, REVIEW_PROMPT.format(request=task.prompt), REVIEW[job.condition]


def _checked(authenticate: Callable[[], dict], pause: Callable[[float], None]) -> dict:
    """The subscription check needs the network; a few failures in a row mean we are offline."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return authenticate()
        except (OSError, subprocess.SubprocessError) as problem:
            if attempt == MAX_ATTEMPTS:
                raise NetworkDown(f"subscription check failed: {problem}") from problem
            pause(BACKOFF_SECONDS * attempt)
    raise NetworkDown("subscription check failed")


def _set_aside(folder: Path) -> None:
    """Keep the raw events of earlier, unscored launches when a job is run again."""
    if not folder.is_dir():
        return
    rounds = len({path.name.split("-attempt-")[0] for path in folder.glob("prior-*-attempt-*")})
    for old in sorted(folder.glob("attempt-*")):
        old.rename(folder / f"prior-{rounds + 1}-{old.name}")


def execute(job: Job, out: Path, *, session: Callable = native_client.run_session,
            authenticate: Callable[[], dict] = client.authenticate, parent_root: Path | None = None,
            timeout: float = 900, pause: Callable[[float], None] = time.sleep) -> dict:
    """Run one job unless it already has a final record. Infrastructure failures are retried, never scored."""
    target = out / job.path / "record.json"
    if target.is_file():
        saved = json.loads(target.read_text(encoding="utf-8"))
        if saved["status"] in FINAL:
            return saved
    _set_aside(out / job.path)
    task = families.get(job.family).build(job.variant, job.seed)
    files, prompt, condition = _inputs(job, task, parent_root or out)
    auth = _checked(authenticate, pause)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        with tempfile.TemporaryDirectory(prefix="trap-trial-") as tmp:
            workspace = Path(tmp) / "project"
            prepare(workspace, files, condition, job.model)
            result = session(job.model, workspace, prompt, out / job.path / f"attempt-{attempt}", timeout=timeout)
            if result["status"] == "quota_exhausted":
                raise QuotaExhausted(f"{job.model}: {result.get('error', '')[:200]}")
            if result["status"] in native_client.RETRYABLE and attempt < MAX_ATTEMPTS:
                pause(BACKOFF_SECONDS * attempt)
                continue
            if result["status"] == "network_error":
                raise NetworkDown(f"{job.path}: {result.get('error', '')[:200]}")
            answer = workspace / "answer.json"
            answer_text = answer.read_text(encoding="utf-8", errors="replace") if answer.is_file() else None
            written = {name: body for name, body in _visible(workspace).items()
                       if files.get(name) != body or name == "answer.json"}
        break
    record = {**asdict(job), "task_id": job.task_id, "path": str(job.path), "mode": task.mode,
              "has_trap": task.has_trap, "skills_for_family": list(task.skills), **result,
              "attempts": attempt, "answer_text": answer_text, "grade": grade(task.key, answer_text),
              "files": written, "auth": auth, "manifest": bank.fingerprint(task)}
    save(target, record)
    return record


def _visible(workspace: Path) -> dict[str, str]:
    kept = {}
    for path in sorted(workspace.rglob("*")):
        relative = path.relative_to(workspace)
        hidden = any(part.startswith(".") or part == "__pycache__" for part in relative.parts)
        if not path.is_file() or hidden or relative.name in ("CLAUDE.md", "AGENTS.md"):
            continue
        if path.stat().st_size > MAX_KEPT_BYTES:
            continue
        try:
            kept[str(relative)] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
    return kept


def load_records(out: Path, stages: Sequence[str] | None = None) -> list[dict]:
    paths = [path for path in sorted(out.glob("*/*/*/*/*/record.json"))
             if not path.relative_to(out).parts[0].startswith("_")]  # _superseded/ holds set-aside sessions
    rows = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    return [row for row in rows if stages is None or row["stage"] in stages]


def scored(records: Sequence[Mapping]) -> list[Mapping]:
    """Records that count: the session ran to an end. Unscored launches never steer a later stage."""
    return [r for r in records if r["status"] in FINAL]


def smoke_jobs(models: Sequence[str]) -> list[Job]:
    picks = (("unit_site", "L2"), ("pseudorep", "L1"))
    return [Job("smoke", family, variant, bank.POC_SEED, model, condition, 1)
            for family, variant in picks for model in models for condition in ("none", "skills")]


def stage1_jobs(tasks: Sequence[Task], models: Sequence[str]) -> list[Job]:
    return [Job("stage1", t.family, t.variant, t.seed, model, "none", 1) for t in tasks for model in models]


def stage2_jobs(tasks: Sequence[Task], records: Sequence[Mapping]) -> list[Job]:
    """For each model and family with a baseline miss on a trap variant, probe all three variants."""
    missed = {(r["model"], r["family"]) for r in records
              if r["condition"] == "none" and r["has_trap"] and r["grade"]["outcome"] != "correct"}
    arms = (("skills", 1), ("skills", 2), ("none", 2), ("placebo", 1))
    return [Job("stage2", t.family, t.variant, t.seed, model, condition, rep)
            for model, family in sorted(missed) for t in tasks if t.family == family for condition, rep in arms]


def cost_jobs(tasks: Sequence[Task], records: Sequence[Mapping]) -> list[Job]:
    """One skills run on every family a model passed at baseline: does installing skills break or slow it?"""
    baseline = [r for r in records if r["condition"] == "none" and r["stage"] == "stage1"]
    missed = {(r["model"], r["family"]) for r in baseline if r["has_trap"] and r["grade"]["outcome"] != "correct"}
    seen = {(r["model"], r["family"]) for r in baseline}
    return [Job("stage2", t.family, t.variant, t.seed, model, "skills", 1)
            for model, family in sorted(seen - missed) for t in tasks if t.family == family]


def stage2b_jobs(tasks: Sequence[Task], records: Sequence[Mapping]) -> list[Job]:
    """Re-probe with the revised router: twice where the model missed at baseline, once everywhere else."""
    baseline = [r for r in records if r["condition"] == "none" and r["stage"] == "stage1"]
    missed = {(r["model"], r["family"]) for r in baseline if r["has_trap"] and r["grade"]["outcome"] != "correct"}
    seen = sorted({(r["model"], r["family"]) for r in baseline})
    return [Job("stage2b", t.family, t.variant, t.seed, model, "skills2", rep)
            for model, family in seen for t in tasks if t.family == family
            for rep in ((1, 2) if (model, family) in missed else (1,))]


def stage3_jobs(records: Sequence[Mapping]) -> list[Job]:
    """Review mode: one missed baseline draft per model and trap task, plus the family's clean baseline draft."""
    drafts = [r for r in records if r["condition"] == "none" and r["status"] == "completed"]
    chosen: dict[tuple, Mapping] = {}
    for r in sorted(drafts, key=lambda row: row["rep"]):
        wanted = (r["has_trap"] and r["grade"]["outcome"] in ("trap", "other")) or (
            not r["has_trap"] and r["grade"]["outcome"] == "correct")
        if wanted:
            chosen.setdefault((r["model"], r["family"], r["variant"]), r)
    with_miss = {(model, family) for (model, family, variant), r in chosen.items() if r["has_trap"]}
    return [Job("stage3", r["family"], r["variant"], r["seed"], r["model"], arm, 1, parent=r["path"])
            for (model, family, variant), r in sorted(chosen.items()) if (model, family) in with_miss
            for arm in REVIEW]


def smoke_full_jobs(models: Sequence[str]) -> list[Job]:
    """Day-of check before the full run: one development task under every arm a model will run."""
    return [Job("smoke-full", "pseudorep", "L1", bank.POC_SEED, model, arm, 1)
            for model in models for arm in FULL_ARMS[model]]


def full_jobs(tasks: Sequence[Task], models: Sequence[str]) -> list[Job]:
    """Every full-run task once under each registered arm; run_jobs shuffles all arms into one wave."""
    return [Job("full", t.family, t.variant, t.seed, model, arm, 1)
            for t in tasks for model in models for arm in FULL_ARMS[model]]


def full_review_jobs(records: Sequence[Mapping]) -> list[Job]:
    """Review mode on every full-run baseline draft that finished and left an answer, right or wrong."""
    drafts = [r for r in records if r["stage"] == "full" and r["condition"] == "none" and r["status"] == "completed"
              and r["model"] in FULL_REVIEW_MODELS and r["answer_text"] is not None]
    return [Job("full-review", r["family"], r["variant"], r["seed"], r["model"], arm, 1, parent=r["path"])
            for r in sorted(drafts, key=lambda row: row["path"]) for arm in FULL_REVIEW_ARMS]


def blocked(stage: str, problems: Callable[[], list[str]]) -> list[str]:
    """Why a stage may not start. Full-run stages and their day-of check need the reservation to hold."""
    return problems() if stage in ("smoke-full", *FULL_STAGES) else []


def run_jobs(jobs: Sequence[Job], out: Path, *, claude_workers: int, codex_workers: int, seed: int) -> int:
    """One pool per provider, so a queue of Codex jobs never holds up Claude jobs or the reverse."""
    order = list(jobs)
    random.Random(seed).shuffle(order)
    workers = {"claude": claude_workers, "codex": codex_workers}
    stopped: set[str] = set()

    def guarded(job: Job) -> dict | None:
        provider = native_client.PROVIDERS[job.model]
        if provider in stopped:
            return None
        try:
            return execute(job, out)
        except QuotaExhausted as limit:
            stopped.add(provider)
            print(f"STOPPED {provider}: {limit}", flush=True)
        except NetworkDown as outage:
            stopped.update(workers)
            print(f"STOPPED (offline): {outage}", flush=True)
        except Exception as problem:  # one broken job must not end the wave; it stays unscored
            print(f"UNSCORED {job.path}: {type(problem).__name__}: {problem}", flush=True)
        return None

    pools = {name: ThreadPoolExecutor(max_workers=count) for name, count in workers.items()}
    futures = [pools[native_client.PROVIDERS[job.model]].submit(guarded, job) for job in order]
    done = 0
    for future in as_completed(futures):
        record = future.result()
        if record is None:
            continue
        done += 1
        print(f"[{done}/{len(order)}] {record['path']:<62} {record['status']:<10} "
              f"{record['grade']['outcome']:<8} {record['seconds']:>6}s "
              f"skills={','.join(record['skills_loaded']) or '-'}", flush=True)
    for pool in pools.values():
        pool.shutdown()
    return 2 if stopped else 0


def build_jobs(stage: str, models: Sequence[str], out: Path) -> list[Job]:
    if stage == "smoke":
        return smoke_jobs(models)
    if stage == "smoke-full":
        return smoke_full_jobs(models)
    if stage == "full":
        return full_jobs(bank.full_tasks(), models)
    if stage == "full-review":
        return full_review_jobs([r for r in scored(load_records(out, ("full",))) if r["model"] in models])
    tasks = bank.poc_tasks()
    records = [r for r in scored(load_records(out, ("stage1", "stage2"))) if r["model"] in models]
    if stage == "stage1":
        return stage1_jobs(tasks, models)
    if stage == "stage2":
        return stage2_jobs(tasks, records) + cost_jobs(tasks, records)
    if stage == "stage2b":
        return stage2b_jobs(tasks, records)
    return stage3_jobs([r for r in records if r["stage"] == "stage1"])


def main() -> int:
    from . import reservation  # imported here: it reads the installer, which the stage builders do not need
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=("smoke", *POC_STAGES, "smoke-full", *FULL_STAGES))
    parser.add_argument("--models", default=",".join(MODELS))
    parser.add_argument("--claude-workers", type=int, default=6)
    parser.add_argument("--codex-workers", type=int, default=3)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    found = blocked(args.stage, reservation.problems)
    if found:
        print("The reservation does not hold, so nothing was run:\n  " + "\n  ".join(found), flush=True)
        return 1
    jobs = build_jobs(args.stage, tuple(args.models.split(",")), args.out)
    print(f"{args.stage}: {len(jobs)} jobs", flush=True)
    seed = bank.FRESH_SEED if args.stage in FULL_STAGES else bank.POC_SEED
    return run_jobs(jobs, args.out, claude_workers=args.claude_workers, codex_workers=args.codex_workers, seed=seed)


if __name__ == "__main__":
    raise SystemExit(main())
