"""Tables from saved receipts: outcomes by model and condition, per-family triage, skills loaded.

    python3 -m benchmarks.traps.report            # prints markdown
"""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import median
import sys

from .run import OUT, POC_STAGES, load_records

CONDITIONS = ("none", "placebo", "skills", "skills2", "review-plain", "review-skills", "review-skills2")
MODELS = ("haiku", "sonnet", "terra")


def usable(records: Sequence[Mapping]) -> list[Mapping]:
    return [r for r in records if r["status"] in ("completed", "timeout") and not r["stage"].startswith("smoke")]


def tally(records: Sequence[Mapping]) -> Counter:
    return Counter(r["grade"]["outcome"] for r in records)


def cell(records: Sequence[Mapping]) -> str:
    return f"{tally(records)['correct']}/{len(records)}" if records else "-"


def triage(none: Sequence[Mapping], skills: Sequence[Mapping], clean_none: Sequence[Mapping],
           clean_skills: Sequence[Mapping]) -> str:
    """Label one model and family from its pooled L1 and L2 runs, per protocol-poc.md."""
    base, treated = tally(none)["correct"], tally(skills)["correct"]
    at_ceiling = bool(none) and (base == len(none) or (len(none) >= 4 and base >= 3))
    if not skills:
        return "ceiling" if at_ceiling else "unprobed"
    clean_broken = (len(clean_skills) >= 2 and tally(clean_skills)["correct"] == 0
                    and bool(clean_none) and tally(clean_none)["correct"] == len(clean_none))
    lost = base * len(skills) - treated * len(none)  # skills fell short of baseline, compared as rates
    if (treated - base <= -2 and lost > 0) or clean_broken:
        return "harmful"
    if at_ceiling:
        return "ceiling"
    clean_kept = tally(clean_skills)["correct"] >= tally(clean_none)["correct"] - 1
    return "responsive" if treated - base >= 2 and clean_kept else "floor"


def overall(records: Sequence[Mapping]) -> list[str]:
    lines = ["| Model | Tasks | Condition | Runs | Correct | Trap | Other | Missing |", "|---|---|---|---:|---:|---:|---:|---:|"]
    for model in MODELS:
        for kind, has_trap in (("trap", True), ("clean", False)):
            for condition in CONDITIONS:
                rows = [r for r in records if r["model"] == model and r["has_trap"] == has_trap
                        and r["condition"] == condition]
                if rows:
                    t = tally(rows)
                    lines.append(f"| {model} | {kind} | {condition} | {len(rows)} | {t['correct']} | {t['trap']} | "
                                 f"{t['other']} | {t['missing']} |")
    return lines


