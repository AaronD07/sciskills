"""Run round-2 sessions in stages. Receipts are resumable; a finished job is never relaunched.

    python3 -m benchmarks.traps2.run2 smoke            # one task under every arm, both clients; not analysed
    python3 -m benchmarks.traps2.run2 screen           # unaided screen, first round
    python3 -m benchmarks.traps2.run2 screen           # again: second round where the first left a family open
    python3 -m benchmarks.traps2.run2 dev              # kept families on fresh seeds: none, hint, skills2
    python3 -m benchmarks.traps2.run2 review           # review mode on every unaided draft of the dev stage
    python3 -m benchmarks.traps2.run2 screen --families escalation    # the same stages for the escalation

Every stage except smoke refuses to start unless reservation2.json holds (protocol-round2-poc.md).
"""

import argparse
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import random
import sys
import tempfile
import time
from types import ModuleType

from benchmarks.research_review import client
from benchmarks.traps import native_client
from benchmarks.traps.grade import grade
from benchmarks.traps.run import (BACKOFF_SECONDS, FINAL, MAX_ATTEMPTS, NetworkDown, QuotaExhausted, _checked,
                                  _set_aside, _visible, load_records, save)
from benchmarks.traps.task import Task

from . import arms, bank2, families2, screen

OUT = native_client.REPO / "benchmark-runs" / "traps2"
MODELS = ("sonnet", "terra")
TIME_LIMIT = 1800.0  # seconds; the idle limit is the same, so a long quiet command is never cut short
SMOKE = ("census_sample", "L1", 11)
SCREEN_ROUND = len(bank2.SCREEN_SEEDS) * 2
STAGES = ("smoke", "screen", "dev", "review")
FAMILY_SETS = {"probes": families2.PROBES, "escalation": families2.ESCALATION}
Report = Callable[[str], None]


@dataclass(frozen=True)
class Job:
    stage: str
    family: str
    variant: str
    seed: int
    model: str
    arm: str
    rep: int
    parent: str | None = None  # review mode: the path of the unaided draft being reviewed

    @property
    def task_id(self) -> str:
        return f"{self.family}-{self.variant}-s{self.seed}"

    @property
    def path(self) -> Path:
        return Path(self.stage) / self.task_id / self.model / self.arm / f"r{self.rep}"


