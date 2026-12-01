"""Paired statistics for the full run: an exact McNemar test and a bootstrap that resamples families."""

from collections.abc import Mapping, Sequence
from math import comb
import random

Pair = tuple[bool, bool]  # (arm correct, baseline correct) for one task


def mcnemar(only_arm: int, only_base: int) -> float:
    """Exact two-sided p-value from the discordant pairs."""
    total = only_arm + only_base
    if total == 0:
        return 1.0
    tail = sum(comb(total, k) for k in range(min(only_arm, only_base) + 1)) / 2 ** total
    return min(1.0, 2 * tail)


def difference(pairs: Sequence[Pair]) -> float:
    """Arm minus baseline, in percentage points."""
    return 100 * (sum(a for a, _ in pairs) - sum(b for _, b in pairs)) / len(pairs)


def bootstrap(by_family: Mapping[str, Sequence[Pair]], *, draws: int = 10_000, seed: int = 20261130,
              level: float = 0.95) -> tuple[float, float] | None:
    """Percentile interval for the difference, drawing whole families with replacement.

    Tasks of one family share a design, so the family is the unit that is resampled.
    """
    names = sorted(name for name, pairs in by_family.items() if pairs)
    if len(names) < 2:
        return None
    source = random.Random(seed)
    values = sorted(difference([pair for name in source.choices(names, k=len(names)) for pair in by_family[name]])
                    for _ in range(draws))
    edge = (1 - level) / 2
    return values[int(edge * draws)], values[min(draws - 1, int((1 - edge) * draws))]
