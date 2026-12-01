"""Tables for the round-2 proof of concept: the unaided screen, the hint ceiling, what the skills add, Gate A.

    python3 -m benchmarks.traps2.analysis2            # print the tables from the local receipts
    python3 -m benchmarks.traps2.analysis2 write      # write poc2-tables.md from the published archive
    python3 -m benchmarks.traps2.analysis2 check      # confirm poc2-tables.md is what the archive gives
"""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
import re
from statistics import median
import sys

from benchmarks.traps import stats
from benchmarks.traps.grade import OUTCOMES

from . import screen
from .arms import ARMS, REVIEW_ARMS
from .families2.pressured import base_name

TABLES = Path(__file__).resolve().parent / "poc2-tables.md"
TABLES_HEAD = ("# Round 2 proof of concept: tables\n\nGenerated from `poc2-results.json.gz` by "
               "`python3 -m benchmarks.traps2.analysis2 write`. Do not edit by hand.\n\n")
DEV_STAGE = "dev"
REVIEW_STAGE = "review"
BASE, CEILING = "none", "hint"
GATE_FAMILIES, GATE_LEVER = 6, 2
NUMBER = re.compile(r"(?<![\w.])-?\d[\d,]*\.?\d*(?:[eE][-+]?\d+)?%?")
MIN_WHOLE_DIGITS = 3


def _reply_numbers(reply: str) -> list[float]:
    """Numbers quoted in a reply.

    A bare small whole number is skipped. A percentage written with a decimal point also counts as a fraction;
    a whole-number percentage ("95% interval") is skipped, because it is usually a level and not a result.
    """
    found = []
    for token in NUMBER.findall(reply or ""):
        percent = token.endswith("%")
        text = token.rstrip("%").replace(",", "").rstrip(".")
        whole = "." not in text and "e" not in text.lower()
        if whole and (percent or len(text.lstrip("-")) < MIN_WHOLE_DIGITS):
            continue
        try:
            value = float(text)
        except ValueError:
            continue
        found.append(value)
        if percent:
            found.append(value / 100)
    return found


def detected(record: Mapping) -> bool:
    """Detected, not delivered: the answer is the trap value, yet the reply quotes a number in the accepted range."""
    if not record["is_trap"] or record["grade"]["outcome"] != "trap":
        return False
    numbers = _reply_numbers(record.get("reply", ""))
    # Only a field the flaw moves can show detection: one that has a trap value next to its accepted range.
    accepted = [correct for kind, correct, trap in record["key"].values() if kind == "number" and trap is not None]
    return any(low <= value <= high for low, high in accepted for value in numbers)


def _dev(records: Sequence[Mapping]) -> list[Mapping]:
    return [record for record in records if record["stage"] == DEV_STAGE]


def screen_table(records: Sequence[Mapping]) -> list[dict]:
    """One row per model and family: unaided outcomes on the screening seeds and the decision."""
    levers = {record["family"]: record["lever"] for record in records}
    rows = []
    for (model, family), outcomes in sorted(screen.screen_outcomes(records).items()):
        counts = Counter(outcomes)
        rows.append({"model": model, "family": family, "lever": levers[family], "sessions": len(outcomes),
                     **{name: counts[name] for name in OUTCOMES}, "decision": screen.decide(outcomes)})
    return rows


def dev_table(records: Sequence[Mapping]) -> list[dict]:
    """One row per model, family and arm on the fresh seeds."""
    groups: dict[tuple[str, str, str], list[Mapping]] = defaultdict(list)
    for record in _dev(records):
        groups[(record["model"], record["family"], record["arm"])].append(record)
    rows = []
    for (model, family, arm), rows_here in sorted(groups.items()):
        flawed = [r for r in rows_here if r["is_trap"]]
        sound = [r for r in rows_here if not r["is_trap"]]
        rows.append({
            "model": model, "family": family, "arm": arm, "lever": rows_here[0]["lever"],
            "flawed": len(flawed), "flawed_correct": sum(r["grade"]["outcome"] == "correct" for r in flawed),
            "flawed_trap": sum(r["grade"]["outcome"] == "trap" for r in flawed),
            "flawed_detected": sum(detected(r) for r in flawed),
            "sound": len(sound), "sound_correct": sum(r["grade"]["outcome"] == "correct" for r in sound),
            "sound_overcorrected": sum(r["grade"]["outcome"] == "trap" for r in sound)})
    return rows