def _say(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _key(task: Task) -> dict[str, list]:
    return {name: [field.kind, list(field.correct), None if field.trap is None else list(field.trap)]
            for name, field in task.key.items()}


def execute(job: Job, out: Path, *, session: Callable = native_client.run_session,
            authenticate: Callable[[], dict] = client.authenticate,
            build: Callable[[ModuleType, str, int], Task] = bank2.build,
            pause: Callable[[float], None] = time.sleep) -> dict:
    """Run one job unless it already has a final record. Infrastructure failures are retried, never scored."""
    target = out / job.path / "record.json"
    if target.is_file():
        saved = json.loads(target.read_text(encoding="utf-8"))
        if saved["status"] in FINAL:
            return saved
    _set_aside(out / job.path)
    family = families2.get(job.family)
    task = build(family, job.variant, job.seed)
    files, prompt = dict(task.files), arms.request(task, family, job.arm)
    if job.parent is not None:  # a review starts from everything the draft left in its folder
        draft = json.loads((out / job.parent / "record.json").read_text(encoding="utf-8"))
        files = {**files, **draft["files"]}
    auth = _checked(authenticate, pause)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        with tempfile.TemporaryDirectory(prefix="trap2-trial-") as tmp:
            workspace = Path(tmp) / "project"
            arms.prepare(workspace, files, job.arm, job.model)
            result = session(job.model, workspace, prompt, out / job.path / f"attempt-{attempt}",
                             timeout=TIME_LIMIT, idle_limit=TIME_LIMIT)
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
    record = {**asdict(job), "task_id": job.task_id, "path": str(job.path), "lever": family.LEVER,
              "is_trap": families2.is_trap(job.variant), "prompt": prompt, "time_limit": TIME_LIMIT, **result,
              "attempts": attempt, "answer_text": answer_text, "grade": grade(task.key, answer_text),
              "key": _key(task), "files": written, "auth": auth, "manifest": bank2.fingerprint(task)}
    save(target, record)
    return record


def scored(records: Sequence[Mapping]) -> list[Mapping]:
    """Records that count: the session ran to an end. Unscored launches never steer a later stage."""
    return [record for record in records if record["status"] in FINAL]


def smoke_jobs(models: Sequence[str]) -> list[Job]:
    family, variant, seed = SMOKE
    return [Job("smoke", family, variant, seed, model, arm, 1) for model in models for arm in arms.ARMS]


def _screen_round(families: Sequence[ModuleType], model: str, rep: int) -> list[Job]:
    return [Job(screen.SCREEN_STAGE, family.NAME, variant, seed, model, screen.UNAIDED, rep)
            for family in families for variant in families2.VARIANTS if families2.is_trap(variant)
            for seed in bank2.SCREEN_SEEDS]


def screen_jobs(families: Sequence[ModuleType], models: Sequence[str], records: Sequence[Mapping]) -> list[Job]:
    """Round one for an undecided pair; round two once its complete first round decided nothing."""
    outcomes = screen.screen_outcomes(scored(records))
    jobs: list[Job] = []
    for model in models:
        for family in families:
            seen = outcomes.get((model, family.NAME), [])
            if screen.decide(seen[:screen.MAX_SESSIONS]) != "pending":
                continue
            jobs += _screen_round((family,), model, 1)
            if len(seen) >= SCREEN_ROUND:
                jobs += _screen_round((family,), model, 2)
    return jobs


def dev_jobs(families: Sequence[ModuleType], models: Sequence[str], records: Sequence[Mapping]) -> list[Job]:
    """Every arm once on the fresh seeds, flawed tasks and sound twins, for the pairs the screen kept."""
    kept = set(screen.kept(scored(records)))
    return [Job("dev", family.NAME, variant, seed, model, arm, 1)
            for model in models for family in families if (model, family.NAME) in kept
            for variant in families2.VARIANTS for seed in bank2.DEV_SEEDS for arm in arms.ARMS]


def review_jobs(records: Sequence[Mapping]) -> list[Job]:
    """Review mode: a plain review and a review with skills of every unaided draft that finished with an answer."""
    drafts = [record for record in scored(records)
              if record["stage"] == "dev" and record["arm"] == screen.UNAIDED and record["status"] == "completed"
              and record["answer_text"] is not None]
    return [Job("review", draft["family"], draft["variant"], draft["seed"], draft["model"], arm, 1,
                parent=draft["path"])
            for draft in sorted(drafts, key=lambda row: row["path"]) for arm in arms.REVIEW_ARMS]


def run_wave(jobs: Sequence[Job], out: Path, *, claude_workers: int, codex_workers: int, seed: int,
             runner: Callable[[Job, Path], dict] = execute, report: Report = _say) -> int:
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
            return runner(job, out)
        except QuotaExhausted as limit:
            stopped.add(provider)
            report(f"STOPPED {provider}: {limit}")
        except NetworkDown as outage:
            stopped.update(workers)
            report(f"STOPPED (offline): {outage}")
        except Exception as problem:  # one broken job must not end the wave; it stays unscored
            report(f"UNSCORED {job.path}: {type(problem).__name__}: {problem}")
        return None

    pools = {name: ThreadPoolExecutor(max_workers=count) for name, count in workers.items()}
    futures = [pools[native_client.PROVIDERS[job.model]].submit(guarded, job) for job in order]
    done = 0
    for future in as_completed(futures):
        record = future.result()
        if record is None:
            continue
        done += 1
        report(f"[{done}/{len(order)}] {record['path']:<58} {record['status']:<10} "
               f"{record['grade']['outcome']:<8} {record['seconds']:>7}s "
               f"skills={','.join(record['skills_loaded']) or '-'}")
    for pool in pools.values():
        pool.shutdown()
    return 2 if stopped else 0


def family_set(name: str) -> tuple[ModuleType, ...]:
    """The twelve probes, or the same probes under the escalation's two pressure framings."""
    if name not in FAMILY_SETS:
        raise ValueError(f"unknown family set {name!r}")
    return tuple(families2.get(family) for family in FAMILY_SETS[name])


def build_jobs(stage: str, models: Sequence[str], out: Path, families: Sequence[ModuleType]) -> list[Job]:
    if stage == "smoke":
        return smoke_jobs(models)
    names = {family.NAME for family in families}
    if stage == "review":
        return review_jobs([record for record in load_records(out, ("dev",))
                            if record["model"] in models and record["family"] in names])
    records = [record for record in load_records(out, (screen.SCREEN_STAGE,)) if record["model"] in models]
    return screen_jobs(families, models, records) if stage == "screen" else dev_jobs(families, models, records)


def main() -> int:
    from . import reservation2  # imported here: it reads the installer, which the stage builders do not need
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("--models", default=",".join(MODELS))
    parser.add_argument("--claude-workers", type=int, default=6)
    parser.add_argument("--codex-workers", type=int, default=3)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--families", choices=tuple(FAMILY_SETS), default="probes")
    args = parser.parse_args()
    found = [] if args.stage == "smoke" else reservation2.problems()
    if found:
        _say("The reservation does not hold, so nothing was run:\n  " + "\n  ".join(found))
        return 1
    jobs = build_jobs(args.stage, tuple(args.models.split(",")), args.out, family_set(args.families))
    _say(f"{args.stage} ({args.families}): {len(jobs)} jobs")
    return run_wave(jobs, args.out, claude_workers=args.claude_workers, codex_workers=args.codex_workers,
                    seed=bank2.SCREEN_SEEDS[0])


if __name__ == "__main__":
    raise SystemExit(main())
