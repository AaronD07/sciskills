"""Registry of trap families. Each module exposes NAME, MODE, VARIANTS, SKILLS, SOURCE, build, naive, careful."""
from importlib import import_module
import os
from types import ModuleType

NAMES = (
    "pseudorep",
    "unit_site",
    "rule_wildcard",
    "group_leak",
    "select_leak",
    "dup_rows",
    "paired_order",
    "sentinel",
    "denominator",
    "subgroup",
    "convergence",
    "local_optimum",
    "blank_ic50",
    "period_alias",
    "climate_weight",
    "genomics_coords",
)


# Written after both skill versions were frozen, by authors who had not seen the revision. Never run in the POC.
HELDOUT: tuple[str, ...] = (
    "jd_mjd",
    "log_base",
    "time_split",
    "simpson",
    "example_inputs",
    "sd_vs_se",
    "lag_offset",
    "deg_rad",
)


def heldout_families() -> tuple[ModuleType, ...]:
    return tuple(import_module(f"{__name__}.{name}") for name in HELDOUT)


def all_families() -> tuple[ModuleType, ...]:
    return tuple(import_module(f"{__name__}.{name}") for name in NAMES)


def selected() -> tuple[ModuleType, ...]:
    """The registry, or the comma-separated modules in TRAPS_ONLY while a family is being written."""
    only = os.environ.get("TRAPS_ONLY")
    if not only:
        return all_families() + heldout_families()
    return tuple(import_module(f"{__name__}.{name.strip()}") for name in only.split(","))


def get(name: str) -> ModuleType:
    if name not in NAMES + HELDOUT:
        raise KeyError(f"unknown trap family {name!r}")
    return import_module(f"{__name__}.{name}")
