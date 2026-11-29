"""Summarize matched development comparisons before opening a reserved holdout."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median

MODELS = ("terra", "sonnet")
TASKS = {
    "optimization": ("noisy-blackbox-optimization", "traffic-flux-inversion"),
    "claim": ("assay", "growth", "leakage"),
}
ARMS = ("draft", "ordinary", "existing", "refined")


def public_rows(out):
    result = []
    for track, cases in TASKS.items():
        for case in cases:
            for model in (*MODELS, "haiku") if track == "claim" else MODELS:
                for repetition in (1, 2, 3):
                    directory = out / case / model / str(repetition)
                    for arm in ARMS:
                        path = directory / (arm + ".json")
                        if not path.exists():
                            continue
                        data = json.loads(path.read_text())
                        session = data["session"]
                        grade = data.get("grade", {})
                        result.append(
                            dict(
                                track=track,
                                case=case,
                                model=model,
                                repetition=repetition,
                                arm=arm,
                                image=data["image"],
                                parent=data["parent_image"],
                                correct=grade.get("correct"),
                                grader_revision=data.get("grader_revision"),
                                grade_status=grade.get("status"),
                                endpoint_error=grade.get("evidence", {}).get("error"),
                                checks=grade.get("checks"),
                                metrics=grade.get("private_scientific_metrics"),
                                seconds=session["elapsed_seconds"],
                                calls=len(session["calls"]),
                                status=session["status"],
                                model_requested=session["model"],
                                model_reported=session["reported_model"],
                                prompt=data["prompt_sha256"],
                                skill=session["input_skill_sha256"],
                                reply_sha256=hashlib.sha256(
                                    session["reply"].encode()
                                ).hexdigest(),
                            )
                        )
    return result


def group_pairs(rows):
    groups = {}
    for row in rows:
        key = (row["case"], row["model"], row["repetition"])
        arms = groups.setdefault(key, {})
        if row["arm"] in arms:
            raise ValueError("duplicate assignment")
        arms[row["arm"]] = row
    for key, arms in groups.items():
        if "draft" not in arms:
            raise ValueError(f"missing draft for {key}")
        parent = arms["draft"]["image"]
        if any(row["parent"] != parent for arm, row in arms.items() if arm != "draft"):
            raise ValueError(f"review parent differs for {key}")
    return groups


def screen(rows, track, signatures):
    """A signature is an audited consequential draft failure, keyed by case/model/repetition."""
    primary = [r for r in rows if r["track"] == track and r["model"] in MODELS]
    groups = group_pairs(primary)
    cases = TASKS[track]
    complete = {
        k: a
        for k, a in groups.items()
        if all(arm in a and type(a[arm]["correct"]) is bool for arm in ARMS)
    }
    expected = len(cases) * len(MODELS) * 3
    recurring = {}
    for case in cases:
        counts = {
            model: Counter(
                signatures.get((case, model, rep))
                for rep in (1, 2, 3)
                if (case, model, rep) in complete
                and not complete[case, model, rep]["draft"]["correct"]
            )
            for model in MODELS
        }
        recurring[case] = sorted(
            k for k in counts["terra"] if k and all(counts[m][k] >= 2 for m in MODELS)
        )
    shared = Counter(k for values in recurring.values() for k in values)
    modes = {k for k, v in shared.items() if v >= 2}
    qualifying_tasks = {case for case in cases if modes.intersection(recurring[case])}
    scores = {}
    for arm in ("existing", "refined"):
        net = Counter()
        broken = 0
        for (case, model, rep), arms in complete.items():
            broken += arms["draft"]["correct"] and not arms[arm]["correct"]
            net[case] += int(arms[arm]["correct"]) - int(arms["ordinary"]["correct"])
        scores[arm] = dict(
            net=sum(net.values()),
            by_task=dict(net),
            broken=broken,
            eligible=len(complete) == expected
            and broken == 0
            and sum(net.values()) >= 2
            and sum(net[c] > 0 for c in qualifying_tasks) >= 2,
        )
    winner = max(
        (arm for arm, score in scores.items() if score["eligible"]),
        key=lambda a: (scores[a]["net"], a == "existing"),
        default=None,
    )
    return dict(
        expected=expected,
        complete=len(complete),
        recurring=recurring,
        candidates=scores,
        winner=winner,
    )


def describe(rows):
    by_model = {}
    for track in TASKS:
        for model in (*MODELS, "haiku"):
            subset = [r for r in rows if r["track"] == track and r["model"] == model]
            if not subset:
                continue
            groups = group_pairs(subset)
            matched = [
                a
                for a in groups.values()
                if all(arm in a and type(a[arm]["correct"]) is bool for arm in ARMS)
            ]
            by_model[track + "/" + model] = dict(
                matched=len(matched),
                arms={
                    arm: dict(
                        passes=sum(a[arm]["correct"] for a in matched),
                        median_seconds=median(a[arm]["seconds"] for a in matched)
                        if matched
                        else None,
                    )
                    for arm in ARMS
                },
            )
    return by_model


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("benchmark-runs/replication"))
    p.add_argument(
        "--audit",
        type=Path,
        help="JSON array of case, model, repetition, and reviewed failure signature",
    )
    p.add_argument("--export", type=Path)
    args = p.parse_args()
    rows = public_rows(args.out)
    audit = json.loads(args.audit.read_text()) if args.audit else []
    signatures = {
        (r["case"], r["model"], r["repetition"]): r["signature"] for r in audit
    }
    summary = {
        "matched": describe(rows),
        "screens": {track: screen(rows, track, signatures) for track in TASKS},
    }
    if args.export:
        args.export.write_text(
            json.dumps({"rows": rows, "audit": audit, **summary}, indent=2) + "\n"
        )
    print(json.dumps(summary, indent=2))
