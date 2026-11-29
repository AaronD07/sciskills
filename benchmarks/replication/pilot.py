"""Schedule matched development forks and export public grade counts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import random
import time

from .trial import CLAIM, OPT, OUT, grade, run, save


def assignments(track):
    cases, models = (
        (OPT, ("terra", "sonnet"))
        if track == "optimization"
        else (CLAIM, ("terra", "sonnet", "haiku"))
    )
    return [(c, m, r) for r in (1, 2, 3) for c in cases for m in models]


def schedule(track, stage, workers):
    jobs = []
    for case, model, rep in assignments(track):
        arms = ["draft"] if stage == "draft" else ["ordinary", "existing", "refined"]
        random.Random(f"143/{case}/{model}/{rep}").shuffle(arms)
        jobs.extend((case, model, rep, arm) for arm in arms)

    def apply(job):
        case, model, rep, arm = job
        path = OUT / case / model / str(rep) / "draft.json"
        if arm != "draft" and not path.is_file():
            return "awaiting draft"
        try:
            run(*job)
            return None
        except (RuntimeError, OSError, ValueError) as error:
            print("unscored", job, str(error), flush=True)
            return str(error)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        failures = [v for v in ex.map(apply, jobs) if v]
    return len(failures)


def regrade_claims(workers):
    # Regrade frozen images without recruiting replacement participants. A completed
    # grade is reusable only for this exact grader and Docker image.
    import fcntl
    import hashlib
    import os
    from .trial import ROOT, PYTHON_IMAGE, docker

    image = os.environ.get("SCISKILLS_CLAIM_GRADER_IMAGE", PYTHON_IMAGE)
    fingerprint = hashlib.sha256(
        docker("image", "inspect", "-f", "{{.Id}}", image).stdout
    )
    for name in (
        "benchmarks/targeted/claim_fixtures.py",
        "benchmarks/understanding/claim_oracles.py",
        "benchmarks/replication/trial.py",
    ):
        fingerprint.update((ROOT / name).read_bytes())
    revision = fingerprint.hexdigest()

    def apply(path):
        with path.with_suffix(".lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            row = json.loads(path.read_text())
            if not row.get("image") or row.get("grader_revision") == revision:
                return
            new_grade = grade(row["case"], row["image"], None)
            if "grade" in row:
                archive = path.with_name(
                    path.stem + "-grade-" + str(time.time_ns()) + ".json"
                )
                save(archive, row["grade"])
            row.update(grade=new_grade, grader_revision=revision)
            save(path, row)
            print(
                row["case"],
                row["model"],
                row["repetition"],
                row["arm"],
                new_grade["correct"],
                flush=True,
            )

    paths = [
        p
        for case in CLAIM
        for p in (OUT / case).glob("*/*/*.json")
        if p.stem in {"draft", "ordinary", "existing", "refined", "extended"}
    ]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(apply, sorted(paths)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("draft", "review", "regrade-claims"))
    p.add_argument("--track", choices=("optimization", "claim"), default="claim")
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    if a.stage == "regrade-claims":
        regrade_claims(a.workers)
    else:
        raise SystemExit(bool(schedule(a.track, a.stage, a.workers)))
