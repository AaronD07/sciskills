"""Seeds, cached task builds and fingerprints for round 2.

Some families need minutes to draw a task (a key that rests on many reruns), so a built task is kept on disk
under a name that includes a hash of everything that generates it. Screening seeds are never reused.
"""

from collections.abc import Sequence
import hashlib
import json
import os
from pathlib import Path
import platform
import tempfile
import threading
from types import ModuleType

import numpy
import pandas
import scipy
import sklearn

from benchmarks.traps import task as task_module
from benchmarks.traps.bank import fingerprint
from benchmarks.traps.task import Field, Task, make_task

from . import project
from .families2 import VARIANTS, is_trap

SCREEN_SEEDS = (301, 302)
DEV_SEEDS = (311, 312)
CACHE = Path.home() / "Library" / "Caches" / "sciskills-traps2" / "tasks"
SHARED_SOURCES = (Path(project.__file__), Path(task_module.__file__))
LIBRARIES = "; ".join([f"python {platform.python_version()}"] + [
    f"{module.__name__} {module.__version__}" for module in (numpy, scipy, pandas, sklearn)])
_locks: dict[Path, threading.Lock] = {}
_registry = threading.Lock()

__all__ = ["CACHE", "DEV_SEEDS", "SCREEN_SEEDS", "build", "dev_tasks", "fingerprint", "screen_tasks"]


def source_digest(family: ModuleType, libraries: str = LIBRARIES) -> str:
    """Hash of the family module, the shared modules its tasks are built with, and the library versions."""
    blob = hashlib.sha256(libraries.encode())
    for path in (Path(family.__file__), *getattr(family, "SOURCES", ()), *SHARED_SOURCES):
        blob.update(path.read_bytes())
    return blob.hexdigest()[:16]


def _lock(path: Path) -> threading.Lock:
    with _registry:
        return _locks.setdefault(path, threading.Lock())


def _pack(task: Task) -> dict:
    return {"family": task.family, "variant": task.variant, "mode": task.mode, "seed": task.seed,
            "files": dict(task.files), "prompt": task.prompt, "skills": list(task.skills),
            "key": {name: [field.kind, list(field.correct), None if field.trap is None else list(field.trap)]
                    for name, field in task.key.items()}}


def _unpack(saved: dict) -> Task:
    key = {name: Field(kind, tuple(correct), None if trap is None else tuple(trap))
           for name, (kind, correct, trap) in saved["key"].items()}
    return make_task(saved["family"], saved["variant"], saved["mode"], saved["seed"], saved["files"],
                     saved["prompt"], key, saved["skills"])


def build(family: ModuleType, variant: str, seed: int, cache: Path | None = CACHE) -> Task:
    """family.build(variant, seed), from the disk cache when the generating source has not changed.

    Worker threads that ask for the same task wait for one build instead of each starting their own.
    """
    if cache is None:
        return family.build(variant, seed)
    path = cache / f"{family.NAME}-{variant}-s{seed}-{source_digest(family)}.json"
    with _lock(path):
        if path.is_file():
            return _unpack(json.loads(path.read_text(encoding="utf-8")))
        task = family.build(variant, seed)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, scratch = tempfile.mkstemp(dir=path.parent, prefix=path.stem, suffix=".partial")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(_pack(task), out)
        os.replace(scratch, path)
        return task


def screen_tasks(families: Sequence[ModuleType], cache: Path | None = CACHE) -> tuple[Task, ...]:
    """The unaided screen: both trap variants of every family at the screening seeds."""
    return tuple(build(family, variant, seed, cache) for family in families
                 for variant in VARIANTS if is_trap(variant) for seed in SCREEN_SEEDS)


def dev_tasks(families: Sequence[ModuleType], cache: Path | None = CACHE) -> tuple[Task, ...]:
    """Kept families on fresh seeds: both trap variants and both sound twins."""
    return tuple(build(family, variant, seed, cache) for family in families
                 for variant in VARIANTS for seed in DEV_SEEDS)
