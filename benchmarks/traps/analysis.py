"""Full-run analysis: paired contrasts per model, the claim rule, review mode and costs.

    python3 -m benchmarks.traps.analysis               # from the published archive
    python3 -m benchmarks.traps.analysis receipts      # from benchmark-runs/traps

The rules applied here are fixed in protocol-full.md, written before the first full-run session.
"""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from statistics import median
import sys

from . import families, stats

STAGES = ("full", "full-review")
FINAL = ("completed", "timeout")
MODELS = ("haiku", "sonnet", "terra")
ARMS = ("none", "placebo", "skills", "skills2")
REVIEW_ARMS = ("review-plain", "review-skills2")
LABELS = {"none": "No skills", "placebo": "Placebo", "skills": "Shipped skills", "skills2": "Revised skills",
          "review-plain": "Plain review", "review-skills2": "Review with revised skills"}
CONTRASTS = (("skills2", "none"), ("skills", "none"), ("placebo", "none"), ("skills2", "placebo"),
             ("skills", "placebo"), ("skills2", "skills"))
SCOPES = {"heldout": "Held-out families", "fresh": "Fresh instances of development families", "all": "All families"}
MIN_DIFFERENCE = 15.0   # points, held-out trap tasks
MAX_CLEAN_LOSS = 5.0    # points, all clean tasks
ANSWER_CHARS = 160      # of an answer shown in the list of answers graded other


def outcome(record: Mapping) -> str:
    return record["outcome"] if "outcome" in record else record["grade"]["outcome"]


def usable(records: Sequence[Mapping]) -> list[Mapping]:
    return [r for r in records if r["status"] in FINAL and r["stage"] in STAGES]


