"""Summarize a qualifying held-out comparison with task-clustered uncertainty."""

import json
from pathlib import Path
import random
from statistics import median

ARMS = ("draft", "ordinary", "extended", "skill")


def results(root):
    design = json.loads((root / "design.json").read_text())
    rows = []
    for path in sorted(root.glob("*/*/*/grades.json")):
        grades = json.loads(path.read_text())
        if any(type(grades[a].get("correct")) is not bool for a in ARMS):
            continue
        case, model, rep = path.relative_to(root).parts[:3]
        times, calls = {}, {}
        for arm in ARMS:
            names = (
                [arm + "-first-pass", arm] if arm in ("extended", "skill") else [arm]
            )
            sessions = [
                json.loads((path.parent / (name + ".json")).read_text())["session"]
                for name in names
            ]
            times[arm] = sum(s["elapsed_seconds"] for s in sessions)
            calls[arm] = sum(len(s["calls"]) for s in sessions)
        rows.append(
            dict(
                case=case,
                model=model,
                rep=int(rep),
                correct={a: grades[a]["correct"] for a in ARMS},
                seconds=times,
                calls=calls,
            )
        )
    comparisons = {}
    for model in [*design["models"], "pooled"]:
        pairs = [r for r in rows if model == "pooled" or r["model"] == model]
        if not pairs:
            continue
        summary = {
            "n": len(pairs),
            "repaired_wrong_drafts": {
                a: sum(not r["correct"]["draft"] and r["correct"][a] for r in pairs)
                for a in ARMS[1:]
            },
            "passes": {a: sum(r["correct"][a] for r in pairs) for a in ARMS},
            "median_seconds": {a: median(r["seconds"][a] for r in pairs) for a in ARMS},
            "calls": {a: sum(r["calls"][a] for r in pairs) for a in ARMS},
            "broken_correct_drafts": sum(
                r["correct"]["draft"] and not r["correct"]["skill"] for r in pairs
            ),
        }
        for control in ("ordinary", "extended"):
            diffs = {}
            for r in pairs:
                diffs.setdefault(r["case"], []).append(
                    int(r["correct"]["skill"]) - int(r["correct"][control])
                )
            means = [sum(v) / len(v) for v in diffs.values()]
            rng = random.Random(143)
            draws = sorted(
                sum(rng.choices(means, k=len(means))) / len(means) for _ in range(5000)
            )
            summary[control] = dict(
                net=sum(map(sum, diffs.values())),
                improved_tasks=sum(sum(x) > 0 for x in diffs.values()),
                skill_only=sum(
                    r["correct"]["skill"] and not r["correct"][control] for r in pairs
                ),
                control_only=sum(
                    r["correct"][control] and not r["correct"]["skill"] for r in pairs
                ),
                task_balanced_difference=sum(means) / len(means),
                task_bootstrap_95=[draws[124], draws[4874]] if len(means) > 1 else None,
            )
        comparisons[model] = summary
    reserved = json.loads(Path(__file__).with_name("reservations.json").read_text())
    qualifications = {}
    for entry in reserved["tracks"][design["track"]]:
        case = entry["id"]
        path = root / case / "control.json"
        receipt = json.loads(path.read_text()) if path.exists() else {}
        observed = {(r["model"], r["rep"]) for r in rows if r["case"] == case}
        qualifications[case] = {
            "ready": receipt.get("ready"),
            "status": receipt.get("status"),
            "missing": [
                (m, n)
                for m in design["models"]
                for n in (1, 2)
                if (m, n) not in observed
            ],
        }
    complete = len(rows) == 32
    meets_target = complete and all(
        comparisons["pooled"][c]["net"] >= 2
        and comparisons["pooled"][c]["improved_tasks"] >= 2
        for c in ("ordinary", "extended")
    )
    return {
        "expected": 32,
        "qualifications": qualifications,
        "complete": len(rows),
        "met_target": meets_target,
        "comparisons": comparisons,
        "rows": rows,
    }


if __name__ == "__main__":
    print(json.dumps(results(Path("benchmark-runs/replication/holdout")), indent=2))
