"""Compare the frozen development revision with ordinary review on two reserved tasks."""

import argparse
import fcntl
import json
import os
import subprocess

from . import (
    challenge_controls,
    client,
    dispatch,
    frontier,
    remap_reviews,
    repair_trial,
    study,
)


MODELS = {
    "duan-thesis": ("sonnet", "terra"),
    "variable-star-vetting": ("terra", "sonnet"),
}
OUT = study.DEFAULT_OUT / "challenge-transfer"


def prepare(case, control):
    track = OUT / "frontier"
    track.mkdir(parents=True, exist_ok=True)
    with (track / "setup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        shared = study.DEFAULT_OUT / "frontier/admission.lock"
        local = track / "admission.lock"
        if not local.exists():
            os.link(shared, local)
        if not local.samefile(shared):
            raise ValueError(
                "Participant admission is not shared with the original study"
            )
        where = dispatch.choose_context([control], None, case["id"], task=case)
        scoped = frontier._scoped_receipt(case, where["context"])
        study.immutable(
            OUT / "frontier-controls" / scoped.relative_to(frontier.STATE), control
        )
        study.immutable(track / "execution-contexts" / (case["id"] + ".json"), where)
        study.immutable(
            track / "design.json",
            {
                "tasks": {
                    n: {"path": path, "tree": tree}
                    for n, (path, tree) in challenge_controls.TASKS.items()
                },
                "models": list(study.PRIMARY),
                "provider_models": {m: client.MODELS[m] for m in study.PRIMARY},
                "model_order": {n: list(ms) for n, ms in MODELS.items()},
                "effort": client.EFFORT,
                "repair_definition": "draft and ordinary both fail, skill passes",
                "skill_sha256": remap_reviews.CHALLENGE_HASH,
                "review_order": "ascending SHA-256 of challenge-transfer/task/model/arm",
                "target_additional_passes": 2,
                "target_distinct_tasks": 2,
            },
        )


def verify_arm(case, model, arm, control):
    rows = {}
    protocol = {"skill_sha256": remap_reviews.CHALLENGE_HASH}
    grades = repair_trial.assignment(
        OUT, case["id"], model, protocol, validated_rows=rows
    )
    if type(grades[arm].get("correct")) is not bool:
        raise ValueError("Unscored submission: " + grades[arm]["outcome"])
    row = rows[arm]
    expected = protocol["skill_sha256"] if arm == "repair" else None
    session = row["session"]
    # A draft has no intervention; ordinary review and skill review must match
    # the bytes actually staged for that arm.
    if "input_skill_sha256" not in session or session["input_skill_sha256"] != expected:
        raise ValueError("Unverified staged skill")
    parent = frontier.command(
        "docker",
        "--context",
        row["participant_context"],
        "image",
        "inspect",
        "-f",
        "{{.Parent}}",
        row["image"],
    ).stdout.strip()
    if parent != (
        control["environment_image"] if arm == "draft" else rows["draft"]["image"]
    ):
        raise ValueError("Submission did not start from its assigned image")
    if session.get("effort") != client.EFFORT:
        raise ValueError("Unexpected review effort")
    expected_binding = {
        "row_sha256": study.digest(study.encode(row)),
        "parent_image": parent,
        "verifier_image": control["tests_image"],
        "verifier_engine": control["verifier_engine"],
        "control_sha256": study.digest(study.encode(control)),
    }
    receipt = OUT / "verified" / f"{case['id']}.{model}.{arm}.json"
    if receipt.exists():
        if study.read(receipt) != {"binding": expected_binding, "grade": grades[arm]}:
            raise ValueError("Verified submission changed")
        return
    with frontier.temporary_container(
        case, row["image"], artifacts_only=True, context=row["participant_context"]
    ) as source:
        replay = frontier._evaluate(
            case,
            source,
            context=control["verifier_context"],
            image_id=control["tests_image"],
        )
    if any(
        replay.get(k) != row["score"].get(k)
        for k in ("status", "correct", "reward", "checks", "pytest_outcomes")
    ):
        raise ValueError("Pinned verifier disagrees with first grade")
    study.immutable(receipt, {"binding": expected_binding, "grade": grades[arm]})


def summary():
    design = study.read(OUT / "frontier/design.json")
    observations = []
    matched = []
    for name, models in design["model_order"].items():
        for model in models:
            projection = repair_trial.assignment(OUT, name, model, design)
            arms = {}
            for arm in ("draft", "ordinary", "repair"):
                receipt = OUT / "verified" / f"{name}.{model}.{arm}.json"
                if receipt.exists():
                    row = study.read(
                        study.row_path(
                            OUT, "frontier", "holdout", {"id": name}, model, arm
                        )
                    )
                    sealed = study.read(receipt)
                    if sealed["binding"]["row_sha256"] != study.digest(
                        study.encode(row)
                    ):
                        raise ValueError(
                            "Archived row differs from its verified receipt"
                        )
                    if sealed["grade"] != projection[arm]:
                        raise ValueError(
                            "Saved grade differs from the verified submission"
                        )
                    arms[arm] = sealed["grade"]
            observations.append({"task": name, "model": model, "arms": arms})
            if len(arms) == 3:
                if len({a["draft_sha256"] for a in arms.values()}) != 1:
                    raise ValueError("Review grades have different draft fingerprints")
                matched.append(
                    (
                        name,
                        model,
                        *(arms[a]["correct"] for a in ("draft", "ordinary", "repair")),
                    )
                )
    fixes = [(t, m) for t, m, d, o, s in matched if not d and not o and s]
    lost = [(t, m) for t, m, d, o, s in matched if o and not s]
    net = sum(int(s) - int(o) for _, _, _, o, s in matched)
    met = (
        net >= design["target_additional_passes"]
        and len({t for t, _ in fixes}) >= design["target_distinct_tasks"]
    )
    return {
        "design": design,
        "observations": observations,
        "complete": len(matched),
        "scheduled": len(observations),
        "skill_only_repairs": fixes,
        "ordinary_only_passes": lost,
        "broken_first_drafts": [(t, m) for t, m, d, o, s in matched if d and not s],
        "net_additional_passes": net,
        "target": ("met" if met else "missed")
        if len(matched) == len(observations)
        else "pending",
    }


def run_locked(name):
    case = challenge_controls.task(name)
    context = frontier._participant_context()
    verifier = os.environ.get("SCISKILLS_TBS_VERIFIER_CONTEXT") or context
    control = frontier._read_control(case)
    skill = study.skill_text("challenge-the-scientific-result")
    if study.digest(skill) != remap_reviews.CHALLENGE_HASH:
        raise ValueError("Frozen skill changed before transfer")
    if not challenge_controls.usable(case, control, context, verifier):
        raise ValueError(
            f"No qualified control for {name} on the selected Docker context"
        )
    prepare(case, control)
    errors = []
    for model in MODELS[name]:
        reviews = sorted(
            ("ordinary", "repair"),
            key=lambda a: study.digest(f"challenge-transfer/{name}/{model}/{a}"),
        )
        for arm in ("draft", *reviews):
            try:
                if study.read(frontier._scoped_receipt(case, context)) != control:
                    raise ValueError(
                        "Qualification changed after the task was assigned"
                    )
                path = study.row_path(OUT, "frontier", "holdout", case, model, arm)
                if path.exists() and study.read(path)["status"] != "submitted":
                    raise ValueError("Retained original unsuccessful attempt")
                study.run_one(
                    (OUT, "frontier", "holdout", case, model, arm, {"repair": skill})
                )
                verify_arm(case, model, arm, control)
            except (
                OSError,
                ValueError,
                RuntimeError,
                KeyError,
                subprocess.SubprocessError,
            ) as exc:
                errors.append(f"{name} {model} {arm}: {exc}")
                print(errors[-1], flush=True)
                if arm == "draft":
                    break
    if errors:
        raise SystemExit("\n".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=[*MODELS, "summary"])
    name = parser.parse_args().name
    if name == "summary":
        print(json.dumps(summary(), indent=2))
        raise SystemExit(0)
    OUT.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (OUT / (name + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run_locked(name)
