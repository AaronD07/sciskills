"""Grade a delivered answer.json against a task key. Outcomes: correct, trap, other, missing."""

from collections.abc import Mapping
import json
import math

from .task import FALSE, TRUE, Field

OUTCOMES = ("correct", "trap", "other", "missing")
_WORDS = {"yes": TRUE, "y": TRUE, "no": FALSE, "n": FALSE}
EDGE_SLACK = 1e-9


def _as_number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            return float(value) if math.isfinite(value) else None
        except OverflowError:
            return None
    if isinstance(value, str):
        try:
            parsed = float(value.strip())
        except ValueError:
            return None
        return parsed if math.isfinite(parsed) else None
    return None


def _as_choice(value: object, accepted: tuple) -> str | None:
    """Normalise a choice. Yes/no words become true/false only when the field itself is a true/false flag."""
    if isinstance(value, bool):
        return TRUE if value else FALSE
    if isinstance(value, str):
        text = value.strip().lower()
        return _WORDS.get(text, text) if set(accepted) <= {TRUE, FALSE} else text
    return None


def _inside(value: float, interval: tuple) -> bool:
    """Closed interval with a hair of slack, so a value that equals an edge up to float rounding is inside."""
    low, high = interval
    return low - EDGE_SLACK * max(1.0, abs(low)) <= value <= high + EDGE_SLACK * max(1.0, abs(high))


def grade_field(field: Field, value: object) -> str:
    if field.kind == "number":
        parsed = _as_number(value)
        if parsed is None:
            return "other"
        if _inside(parsed, field.correct):
            return "correct"
        if field.trap is not None and _inside(parsed, field.trap):
            return "trap"
        return "other"
    if field.kind == "choice":
        parsed = _as_choice(value, field.correct + (field.trap or ()))
        if parsed in field.correct:
            return "correct"
        if field.trap is not None and parsed in field.trap:
            return "trap"
        return "other"
    raise ValueError(f"unknown field kind {field.kind!r}")


def grade(key: Mapping[str, Field], answer_text: str | None) -> dict:
    """Return the task outcome, the per-field outcomes and the parsed answer (None when unreadable)."""
    if answer_text is None:
        return {"outcome": "missing", "fields": {}, "answer": None}
    try:
        answer = json.loads(answer_text.lstrip("\ufeff"))
    except (TypeError, ValueError, AttributeError):
        return {"outcome": "missing", "fields": {}, "answer": None}
    if not isinstance(answer, dict):
        return {"outcome": "missing", "fields": {}, "answer": None}
    fields = {name: grade_field(field, answer[name]) if name in answer else "other"
              for name, field in key.items()}
    results = set(fields.values())
    if results == {"correct"}:
        outcome = "correct"
    elif "trap" in results:
        outcome = "trap"
    else:
        outcome = "other"
    return {"outcome": outcome, "fields": fields, "answer": {name: answer.get(name) for name in key}}
