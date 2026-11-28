"""Replay blinded development reviews on the original scientific submissions."""

import argparse
import fcntl
import os
import subprocess

from . import client, frontier, repair_trial, report, study


TASK = "masked-spherical-remap"
CONTEXT = "desktop-linux"
REMAP_VERIFIER = (
    "sha256:b5e4edf4ec2ec167a9309e32d8b206e5b9f24d6d6b9baa4f8b720caca5838750"
)
CHALLENGE_HASH = "7619c9353d9077a755170179c5924772a0cc7b51a6b56e3ccdfac1089d349262"
LAKE_DRAFTS = {
    "terra": "13c04b8a0d7aca35e7fa86c4c97e26e9a82240166d50430c0944c4b0923ed0cd",
    "sonnet": "a0843d8175c86192790e85c8d3262356f8594805e99b81e16982b50b6825fc91",
}
LAKE_VERIFIER = (
    "sha256:350b17ad21dc8cd49c2158b7dd800941eb263797bc33aff269d4796c22f68300"
)
DRAFTS = {
    "terra": "f27bf66d29a6e4e87e806cceb1a492d7bee8e237b795aef06368e32c8c934810",
    "sonnet": "1032c3c0ba1c2e50bfc23528d77def41c1bfebec391889e60ff6ee024dd6c2c6",
}
ORDER = (
    ("terra", "ordinary"),
    ("sonnet", "general"),
    ("terra", "general"),
    ("sonnet", "ordinary"),
)


def verify(out, task, model, arm, skill_hash, control):
    """Bind each submitted review to its input and replay its grade in the pinned verifier."""
    row = study.read(study.row_path(out, "frontier", "dev", task, model, arm))
    draft = study.read(study.row_path(out, "frontier", "dev", task, model, "draft"))
    session = row["session"]
    auth = session["subscription"]["auth"]
    if not (
        row["status"] == "submitted"
        and (row["task"], row["model"], row["arm"], row["phase"], row["track"])
        == (task["id"], model, arm, "dev", "frontier")
        and row["participant_engine"] == control["participant_engine"]
        and row["participant_context"] == CONTEXT
        and row["parent"] == study.draft_identity(draft)
        and row["parent_scheme"] == "participant-v1"
        and session["model"] == client.MODELS[model]
        and session.get("reported_model") in (None, client.MODELS[model])
        and session["input_skill_sha256"] == (skill_hash if arm == "general" else None)
        and session["review_context_sha256"]
        == {
            "PRIOR_WORK.json": study.digest(study.encode(draft["session"]["calls"])),
            "PRIOR_REPLY.txt": study.digest(draft["session"]["reply"]),
        }
        and auth["codex"] == "ChatGPT"
        and auth["codex_included_usage_available"] is True
        and auth["claude_api_provider"] == "firstParty"
        and auth["claude_extra_usage"] is False
    ):
        raise ValueError(f"Unverified {model} {arm} review")
    if session.get("client_deadline_reached") and (
        not session.get("cutoff_image") or row["image"] != session["cutoff_image"]
    ):
        raise ValueError("Review image differs from the deadline snapshot")
    parent = frontier.command(
        "docker",
        "--context",
        CONTEXT,
        "image",
        "inspect",
        "-f",
        "{{.Parent}}",
        row["image"],
    ).stdout.strip()
    if parent != draft["image"] or not frontier.live_control(task, control):
        raise ValueError("Review image or original control identity changed")
    binding = {
        "row_sha256": study.digest(study.encode(row)),
        "verifier_image": control["tests_image"],
        "verifier_engine": control["verifier_engine"],
    }
    receipt = out / "verified" / f"{model}.{arm}.json"
    if receipt.exists():
        if study.read(receipt)["binding"] != binding:
            raise ValueError(
                "Original review or verifier no longer matches the saved grade"
            )
        return
    with frontier.temporary_container(
        task, row["image"], artifacts_only=True, context=CONTEXT
    ) as src:
        score = frontier._evaluate(
            task,
            src,
            context=control["verifier_context"],
            image_id=control["tests_image"],
        )
    if (
        score.get("status") not in ("graded", "missing_artifact")
        or type(score.get("correct")) is not bool
        or not report.number(score.get("reward"))
        or not 0 <= score["reward"] <= 1
        or score["correct"] != (score["reward"] == 1)
        or (score["status"] == "missing_artifact" and score["reward"] != 0)
    ):
        raise RuntimeError(f"Pinned verifier returned {score.get('status')}")
    fields = ("status", "correct", "reward", "checks")
    if any(score.get(k) != (row.get("score") or {}).get(k) for k in fields):
        raise ValueError("Independent grade differs from original review grade")
    study.immutable(
        receipt,
        {"binding": binding, "score": {k: score[k] for k in fields if k in score}},
    )


