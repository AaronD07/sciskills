"""Find a skill's files by name.

Current skills live in packs/<pack>/skills/<name>/. Skills retired after a study
keep their studied text in benchmarks/original-skills/<name>.md, so the study
can still be rerun.
"""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def skill_dir(name):
    found = sorted(REPO.glob(f"packs/*/skills/{name}"))
    if not found:
        raise FileNotFoundError(f"no skill named {name!r} under packs/")
    return found[0]


def skill_md(name):
    found = sorted(REPO.glob(f"packs/*/skills/{name}/SKILL.md"))
    if found:
        return found[0]
    retired = REPO / "benchmarks" / "original-skills" / f"{name}.md"
    if retired.exists():
        return retired
    raise FileNotFoundError(f"no skill named {name!r} under packs/ or benchmarks/original-skills/")