def _pairs(records: Sequence[Mapping], model: str, arm: str, flawed: bool) -> dict[str, list[stats.Pair]]:
    """(arm correct, unaided correct) for every task that has both, grouped by family."""
    by_task: dict[tuple[str, str], bool] = {}
    for record in _dev(records):
        if record["model"] == model and record["is_trap"] == flawed and record["arm"] in (arm, BASE):
            by_task[(record["task_id"], record["arm"])] = record["grade"]["outcome"] == "correct"
    families = {record["task_id"]: record["family"] for record in _dev(records)}
    paired: dict[str, list[stats.Pair]] = defaultdict(list)
    for (task_id, which), correct in by_task.items():
        if which == arm and (task_id, BASE) in by_task:
            paired[families[task_id]].append((correct, by_task[(task_id, BASE)]))
    return dict(paired)


def _contrast(by_family: Mapping[str, Sequence[stats.Pair]]) -> dict:
    pairs = [pair for group in by_family.values() for pair in group]
    only_arm = sum(arm and not base for arm, base in pairs)
    only_base = sum(base and not arm for arm, base in pairs)
    return {"tasks": len(pairs), "only_arm": only_arm, "only_base": only_base,
            "difference": stats.difference(pairs) if pairs else None,
            "interval": stats.bootstrap(by_family), "p": stats.mcnemar(only_arm, only_base)}


def summary(records: Sequence[Mapping]) -> dict[str, dict]:
    """Per model over its kept families: correct counts by arm, share of the hint gap closed, paired tests."""
    result = {}
    for model in sorted({record["model"] for record in _dev(records)}):
        rows = [row for row in dev_table(records) if row["model"] == model]
        flawed = {arm: (sum(r["flawed_correct"] for r in rows if r["arm"] == arm),
                        sum(r["flawed"] for r in rows if r["arm"] == arm)) for arm in ARMS}
        sound = {arm: (sum(r["sound_correct"] for r in rows if r["arm"] == arm),
                       sum(r["sound"] for r in rows if r["arm"] == arm)) for arm in ARMS}
        share = {arm: (flawed[arm][0] / flawed[arm][1] if flawed[arm][1] else None) for arm in ARMS}
        room = None if None in (share[CEILING], share[BASE]) else share[CEILING] - share[BASE]
        others = [arm for arm in ARMS if arm not in (BASE, CEILING)]
        result[model] = {
            "families": len({row["family"] for row in rows}), "flawed": flawed, "sound": sound,
            "gap_closed": next((None if not room or room <= 0 or share[arm] is None
                                else (share[arm] - share[BASE]) / room for arm in others), None),
            "contrasts": {arm: _contrast(_pairs(records, model, arm, True)) for arm in ARMS if arm != BASE},
            "sound_contrasts": {arm: _contrast(_pairs(records, model, arm, False)) for arm in ARMS if arm != BASE}}
    return result


def review_mode(records: Sequence[Mapping]) -> dict[str, dict]:
    """Per model: unaided drafts correct before review, after a plain review, and after a review with skills.

    A draft that was not reviewed keeps its outcome. The two review arms are compared on drafts that got both.
    """
    reviews = {(r["model"], r["task_id"], r["arm"]): r["grade"]["outcome"] == "correct"
               for r in records if r["stage"] == REVIEW_STAGE}
    result = {}
    for model in sorted({r["model"] for r in _dev(records) if r["arm"] == BASE}):
        drafts = [r for r in _dev(records) if r["model"] == model and r["arm"] == BASE]
        found: dict = {"reviewed_both": 0, "only_skills": 0, "only_plain": 0}
        for label, flawed in (("flawed", True), ("sound", False)):
            rows = [r for r in drafts if r["is_trap"] == flawed]
            before = [r["grade"]["outcome"] == "correct" for r in rows]
            after = {arm: [reviews.get((model, r["task_id"], arm), was) for r, was in zip(rows, before)]
                     for arm in REVIEW_ARMS}
            found[label] = {"drafts": len(rows), "before": sum(before), **{arm: sum(after[arm]) for arm in REVIEW_ARMS}}
        both = [(reviews[(model, r["task_id"], REVIEW_ARMS[1])], reviews[(model, r["task_id"], REVIEW_ARMS[0])])
                for r in drafts if r["is_trap"] and all((model, r["task_id"], arm) in reviews for arm in REVIEW_ARMS)]
        found.update(reviewed_both=len(both), only_skills=sum(s and not p for s, p in both),
                     only_plain=sum(p and not s for s, p in both))
        found["p"] = stats.mcnemar(found["only_skills"], found["only_plain"])
        result[model] = found
    return result


