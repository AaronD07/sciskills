"""Round-2 arms: what a session is given beyond the task's own files and request.

none      the task as it is
hint      the family's one-sentence hint, placed before the answer instruction; nothing installed
skills2   the revised skills of round 1, installed in the session folder

review-plain and review-skills2 are review mode: the same two installs in a fresh session that is asked to
review the work an unaided session left behind.
"""

from collections.abc import Mapping
from pathlib import Path
from types import ModuleType

from benchmarks.traps import conditions
from benchmarks.traps.run import REVIEW_PROMPT
from benchmarks.traps.task import ANSWER_NOTE, Task

ARMS = ("none", "hint", "skills2")
# Review mode: a fresh session in the folder an unaided session left, asked to review that work.
REVIEW_ARMS = ("review-plain", "review-skills2")
INSTALL = {"none": "none", "hint": "none", "skills2": "skills2", "review-plain": "none",
           "review-skills2": "skills2"}
ANSWER_LEAD = ANSWER_NOTE.split("{spec}")[0]


def request(task: Task, family: ModuleType, arm: str) -> str:
    """The prompt a session receives: the request, the request with the hint, or the review request."""
    if arm not in INSTALL:
        raise ValueError(f"unknown arm {arm!r}")
    if arm in REVIEW_ARMS:
        return REVIEW_PROMPT.format(request=task.prompt)
    if arm != "hint":
        return task.prompt
    head, lead, tail = task.prompt.rpartition(ANSWER_LEAD)
    if not lead:
        raise ValueError(f"{task.task_id}: the request has no answer instruction to place the hint before")
    return f"{head}{family.HINT} {lead}{tail}"


def prepare(workspace: Path, files: Mapping[str, str], arm: str, model: str) -> None:
    """Create the session folder with the task files and whatever the arm installs."""
    if arm not in INSTALL:
        raise ValueError(f"unknown arm {arm!r}")
    conditions.prepare(workspace, files, INSTALL[arm], model)
