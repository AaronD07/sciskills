"""Immutable task and answer-key types shared by every trap family."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
import csv
import io
import random
from types import MappingProxyType

MODES = ("build", "extend", "check")
TRUE, FALSE = "true", "false"


@dataclass(frozen=True)
class Field:
    """One graded entry of answer.json. Numbers use closed intervals, choices use accepted strings."""

    kind: str
    correct: tuple
    trap: tuple | None = None


@dataclass(frozen=True)
class Task:
    family: str
    variant: str
    mode: str
    seed: int
    files: MappingProxyType
    prompt: str
    key: MappingProxyType
    skills: tuple = ()

    @property
    def task_id(self) -> str:
        return f"{self.family}-{self.variant}-s{self.seed}"

    @property
    def has_trap(self) -> bool:
        return any(field.trap is not None for field in self.key.values())


def make_task(family: str, variant: str, mode: str, seed: int, files: Mapping[str, str], prompt: str,
              key: Mapping[str, Field], skills: Iterable[str] = ()) -> Task:
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    if "answer.json" in files:
        raise ValueError("a task must not ship its own answer.json")
    return Task(family, variant, mode, seed, MappingProxyType(dict(files)), prompt,
                MappingProxyType(dict(key)), tuple(skills))


def band(low: float, high: float, trap: tuple[float, float] | None = None) -> Field:
    """A numeric field accepted anywhere in [low, high]; trap is an optional (low, high) interval."""
    if low > high or (trap is not None and trap[0] > trap[1]):
        raise ValueError("interval bounds are reversed")
    if trap is not None and not (trap[1] < low or trap[0] > high):
        raise ValueError("trap interval overlaps the correct interval")
    return Field("number", (float(low), float(high)), None if trap is None else tuple(map(float, trap)))


def number(value: float, tol: float, trap: float | None = None, trap_tol: float | None = None) -> Field:
    """A numeric field within tol of value. The trap value must sit at least four tolerances away."""
    if tol < 0:
        raise ValueError("tolerance must be non-negative")
    if trap is None:
        return band(value - tol, value + tol)
    width = tol if trap_tol is None else trap_tol
    if abs(trap - value) < 4 * max(tol, width):
        raise ValueError(f"trap {trap} is too close to correct value {value} for tolerance {tol}")
    return band(value - tol, value + tol, trap=(trap - width, trap + width))


def choice(correct: str | Sequence[str], trap: str | Sequence[str] | None = None) -> Field:
    """A categorical field. Values are compared case-insensitively after stripping."""
    accepted = _normalised(correct)
    snare = None if trap is None else _normalised(trap)
    if snare is not None and set(snare) & set(accepted):
        raise ValueError("a choice cannot be both correct and the trap")
    return Field("choice", accepted, snare)


def flag(correct: bool, trap: bool | None = None) -> Field:
    """A true/false field. Answers may be JSON booleans or yes/no/true/false strings."""
    if trap is not None and bool(trap) == bool(correct):
        raise ValueError("a flag's trap must be the opposite decision")
    return Field("choice", (TRUE if correct else FALSE,), None if trap is None else (TRUE if trap else FALSE,))


def _normalised(values: str | bool | Sequence[str]) -> tuple[str, ...]:
    items = (values,) if isinstance(values, (str, bool)) else tuple(values)
    return tuple(str(item).strip().lower() for item in items)


def rng(seed: int, name: str) -> random.Random:
    """A reproducible generator that differs between families and variants sharing one seed."""
    return random.Random(f"traps/{name}/{seed}")


def csv_text(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def read_csv(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


ANSWER_NOTE = "Write the final answer to answer.json as a JSON object: {spec}."


def with_answer(request: str, spec: str) -> str:
    """Append the neutral deliverable instruction every task ends with."""
    return request.rstrip() + " " + ANSWER_NOTE.format(spec=spec)