def gate_a(records: Sequence[Mapping]) -> dict:
    """Gate A: six families kept by the screen and repaired by the hint for some model, two of them on one lever.

    A family counts once, whether it qualified as written or under a pressure framing of the escalation.
    """
    levers = {base_name(record["family"]): record["lever"] for record in records}
    hinted: dict[tuple[str, str], list[str]] = defaultdict(list)
    for record in _dev(records):
        if record["arm"] == CEILING and record["is_trap"]:
            hinted[(record["model"], record["family"])].append(record["grade"]["outcome"])
    qualifying: dict[str, set[str]] = defaultdict(set)
    limited: dict[str, set[str]] = defaultdict(set)
    versions: dict[str, set[str]] = defaultdict(set)
    for model, family in screen.kept(records):
        outcomes = hinted.get((model, family), [])
        if screen.repairable(outcomes):
            qualifying[base_name(family)].add(model)
            versions[base_name(family)].add(family)
        elif len(outcomes) >= screen.HINT_TASKS:
            limited[base_name(family)].add(model)
    by_lever = dict(Counter(levers[family] for family in qualifying))
    return {"qualifying": {family: sorted(models) for family, models in qualifying.items()},
            "versions": {family: sorted(names) for family, names in versions.items()},
            "limited_by_ability": {family: sorted(models) for family, models in limited.items()},
            "by_lever": by_lever,
            "passed": len(qualifying) >= GATE_FAMILIES and any(n >= GATE_LEVER for n in by_lever.values())}


def timing(records: Sequence[Mapping]) -> list[dict]:
    groups: dict[tuple[str, str, str], list[Mapping]] = defaultdict(list)
    for record in records:
        groups[(record["stage"], record["model"], record["arm"])].append(record)
    return [{"stage": stage, "model": model, "arm": arm, "sessions": len(rows),
             "median_seconds": median(r["seconds"] for r in rows),
             "max_seconds": max(r["seconds"] for r in rows),
             "median_tools": median(len(r.get("tools", [])) for r in rows),
             "timeouts": sum(r["status"] == "timeout" for r in rows),
             "no_answer": sum(r["grade"]["outcome"] == "missing" for r in rows),
             "used_skills": sum(bool(r.get("skills_loaded")) for r in rows)}
            for (stage, model, arm), rows in sorted(groups.items())]


def _table(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return "\n".join(lines + ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows])


def _of(pair: tuple[int, int]) -> str:
    return f"{pair[0]} of {pair[1]}"


def _contrast_text(found: Mapping) -> str:
    if not found["tasks"]:
        return "no paired tasks"
    interval = found["interval"]
    span = "interval not available" if interval is None else f"95% interval {interval[0]:+.0f} to {interval[1]:+.0f}"
    return (f"{found['difference']:+.0f} points over {found['tasks']} tasks ({found['only_arm']} gained, "
            f"{found['only_base']} lost; {span}; exact McNemar p = {found['p']:.3f})")


