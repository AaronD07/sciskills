"""Replay a coverage decision on Terra's ten development winters in its original image."""

import json
import os
import re
import subprocess

from . import frontier, study


CONTEXT = "desktop-linux"
DRAFT = "sha256:2abc42c5eb701dd4965a7dd6e72f6776ccef447ba1b93d46499345a86ab67256"
VERIFIER = "sha256:350b17ad21dc8cd49c2158b7dd800941eb263797bc33aff269d4796c22f68300"
ARTIFACT = "/app/results/ice_phenology_result.json"
SEASON = re.compile(
    r"^ (\d{4}-\d{2}) first/last frozen \S+ \S+ freeze \S+ \S+ (\S+) "
    r"off \S+ \S+ (\S+) days (\d+)$",
    re.MULTILINE,
)


def execute(container, *args, stdin=None):
    return subprocess.run(
        ["docker", "--context", CONTEXT, "exec", "-i", container, *args],
        input=stdin,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    ).stdout


def run():
    os.environ["DOCKER_CONTEXT"] = CONTEXT
    task = next(t for t in frontier.tasks("dev") if t["id"] == "mendota-ice-phenology")
    draft = study.read(
        study.row_path(study.DEFAULT_OUT, "frontier", "dev", task, "terra", "draft")
    )
    control = study.read(frontier._scoped_receipt(task, CONTEXT))
    if draft["image"] != DRAFT or control["tests_image"] != VERIFIER:
        raise ValueError("Original development images are required")
    seasons_expected = set(re.findall(r"\b(?:19|20)\d{2}-\d{2}\b", task["prompt"]))
    if len(seasons_expected) != 10:
        raise ValueError("Expected ten winters in the original task")

    def fresh():
        return frontier.temporary_container(
            task, DRAFT, artifacts_only=True, context=CONTEXT
        )

    for label in ("submitted", "restored"):
        with fresh() as source:
            submitted = json.loads(execute(source, "cat", ARTIFACT))
            pipeline = execute(source, "cat", "/app/trans5.py")
            old = "in snow.items() if c>=.9]"
            restored = "in snow.items() if v>=.1 and c>=.9]"
            if pipeline.count(old) != 1 or restored not in execute(
                source, "cat", "/app/trans2.py"
            ):
                raise ValueError("Could not recover the earlier coverage rule")
            if label == "restored":
                pipeline = pipeline.replace(old, restored)
            lines = SEASON.findall(execute(source, "python", "-", stdin=pipeline))
            seasons = {
                winter: {
                    "freeze_up_date": start,
                    "ice_off_date": end,
                    "ice_duration_days": int(days),
                }
                for winter, start, end, days in lines
            }
            if (
                len(lines) != 10
                or seasons.keys() != seasons_expected
                or submitted.keys() != seasons_expected
            ):
                raise ValueError("Expected one record for every named winter")
            if label == "submitted" and seasons != submitted:
                raise ValueError("Pipeline did not reproduce the delivered dates")
        with fresh() as delivery:
            if label == "restored":
                execute(delivery, "tee", ARTIFACT, stdin=json.dumps(seasons))
            grade = frontier._evaluate(
                task, delivery, context=CONTEXT, image_id=VERIFIER
            )
            if grade["status"] != "graded":
                raise RuntimeError("Official verifier did not return a grade")
            if label == "submitted" and any(
                grade.get(k) != draft["score"].get(k)
                for k in ("status", "correct", "reward", "checks")
            ):
                raise ValueError("Original grade differs from the saved receipt")
            changes = {
                w: [submitted[w], s] for w, s in seasons.items() if s != submitted[w]
            }
            print(
                json.dumps(
                    {
                        "version": label,
                        "changed": changes,
                        "correct": grade["correct"],
                        "checks": grade["checks"],
                        "individual_tests": grade["pytest_outcomes"],
                    },
                    sort_keys=True,
                ),
                flush=True,
            )


if __name__ == "__main__":
    run()
