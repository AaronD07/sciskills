"""Matched Haiku development comparisons in families that missed the primary screen."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import random

from . import report, study


def supplemental(info, name):
    # A qualifying family already includes all its Haiku pairs in the main study.
    return not study.recurring(info, name)


def assignments(info, name):
    return [
        (row, model, rep)
        for row, model, rep in study.assignments(info, name, "dev")
        if model == "haiku"
    ]


def run(info, workers):
    jobs = [
        (name, row, model, rep, arm)
        for name in study.FAMILIES
        if supplemental(info, name)
        for row, model, rep in assignments(info, name)
        for arm in ("ordinary", "skill")
    ]
    random.Random("haiku-development-comparison").shuffle(jobs)
    with ThreadPoolExecutor(workers) as pool:
        futures = [pool.submit(study.session, *job) for job in jobs]
        for future in futures:
            future.result()


def append_results(info, data):
    data["haiku_exploratory"] = {}
    for name in study.FAMILIES:
        if not supplemental(info, name):
            continue
        pairs = []
        conditions = {}
        for row, model, rep in assignments(info, name):
            draft, ordinary, skill = [
                study.checked(name, row, model, rep, arm)
                for arm in ("draft", "ordinary", "skill")
            ]
            if ordinary["identity"]["shared"] != skill["identity"]["shared"]:
                raise ValueError("Mismatched review siblings")
            for rec in (ordinary, skill):
                arm = rec["identity"]["arm"]
                inputs, _ = study.files_for(name, row, model, rep, arm)
                if (
                    study.family(name).grade(
                        row["entry"], study.final_files(inputs, rec["session"])
                    )
                    != rec["grade"]
                ):
                    raise ValueError("Development grade differs on replay")
                data["rows"].append(report.public_row(rec))
            for field in draft["grade"]["essential"]:
                rows = conditions.setdefault(field, [])
                rows.append(
                    {
                        arm: rec["grade"]["essential"][field]
                        for arm, rec in (
                            ("draft", draft),
                            ("ordinary", ordinary),
                            ("skill", skill),
                        )
                    }
                )
            pairs.append(
                dict(
                    case=row["entry"]["id"],
                    rep=rep,
                    draft=draft["grade"]["correct"],
                    ordinary=ordinary["grade"]["correct"],
                    skill=skill["grade"]["correct"],
                    completed=all(
                        rec["session"]["status"] == "submitted"
                        for rec in (draft, ordinary, skill)
                    ),
                    lost_essential_vs_draft=study.losses(
                        skill["grade"], draft["grade"]
                    ),
                    lost_essential_vs_ordinary=study.losses(
                        skill["grade"], ordinary["grade"]
                    ),
                )
            )
        data["haiku_exploratory"][name] = dict(
            total=report.outcomes(pairs),
            essential_conditions={
                k: {
                    **{
                        arm: sum(r[arm] for r in rows)
                        for arm in ("draft", "ordinary", "skill")
                    },
                    "skill_only": sum(r["skill"] and not r["ordinary"] for r in rows),
                    "ordinary_only": sum(
                        r["ordinary"] and not r["skill"] for r in rows
                    ),
                }
                for k, rows in conditions.items()
            },
            completed=report.outcomes([p for p in pairs if p["completed"]]),
            by_case={
                case: report.outcomes([p for p in pairs if p["case"] == case])
                for case in sorted({p["case"] for p in pairs})
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=8)
    run(study.manifest(), parser.parse_args().workers)
