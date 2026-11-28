"""Count changed variable-star decisions in a fresh copy of the official verifier."""

import json
import os
import runpy
import subprocess
import sys


ARMS = ("draft", "ordinary", "repair")


def count():
    upstream = runpy.run_path("/tests/test_outputs.py")
    truth = upstream["_load_ground_truth_csv"](upstream["GROUND_TRUTH_PATH"])
    results = {}
    correct_by_arm = {}
    for arm in ARMS:
        rows = upstream["_load_csv"](
            f"/tmp/{arm}.csv", "submitted", upstream["OUTPUT_COLUMNS"]
        )
        if (
            rows.keys() != truth.keys()
            or rows.keys() != upstream["EXPECTED_TARGET_NAMES"]
        ):
            raise ValueError("Expected one result for each target")
        correct = {
            k for k in rows if rows[k]["classification"] == truth[k]["classification"]
        }
        if arm == "draft":
            original, initially_correct = rows, correct
        correct_by_arm[arm] = correct
        changed_wrong = sum(
            k not in initially_correct
            and k not in correct
            and original[k]["classification"] != row["classification"]
            for k, row in rows.items()
        )
        periods = 0
        for k in rows:
            try:
                upstream["test_periods_are_within_two_percent"](
                    {k: rows[k]}, {k: truth[k]}
                )
            except AssertionError:
                continue
            periods += 1
        results[arm] = {
            "correct_classes": len(correct),
            "correct_periods": periods,
            "corrected": len(correct - initially_correct),
            "broken": len(initially_correct - correct),
            "changed_between_wrong_classes": changed_wrong,
        }
    results["paired_classes"] = {
        "skill_only_correct": len(
            correct_by_arm["repair"] - correct_by_arm["ordinary"]
        ),
        "ordinary_only_correct": len(
            correct_by_arm["ordinary"] - correct_by_arm["repair"]
        ),
        "both_correct": len(correct_by_arm["ordinary"] & correct_by_arm["repair"]),
        "both_wrong": len(
            truth.keys() - (correct_by_arm["ordinary"] | correct_by_arm["repair"])
        ),
    }
    return results


def replay(model):
    from . import challenge_controls, challenge_transfer, frontier, study

    case = challenge_controls.task("variable-star-vetting")
    out = challenge_transfer.OUT
    rows = {
        a: study.read(study.row_path(out, "frontier", "holdout", case, model, a))
        for a in ARMS
    }
    context = rows["draft"]["participant_context"]
    os.environ["DOCKER_CONTEXT"] = context
    active = frontier._read_control(case)
    verifier = active["verifier_context"]
    if not challenge_controls.usable(case, active, context, verifier):
        raise ValueError("Original variable-star control is unavailable")
    for arm, row in rows.items():
        seal = study.read(out / "verified" / f"{case['id']}.{model}.{arm}.json")[
            "binding"
        ]
        if seal["row_sha256"] != study.digest(study.encode(row)) or seal[
            "control_sha256"
        ] != study.digest(study.encode(active)):
            raise ValueError(
                "Snapshot differs from its independently verified submission"
            )
    with frontier.temporary_container(
        case, verifier=True, context=verifier, image_id=active["tests_image"]
    ) as dst:
        path = "/root/results/output.csv"
        for arm, row in rows.items():
            with frontier.temporary_container(
                case, row["image"], context=context, artifacts_only=True
            ) as src:
                if not frontier._transfer(src, dst, path, context=verifier):
                    raise ValueError("The expected CSV is missing")
            frontier._root_exec(dst, "mv", path, f"/tmp/{arm}.csv", context=verifier)
        location = "/tmp/aggregate.py"
        subprocess.run(
            ["docker", "--context", verifier, "cp", __file__, f"{dst}:{location}"],
            check=True,
        )
        return json.loads(
            frontier._root_exec(
                dst, "python3", location, "count", context=verifier
            ).stdout
        )


if __name__ == "__main__":
    arg = sys.argv[1]
    if arg not in ("count", "terra", "sonnet"):
        raise SystemExit("Expected terra or sonnet")
    print(json.dumps(count() if arg == "count" else replay(arg), indent=2))
