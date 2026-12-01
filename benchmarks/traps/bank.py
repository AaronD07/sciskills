"""The frozen proof-of-concept task set and its fingerprints."""

import hashlib
import json

from . import families
from .task import Task

POC_SEED = 101


def poc_tasks() -> tuple[Task, ...]:
    return tuple(family.build(variant, POC_SEED) for family in families.all_families() for variant in family.VARIANTS)


def fingerprint(task: Task) -> str:
    """Hash of everything the agent sees and everything the grader uses."""
    key = {name: [field.kind, field.correct, field.trap] for name, field in task.key.items()}
    blob = json.dumps({"files": dict(task.files), "prompt": task.prompt, "key": key}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def manifest() -> dict[str, str]:
    return {task.task_id: fingerprint(task) for task in poc_tasks()}


FRESH_SEED = 201
HELDOUT_SEEDS = (201, 202)


def full_tasks() -> tuple[Task, ...]:
    """Full run: one unseen instance of each development family, two of each held-out family."""
    fresh = [family.build(variant, FRESH_SEED) for family in families.all_families() for variant in family.VARIANTS]
    heldout = [family.build(variant, seed) for family in families.heldout_families() for variant in family.VARIANTS
               for seed in HELDOUT_SEEDS]
    return tuple(fresh + heldout)