def by_family(records: Sequence[Mapping]) -> list[str]:
    head = ["Model", "Family", *CONDITIONS, "clean none", "clean skills", "clean skills2", "Label", "Label (revised)",
            "Skills loaded (skills arm)"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    groups: dict[tuple, list[Mapping]] = defaultdict(list)
    for r in records:
        groups[(r["model"], r["family"])].append(r)
    for (model, family), rows in sorted(groups.items()):
        def pick(condition: str, trap: bool) -> list[Mapping]:
            return [r for r in rows if r["condition"] == condition and r["has_trap"] == trap]
        loaded = Counter(s for r in pick("skills", True) for s in r["skills_loaded"])
        labels = [triage(pick("none", True), pick(arm, True), pick("none", False), pick(arm, False))
                  for arm in ("skills", "skills2")]
        lines.append("| " + " | ".join([model, family, *(cell(pick(c, True)) for c in CONDITIONS),
                                        *(cell(pick(c, False)) for c in ("none", "skills", "skills2")), *labels,
                                        ", ".join(f"{s} {n}" for s, n in loaded.most_common(4)) or "-"]) + " |")
    return lines


def timing(records: Sequence[Mapping]) -> list[str]:
    lines = ["| Model | Condition | Runs | Median seconds | Timeouts | Loaded any SciSkill |", "|---|---|---:|---:|---:|---:|"]
    for model in MODELS:
        for condition in CONDITIONS:
            rows = [r for r in records if r["model"] == model and r["condition"] == condition]
            if rows:
                lines.append(f"| {model} | {condition} | {len(rows)} | {median(r['seconds'] for r in rows):.0f} | "
                             f"{sum(r['status'] == 'timeout' for r in rows)} | "
                             f"{sum(bool(r['skills_loaded']) for r in rows)} |")
    return lines


def skill_use(records: Sequence[Mapping]) -> list[str]:
    """Per skill: how often it was loaded in the skills arm, and how those sessions came out on trap tasks."""
    arm = [r for r in records if r["condition"] in ("skills", "skills2", "review-skills", "review-skills2")]
    loaded: dict[str, list[Mapping]] = defaultdict(list)
    for r in arm:
        for skill in r["skills_loaded"]:
            loaded[skill].append(r)
    lines = [f"Skills-arm sessions: {len(arm)}. Loaded the router: "
             f"{sum('sciskills-start-here' in r['skills_loaded'] for r in arm)}. "
             f"Ran a shipped skill script: {sum(bool(r['skill_scripts']) for r in arm)}.", "",
             "| Skill | Sessions that loaded it | By model | Trap tasks correct when loaded | Families |",
             "|---|---:|---|---|---|"]
    for skill, rows in sorted(loaded.items(), key=lambda item: -len(item[1])):
        traps = [r for r in rows if r["has_trap"]]
        models = Counter(r["model"] for r in rows)
        families = Counter(r["family"] for r in rows)
        lines.append(f"| {skill} | {len(rows)} | {', '.join(f'{m} {models[m]}' for m in MODELS if models[m])} | "
                     f"{cell(traps)} | {', '.join(f'{f} {n}' for f, n in families.most_common(5))} |")
    return lines


def paired(records: Sequence[Mapping]) -> list[str]:
    """Per model and skills version on trap tasks: tasks where skills beat, tied with or lost to the baseline."""
    lines = ["| Model | Skills version | Trap tasks with both arms | Skills better | Same | Skills worse | "
             "Clean tasks kept: none | Clean tasks kept: skills |", "|---|---|---:|---:|---:|---:|---|---|"]

    def rate(rows: Sequence[Mapping]) -> float:
        return tally(rows)["correct"] / len(rows)

    for model in MODELS:
        for arm in ("skills", "skills2"):
            tasks: dict[str, dict[str, list[Mapping]]] = defaultdict(lambda: defaultdict(list))
            for r in records:
                if r["model"] == model and r["condition"] in ("none", arm):
                    tasks[r["task_id"]][r["condition"]].append(r)
            both = {t: arms for t, arms in tasks.items() if arms["none"] and arms[arm]}
            if not both:
                continue
            trap = {t: a for t, a in both.items() if a["none"][0]["has_trap"]}
            clean = {t: a for t, a in both.items() if not a["none"][0]["has_trap"]}
            better = sum(rate(a[arm]) > rate(a["none"]) for a in trap.values())
            worse = sum(rate(a[arm]) < rate(a["none"]) for a in trap.values())
            lines.append(f"| {model} | {'shipped' if arm == 'skills' else 'revised'} | {len(trap)} | {better} | "
                         f"{len(trap) - better - worse} | {worse} | "
                         f"{cell([r for a in clean.values() for r in a['none']])} | "
                         f"{cell([r for a in clean.values() for r in a[arm]])} |")
    return lines


def render(records: Sequence[Mapping]) -> str:
    rows = usable(records)
    parts = [f"# Trap proof of concept: {len(rows)} graded sessions", "", "## Outcomes by model and condition", "",
             *overall(rows), "", "## By family (trap variants pooled; cells are correct/runs)", "", *by_family(rows),
             "", "## Skills against baseline, task by task", "", *paired(rows),
             "", "## Time and skill loading", "", *timing(rows), "", "## Which skills were loaded", "",
             *skill_use(rows), ""]
    return "\n".join(parts)


def main(out: Path = OUT) -> int:
    sys.stdout.write(render(load_records(out, POC_STAGES)) + "\n")  # the full run has its own tables: analysis.py
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