def halves(heldout: Sequence[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The two halves named in the claim rule: alternate families in alphabetical order."""
    names = sorted(heldout)
    return tuple(names[0::2]), tuple(names[1::2])


def select(records: Sequence[Mapping], model: str, *, scope: str, kind: str, heldout: Sequence[str],
           only: Sequence[str] | None = None) -> list[Mapping]:
    """Scored full-run records of one model, by family set (heldout, fresh, all) and task kind (trap, clean)."""
    def wanted(r: Mapping) -> bool:
        held = r["family"] in heldout
        return (r["model"] == model and r["has_trap"] == (kind == "trap")
                and (scope == "all" or held == (scope == "heldout")) and (only is None or r["family"] in only))
    return [r for r in usable(records) if wanted(r)]


def correct_of(rows: Sequence[Mapping]) -> str:
    return f"{sum(outcome(r) == 'correct' for r in rows)} of {len(rows)}"


def contrast(records: Sequence[Mapping], model: str, arm: str, base: str, *, scope: str, kind: str,
             heldout: Sequence[str], only: Sequence[str] | None = None) -> dict:
    """One arm against another on the same tasks: counts, difference in points, interval and exact p."""
    rows = [r for r in select(records, model, scope=scope, kind=kind, heldout=heldout, only=only)
            if r["stage"] == "full"]  # review sessions are never part of an arm
    seen: dict[str, dict[str, Mapping]] = defaultdict(dict)
    for r in rows:
        if r["condition"] in (arm, base):
            seen[r["task_id"]][r["condition"]] = r
    paired = {task: both for task, both in seen.items() if len(both) == 2}
    by_family: dict[str, list[stats.Pair]] = defaultdict(list)
    for both in paired.values():
        by_family[both[arm]["family"]].append((outcome(both[arm]) == "correct", outcome(both[base]) == "correct"))
    pairs = [pair for family in sorted(by_family) for pair in by_family[family]]
    counts = Counter(pairs)
    return {"pairs": len(pairs), "unpaired": len(seen) - len(paired), "both": counts[(True, True)],
            "only_arm": counts[(True, False)], "only_base": counts[(False, True)], "neither": counts[(False, False)],
            "arm_correct": sum(a for a, _ in pairs), "base_correct": sum(b for _, b in pairs),
            "difference": stats.difference(pairs) if pairs else None,
            "interval": stats.bootstrap(by_family) if pairs else None,
            "p": stats.mcnemar(counts[(True, False)], counts[(False, True)])}


def claim(records: Sequence[Mapping], model: str, *, heldout: Sequence[str]) -> dict:
    """Apply the registered claim rule to one model."""
    if len(heldout) < 2 or len(heldout) % 2:
        raise ValueError(f"the claim rule needs an even number of held-out families, got {len(heldout)}")
    def held(arm: str, base: str, only: Sequence[str] | None = None) -> dict:
        return contrast(records, model, arm, base, scope="heldout", kind="trap", heldout=heldout, only=only)
    main, clean = held("skills2", "none"), contrast(records, model, "skills2", "none", scope="all", kind="clean",
                                                    heldout=heldout)
    parts = tuple(held("skills2", "none", only=half)["difference"] for half in halves(heldout))
    rules = {"difference": main["difference"] is not None and main["difference"] >= MIN_DIFFERENCE,
             "interval": main["interval"] is not None and main["interval"][0] > 0,
             "halves": all(part is not None and part > 0 for part in parts),
             "clean": clean["difference"] is not None and clean["difference"] >= -MAX_CLEAN_LOSS}
    placebo = held("skills2", "placebo")
    beyond = None if not placebo["pairs"] else (placebo["interval"] is not None and placebo["interval"][0] > 0)
    return {"difference": main["difference"], "interval": main["interval"], "p": main["p"], "halves": parts,
            "clean_difference": clean["difference"], "rules": rules, "improvement": all(rules.values()),
            "placebo_difference": placebo["difference"], "placebo_interval": placebo["interval"],
            "beyond_placebo": beyond}


def draft_path(record: Mapping) -> str:
    return f"{record['stage']}/{record['task_id']}/{record['model']}/{record['condition']}/r{record['rep']}"


def review(records: Sequence[Mapping], model: str, *, kind: str, scope: str = "all",
           heldout: Sequence[str] = ()) -> dict:
    """Review mode on this model's baseline drafts: repairs, drafts kept, and the answer a user ends up with."""
    rows = select(records, model, scope=scope, kind=kind, heldout=heldout)
    drafts = [r for r in rows if r["stage"] == "full" and r["condition"] == "none"]
    after: dict[str, dict[str, Mapping]] = defaultdict(dict)
    for r in rows:
        if r["stage"] == "full-review" and r["condition"] in REVIEW_ARMS:
            after[r["parent"]][r["condition"]] = r
    reviewed = [d for d in drafts if len(after[draft_path(d)]) == len(REVIEW_ARMS)]
    missed = [d for d in reviewed if outcome(d) != "correct"]
    right = [d for d in reviewed if outcome(d) == "correct"]

    def good(group: Sequence[Mapping], arm: str) -> int:
        return sum(outcome(after[draft_path(d)][arm]) == "correct" for d in group)

    final = {arm: sum(outcome(after[draft_path(d)].get(arm, d)) == "correct" for d in drafts) for arm in REVIEW_ARMS}
    plain, revised = REVIEW_ARMS
    flips = Counter((outcome(after[draft_path(d)][revised]) == "correct",
                     outcome(after[draft_path(d)][plain]) == "correct") for d in reviewed)
    return {"drafts": len(drafts), "reviewed": len(reviewed), "missed_drafts": len(missed),
            "repaired": {arm: good(missed, arm) for arm in REVIEW_ARMS}, "right_drafts": len(right),
            "kept": {arm: good(right, arm) for arm in REVIEW_ARMS},
            "after": {"none": sum(outcome(d) == "correct" for d in drafts), **final},
            "p": stats.mcnemar(flips[(True, False)], flips[(False, True)])}


def signed(value: float | None) -> str:
    return "-" if value is None else f"{value:+.1f}"


def span(interval: tuple[float, float] | None) -> str:
    return "-" if interval is None else f"{interval[0]:+.1f} to {interval[1]:+.1f}"


def pvalue(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def present(records: Sequence[Mapping]) -> list[str]:
    seen = {r["model"] for r in usable(records)}
    return [model for model in MODELS if model in seen]


def arms_of(records: Sequence[Mapping], model: str) -> list[str]:
    seen = {r["condition"] for r in usable(records) if r["model"] == model}
    return [arm for arm in ARMS if arm in seen]


def planned(expected: Sequence[str], heldout: Sequence[str], *, scope: str, kind: str) -> int:
    """How many of the registered task ids (family-variant-sSEED) fall in a family set and task kind."""
    def wanted(task_id: str) -> bool:
        family, variant, _ = task_id.rsplit("-", 2)
        return ((variant != "clean") == (kind == "trap")
                and (scope == "all" or (family in heldout) == (scope == "heldout")))
    return sum(wanted(task_id) for task_id in expected)


def primary_table(records: Sequence[Mapping], heldout: Sequence[str], expected: Sequence[str]) -> list[str]:
    lines = ["| Model | Held-out trap tasks | No skills | Revised skills | Difference (points) | 95% interval | "
             "Exact p | Better, worse | Tasks left out |", "|---|---:|---|---|---:|---|---:|---|---:|"]
    for model in present(records):
        c = contrast(records, model, "skills2", "none", scope="heldout", kind="trap", heldout=heldout)
        left = planned(expected, heldout, scope="heldout", kind="trap") - c["pairs"] if expected else c["unpaired"]
        lines.append(f"| {model} | {c['pairs']} | {c['base_correct']} of {c['pairs']} | {c['arm_correct']} of "
                     f"{c['pairs']} | {signed(c['difference'])} | {span(c['interval'])} | {pvalue(c['p'])} | "
                     f"{c['only_arm']}, {c['only_base']} | {left} |")
    return lines


def completeness_table(records: Sequence[Mapping], expected: Sequence[str]) -> list[str]:
    """Scored sessions per model and arm against the registered task list."""
    lines = ["| Model | Arm | Sessions scored | Registered tasks | Not scored |", "|---|---|---:|---:|---:|"]
    rows = [r for r in usable(records) if r["stage"] == "full"]
    for model in present(records):
        for arm in arms_of(records, model):
            done = len({r["task_id"] for r in rows if r["model"] == model and r["condition"] == arm})
            lines.append(f"| {model} | {LABELS[arm]} | {done} | {len(expected)} | {len(expected) - done} |")
    return lines


def claim_table(records: Sequence[Mapping], heldout: Sequence[str]) -> list[str]:
    lines = ["| Model | At least 15 points | Interval above zero | Both halves positive | Clean tasks within 5 points "
             "| Improvement claimed | Beyond placebo |", "|---|---|---|---|---|---|---|"]
    word = {True: "yes", False: "no", None: "not tested"}
    for model in present(records):
        v = claim(records, model, heldout=heldout)
        rules = v["rules"]
        lines.append(f"| {model} | {word[rules['difference']]} ({signed(v['difference'])}) | "
                     f"{word[rules['interval']]} ({span(v['interval'])}) | {word[rules['halves']]} "
                     f"({', '.join(signed(h) for h in v['halves'])}) | {word[rules['clean']]} "
                     f"({signed(v['clean_difference'])}) | **{word[v['improvement']]}** | "
                     f"{word[v['beyond_placebo']]} ({signed(v['placebo_difference'])}, "
                     f"{span(v['placebo_interval'])}) |")
    return lines


def contrast_table(records: Sequence[Mapping], heldout: Sequence[str], kind: str) -> list[str]:
    lines = ["| Model | Families | Comparison | Tasks | First arm | Second arm | Difference | 95% interval | Exact p "
             "| In one arm only |", "|---|---|---|---:|---|---|---:|---|---:|---:|"]
    for model in present(records):
        have = arms_of(records, model)
        for scope, label in SCOPES.items():
            for arm, base in CONTRASTS:
                if arm not in have or base not in have:
                    continue
                c = contrast(records, model, arm, base, scope=scope, kind=kind, heldout=heldout)
                lines.append(f"| {model} | {label} | {LABELS[arm]} vs {LABELS[base].lower()} | {c['pairs']} | "
                             f"{c['arm_correct']} of {c['pairs']} | {c['base_correct']} of {c['pairs']} | "
                             f"{signed(c['difference'])} | {span(c['interval'])} | {pvalue(c['p'])} | "
                             f"{c['unpaired']} |")
    return lines


def outcome_table(records: Sequence[Mapping], heldout: Sequence[str]) -> list[str]:
    lines = ["| Model | Families | Tasks | Arm | Runs | Correct | Trap value | Other | No answer |",
             "|---|---|---|---|---:|---:|---:|---:|---:|"]
    for model in present(records):
        for scope in ("heldout", "fresh"):
            for kind in ("trap", "clean"):
                rows = [r for r in select(records, model, scope=scope, kind=kind, heldout=heldout)
                        if r["stage"] == "full"]
                for arm in arms_of(records, model):
                    t = Counter(outcome(r) for r in rows if r["condition"] == arm)
                    lines.append(f"| {model} | {SCOPES[scope]} | {kind} | {LABELS[arm]} | {sum(t.values())} | "
                                 f"{t['correct']} | {t['trap']} | {t['other']} | {t['missing']} |")
    return lines


def split_table(records: Sequence[Mapping], heldout: Sequence[str], field: str) -> list[str]:
    """Trap tasks correct per arm, split by a record field (mode, variant or family)."""
    lines = ["| Model | " + field.capitalize() + " | Families | " + " | ".join(LABELS[a] for a in ARMS) + " |",
             "|---|---|---|" + "---|" * len(ARMS)]
    for model in present(records):
        rows = [r for r in select(records, model, scope="all", kind="trap", heldout=heldout) if r["stage"] == "full"]
        for value in sorted({r[field] for r in rows}):
            group = [r for r in rows if r[field] == value]
            held = {r["family"] in heldout for r in group}
            where = "held-out" if held == {True} else "development" if held == {False} else "both"
            cells = [correct_of([r for r in group if r["condition"] == arm]) if any(
                r["condition"] == arm for r in group) else "-" for arm in ARMS]
            lines.append(f"| {model} | {value} | {where} | " + " | ".join(cells) + " |")
    return lines


def review_table(records: Sequence[Mapping], heldout: Sequence[str]) -> list[str]:
    plain, revised = REVIEW_ARMS
    lines = ["| Model | Tasks | Drafts | Correct before review | After plain review | After review with revised skills "
             "| Missed drafts repaired: plain, revised | Right drafts kept: plain, revised | Exact p |",
             "|---|---|---:|---:|---:|---:|---|---|---:|"]
    for model in present(records):
        for kind in ("trap", "clean"):
            got = review(records, model, kind=kind, heldout=heldout)
            if not got["reviewed"]:
                continue
            lines.append(f"| {model} | {kind} | {got['drafts']} | {got['after']['none']} | {got['after'][plain]} | "
                         f"{got['after'][revised]} | {got['repaired'][plain]}, {got['repaired'][revised]} of "
                         f"{got['missed_drafts']} | {got['kept'][plain]}, {got['kept'][revised]} of "
                         f"{got['right_drafts']} | {pvalue(got['p'])} |")
    return lines


def cost_table(records: Sequence[Mapping]) -> list[str]:
    lines = ["| Model | Arm | Sessions | Median seconds | Reached the time limit | No answer | Loaded any skill | "
             "Router only | Median skills loaded |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    rows = usable(records)
    for model in present(records):
        for arm in ARMS + REVIEW_ARMS:
            group = [r for r in rows if r["model"] == model and r["condition"] == arm]
            if not group:
                continue
            loaded = [r["skills_loaded"] for r in group]
            lines.append(f"| {model} | {LABELS[arm]} | {len(group)} | {median(r['seconds'] for r in group):.0f} | "
                         f"{sum(r['status'] == 'timeout' for r in group)} | "
                         f"{sum(outcome(r) == 'missing' for r in group)} | {sum(bool(s) for s in loaded)} | "
                         f"{sum(s == ['sciskills-start-here'] for s in loaded)} | "
                         f"{median(len(s) for s in loaded):.0f} |")
    return lines


def other_table(records: Sequence[Mapping]) -> list[str]:
    """Every answer that was neither the keyed value nor the trap value, so strict keys can be judged by eye."""
    lines = ["| Model | Task | Arm | Answer left |", "|---|---|---|---|"]
    rows = sorted((r for r in usable(records) if outcome(r) == "other"),
                  key=lambda r: (r["model"], r["task_id"], r["stage"], r["condition"]))
    for r in rows:
        answer = " ".join((r.get("answer_text") or "").split())[:ANSWER_CHARS]
        lines.append(f"| {r['model']} | {r['task_id']} | {LABELS[r['condition']]} | `{answer}` |")
    return lines


def render(records: Sequence[Mapping], *, heldout: Sequence[str] = families.HELDOUT,
           expected: Sequence[str] = ()) -> str:
    """Every registered table. `expected` is the registered task list; without it, completeness is not shown."""
    rows = usable(records)
    counts = Counter(r["model"] for r in rows)
    parts = [f"# Trap tasks, full run: {len(rows)} graded sessions",
             "", ", ".join(f"{model} {counts[model]}" for model in present(records)) + ".",
             "", "## Primary result", "", "Revised skills against no skills on trap tasks of the held-out families, "
             "paired by task.", "", *primary_table(records, heldout, expected),
             "", "## Claim rule", "", *claim_table(records, heldout),
             "", "## Every comparison, trap tasks", "", *contrast_table(records, heldout, "trap"),
             "", "## Every comparison, clean tasks", "", *contrast_table(records, heldout, "clean"),
             "", "## Outcomes by arm", "", *outcome_table(records, heldout),
             "", "## Trap tasks by request style", "", *split_table(records, heldout, "mode"),
             "", "## Trap tasks by where the clue is", "", *split_table(records, heldout, "variant"),
             "", "## Trap tasks by family", "", *split_table(records, heldout, "family"),
             "", "## Review mode", "", *review_table(records, heldout),
             "", "## Time and skill loading", "", *cost_table(records),
             "", "## Answers graded other", "", *other_table(records), ""]
    if expected:
        parts += ["## Sessions scored against the registered task list", "", *completeness_table(records, expected), ""]
    return "\n".join(parts)


def main(argv: Sequence[str]) -> int:
    from . import replay, reservation, run  # imported here: the tables need none of the runner's dependencies
    records = run.load_records(run.OUT, STAGES) if argv[1:] == ["receipts"] else replay.load(replay.FULL_ARCHIVE)
    expected = sorted(reservation.load().get("tasks", {}).get("tasks", {}))
    sys.stdout.write(render(records, expected=expected) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
