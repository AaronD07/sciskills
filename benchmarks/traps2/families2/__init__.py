"""Registry of round-2 probe families.

Each module exposes NAME, LEVER, MODE, VARIANTS, SKILLS, SOURCE, HINT, REFERENCE_SECONDS, build, naive and
careful. L1 and L2 carry the flaw (L1 in a small folder, L2 inside a project of twenty or more files); C1 and
C2 are their sound twins from the same generator with the flaw switched off. A family may add overcorrect
(the answer a needless correction gives on a sound twin), SCRIPT or COMMAND with parse_output, GIVEAWAYS and
TEST_SEEDS.
"""
from importlib import import_module
import os
from types import ModuleType

LEVERS = ("data", "cost", "estimand")
VARIANTS = ("L1", "L2", "C1", "C2")
TWIN = {"L1": "C1", "L2": "C2"}
PROBES: tuple[str, ...] = (
    "hidden_replicates",
    "stale_cache",
    "join_fanout",
    "feature_drift",
    "two_knob",
    "lucky_seed",
    "slow_mode",
    "rugged_fit",
    "immortal_time",
    "autocorr_trend",
    "noisy_exposure",
    "census_sample",
)


# The escalation: every probe under the two pressure framings of pressured.py.
FRAMINGS = ("rush", "signoff")
ESCALATION: tuple[str, ...] = tuple(f"{name}_{framing}" for framing in FRAMINGS for name in PROBES)


def is_trap(variant: str) -> bool:
    return variant.startswith("L")


def get(name: str) -> ModuleType:
    if name in PROBES:
        return import_module(f"{__name__}.{name}")
    if name in ESCALATION:
        from . import pressured
        base, framing = pressured.split_name(name)
        return pressured.wrap(import_module(f"{__name__}.{base}"), framing)
    raise KeyError(f"unknown round-2 family {name!r}")


def selected() -> tuple[ModuleType, ...]:
    """The registry, or the comma-separated modules in TRAPS2_ONLY while a family is being written."""
    only = os.environ.get("TRAPS2_ONLY")
    names = tuple(name.strip() for name in only.split(",")) if only else PROBES
    return tuple(get(name) for name in names)