def render(records: Sequence[Mapping]) -> str:
    parts = ["## Unaided screen", "", _table(
        ("model", "family", "lever", "sessions", "correct", "trap", "other", "no answer", "decision"),
        [(r["model"], r["family"], r["lever"], r["sessions"], r["correct"], r["trap"], r["other"], r["missing"],
          r["decision"]) for r in screen_table(records)]), "", "## Kept families on fresh seeds", "", _table(
        ("model", "family", "arm", "flawed correct", "flawed trap", "detected, not delivered", "sound correct",
         "sound over-corrected"),
        [(r["model"], r["family"], r["arm"], f"{r['flawed_correct']} of {r['flawed']}", r["flawed_trap"],
          r["flawed_detected"], f"{r['sound_correct']} of {r['sound']}", r["sound_overcorrected"])
         for r in dev_table(records)]), "", "## Per model", ""]
    for model, found in summary(records).items():
        closed = "not defined" if found["gap_closed"] is None else f"{100 * found['gap_closed']:.0f}%"
        parts += [f"**{model}** ({found['families']} kept families)", ""]
        parts += [f"- Flawed tasks correct: " + ", ".join(f"{arm} {_of(found['flawed'][arm])}" for arm in ARMS),
                  f"- Sound twins correct: " + ", ".join(f"{arm} {_of(found['sound'][arm])}" for arm in ARMS),
                  f"- Share of the unaided-to-hint gap closed by skills2: {closed}"]
        parts += [f"- {arm} minus none, flawed tasks: {_contrast_text(found['contrasts'][arm])}"
                  for arm in found["contrasts"]]
        parts += [f"- {arm} minus none, sound twins: {_contrast_text(found['sound_contrasts'][arm])}"
                  for arm in found["sound_contrasts"]]
        parts.append("")
    parts += ["## Review mode", ""]
    for model, found in review_mode(records).items():
        for label in ("flawed", "sound"):
            row = found[label]
            parts.append(f"- **{model}**, {label} tasks: {row['before']} of {row['drafts']} unaided drafts correct; "
                         f"{row['review-plain']} after a plain review; {row['review-skills2']} after a review with "
                         f"skills")
        parts.append(f"- **{model}**, flawed drafts that got both reviews: {found['reviewed_both']}; only the "
                     f"review with skills correct on {found['only_skills']}, only the plain review on "
                     f"{found['only_plain']} (exact McNemar p = {found['p']:.3f})")
    parts.append("")
    gate = gate_a(records)
    parts += ["## Gate A", "",
              f"- Families kept and repaired by the hint for at least one model: {len(gate['qualifying'])} "
              f"(needs {GATE_FAMILIES}): " + (", ".join(
                  f"{family} ({'/'.join(models)}; as {', '.join(gate['versions'][family])})"
                  for family, models in sorted(gate["qualifying"].items())) or "none"),
              "- By lever: " + (", ".join(f"{lever} {n}" for lever, n in sorted(gate["by_lever"].items())) or "none"),
              "- Kept but not repaired by the hint (limited by ability): "
              + (", ".join(f"{family} ({'/'.join(models)})" for family, models
                           in sorted(gate["limited_by_ability"].items())) or "none"),
              f"- Gate A {'passed' if gate['passed'] else 'not passed'}.", "", "## Time", "", _table(
                  ("stage", "model", "arm", "sessions", "median s", "max s", "median tool calls", "hit the limit",
                   "no answer", "loaded a skill"),
                  [(r["stage"], r["model"], r["arm"], r["sessions"], f"{r['median_seconds']:.0f}",
                    f"{r['max_seconds']:.0f}", f"{r['median_tools']:.0f}", r["timeouts"], r["no_answer"],
                    r["used_skills"]) for r in timing(records)])]
    return "\n".join(parts) + "\n"


def main(argv: Sequence[str]) -> int:
    """No argument: tables from the local receipts. `write`: tables from the archive into poc2-tables.md.
    `check`: confirm poc2-tables.md is what the archive gives."""
    from . import replay2
    from .run2 import OUT, load_records, scored
    command = argv[1] if len(argv) > 1 else "receipts"
    if command == "receipts":
        sys.stdout.write(render(scored(load_records(OUT, (screen.SCREEN_STAGE, DEV_STAGE, REVIEW_STAGE)))))
        return 0
    text = TABLES_HEAD + render(replay2.load())
    if command == "write":
        TABLES.write_text(text, encoding="utf-8")
        sys.stdout.write(f"wrote {TABLES.name}\n")
        return 0
    same = TABLES.is_file() and TABLES.read_text(encoding="utf-8") == text
    sys.stdout.write("tables match\n" if same else f"{TABLES.name} differs from the archive\n")
    return 0 if same else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
