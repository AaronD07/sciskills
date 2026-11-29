"""Open CSV outputs from three independently verified, frozen transfer submissions."""

from contextlib import contextmanager
import os


ARMS = ("draft", "ordinary", "repair")


@contextmanager
def verified_csvs(task, model, path):
    from . import challenge_controls, challenge_transfer, frontier, study

    case = challenge_controls.task(task)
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
        raise ValueError("Original transfer control is unavailable")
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
        available = set()
        for arm, row in rows.items():
            with frontier.temporary_container(
                case, row["image"], context=context, artifacts_only=True
            ) as src:
                kind = frontier._root_exec(
                    src,
                    "sh",
                    "-c",
                    'if [ -f "$1" ] && [ ! -L "$1" ]; then echo file; else echo absent; fi',
                    "sh",
                    path,
                    context=context,
                ).stdout.strip()
                if kind == "absent":
                    continue
                if kind != "file":
                    raise ValueError("Could not identify the submitted CSV")
                if not frontier._transfer(src, dst, path, context=verifier):
                    continue
            frontier._root_exec(dst, "mv", path, f"/tmp/{arm}.csv", context=verifier)
            available.add(arm)
        yield dst, verifier, available
