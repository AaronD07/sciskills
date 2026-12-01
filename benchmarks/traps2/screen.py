"""The screening rule: is a family hard enough, unaided, to keep for a model?

Up to eight unaided sessions per model and family (two trap variants, two seeds, two runs). The third correct
answer rejects the family; six sessions that were not correct keep it. Only `correct` is a pass.
"""

from collections.abc import Mapping, Sequence

PASS = "correct"
MAX_SESSIONS = 8
REJECT_AT_PASSES = 3
KEEP_AT_FAILURES = 6
HINT_TASKS = 4
REPAIRED_AT = 3
SCREEN_STAGE = "screen"
UNAIDED = "none"


def decide(outcomes: Sequence[str]) -> str:
    """keep, reject or pending, from the unaided outcomes seen so far. Order does not matter."""
    if len(outcomes) > MAX_SESSIONS:
        raise ValueError(f"a screen has at most {MAX_SESSIONS} sessions, got {len(outcomes)}")
    passes = sum(outcome == PASS for outcome in outcomes)
    if passes >= REJECT_AT_PASSES:
        return "reject"
    if len(outcomes) - passes >= KEEP_AT_FAILURES:
        return "keep"
    return "pending"


def screen_outcomes(records: Sequence[Mapping]) -> dict[tuple[str, str], list[str]]:
    """Unaided screening outcomes by (model, family)."""
    found: dict[tuple[str, str], list[str]] = {}
    for record in records:
        if record["stage"] == SCREEN_STAGE and record["arm"] == UNAIDED:
            found.setdefault((record["model"], record["family"]), []).append(record["grade"]["outcome"])
    return found


def decisions(records: Sequence[Mapping]) -> dict[tuple[str, str], str]:
    return {pair: decide(outcomes) for pair, outcomes in screen_outcomes(records).items()}


def kept(records: Sequence[Mapping]) -> tuple[tuple[str, str], ...]:
    """The (model, family) pairs the screen keeps, sorted."""
    return tuple(sorted(pair for pair, verdict in decisions(records).items() if verdict == "keep"))


def repairable(hinted_trap_outcomes: Sequence[str]) -> bool:
    """A kept family is fair for a model when the one-sentence hint fixes at least three of its four trap tasks."""
    return (len(hinted_trap_outcomes) >= HINT_TASKS
            and sum(outcome == PASS for outcome in hinted_trap_outcomes) >= REPAIRED_AT)