def run_panel(task_id, directory, drafts, order, verifier, skill, skill_hash):
    if study.digest(skill) != skill_hash:
        raise ValueError("Development skill differs from its frozen text")
    os.environ["DOCKER_CONTEXT"] = CONTEXT
    source = study.DEFAULT_OUT
    out = source / directory
    out.mkdir(mode=0o700, exist_ok=True)
    with (out / "study.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        task = next(c for c in frontier.tasks("dev") if c["id"] == task_id)
        control = study.read(frontier._scoped_receipt(task, CONTEXT))
        if (
            control["tests_image"] != verifier
            or not frontier.ready(task)
            or not frontier.live_control(task, control)
        ):
            raise RuntimeError("Original development controls must qualify")
        for model, fingerprint in drafts.items():
            path = study.row_path(source, "frontier", "dev", task, model, "draft")
            draft = study.read(path)
            parent = frontier.command(
                "docker",
                "--context",
                CONTEXT,
                "image",
                "inspect",
                "-f",
                "{{.Id}} {{.Parent}}",
                draft["image"],
            ).stdout.strip()
            if (
                study.draft_identity(draft) != fingerprint
                or parent != f"{draft['image']} {control['environment_image']}"
            ):
                raise ValueError(f"The original {model} development draft is required")
            study.immutable(
                study.row_path(out, "frontier", "dev", task, model, "draft"), draft
            )

        study.immutable(
            out / "design.json",
            {
                "task": task_id,
                "phase": "dev",
                "drafts": drafts,
                "order": [list(pair) for pair in order],
                "ordinary_skill": None,
                "general_skill": skill_hash,
                "task_prompt_sha256": study.digest(task["prompt"]),
                "verifier_image": control["tests_image"],
                "control_sha256": study.digest(study.encode(control)),
                "agent_timeout_sec": task["agent_timeout_sec"],
            },
        )
        shared = source / "frontier/admission.lock"
        admission = out / "frontier/admission.lock"
        shared.touch(exist_ok=True)
        if not admission.exists():
            os.link(shared, admission)
        if not admission.samefile(shared):
            raise RuntimeError(
                "Supplemental and primary runs must share engine admission"
            )

        incomplete = []
        for model, arm in order:
            row = study.row_path(out, "frontier", "dev", task, model, arm)
            try:
                if row.is_file() and study.read(row)["status"] != "submitted":
                    raise RuntimeError("retained original unsuccessful attempt")
                study.run_one(
                    (out, "frontier", "dev", task, model, arm, {"general": skill})
                )
                verify(out, task, model, arm, skill_hash, control)
            except (
                OSError,
                RuntimeError,
                ValueError,
                KeyError,
                subprocess.SubprocessError,
            ) as exc:
                incomplete.append(f"{model} {arm}: {exc}")
                print(incomplete[-1], flush=True)
        if incomplete:
            raise SystemExit("\n".join(incomplete))


def run(challenge=None):
    os.environ["DOCKER_CONTEXT"] = CONTEXT
    if challenge is None:
        protocol, skill, _ = repair_trial.validate_protocol(study.DEFAULT_OUT)
        return run_panel(
            TASK,
            "remap-development-reviews",
            DRAFTS,
            ORDER,
            REMAP_VERIFIER,
            skill,
            protocol["skill_sha256"],
        )
    skill = study.skill_text("challenge-the-scientific-result")
    if challenge == "lake":
        return run_panel(
            "mendota-ice-phenology",
            "challenge-lake-development",
            LAKE_DRAFTS,
            ORDER,
            LAKE_VERIFIER,
            skill,
            CHALLENGE_HASH,
        )
    if challenge != "remap":
        raise ValueError("Unknown development task")
    # Both ordinary arms have already reviewed the identical original drafts.
    old = study.DEFAULT_OUT / "remap-development-reviews"
    task = next(t for t in frontier.tasks("dev") if t["id"] == TASK)
    control = study.read(frontier._scoped_receipt(task, CONTEXT))
    published = study.read(study.HERE / "results/remap-development.json")
    if (
        control["tests_image"] != REMAP_VERIFIER
        or published["verifier_image"] != REMAP_VERIFIER
    ):
        raise ValueError("The published ordinary verifier is required")
    for model, fingerprint in DRAFTS.items():
        draft = study.read(study.row_path(old, "frontier", "dev", task, model, "draft"))
        if study.draft_identity(draft) != fingerprint:
            raise ValueError("Ordinary review used a different starting draft")
        row = study.read(
            study.row_path(old, "frontier", "dev", task, model, "ordinary")
        )
        if (
            study.digest(study.encode(row))
            != published["models"][model]["ordinary"]["row_sha256"]
        ):
            raise ValueError("Ordinary review differs from the published comparison")
        verify(old, task, model, "ordinary", published["skill_sha256"], control)
    return run_panel(
        TASK,
        "challenge-remap-development",
        DRAFTS,
        (("sonnet", "general"), ("terra", "general")),
        REMAP_VERIFIER,
        skill,
        CHALLENGE_HASH,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--challenge", choices=("lake", "remap"))
    run(parser.parse_args().challenge)
