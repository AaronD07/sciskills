"""Grade saved work and summarize paired outcomes at the packet level."""

from collections import Counter
import random
import statistics

from . import study


def outcomes(pairs):
    return {
        "pairs": len(pairs),
        **{arm: sum(p[arm] for p in pairs) for arm in ("draft", "ordinary", "skill")},
        "skill_only": sum(p["skill"] and not p["ordinary"] for p in pairs),
        "ordinary_only": sum(p["ordinary"] and not p["skill"] for p in pairs),
        "net": sum(int(p["skill"]) - int(p["ordinary"]) for p in pairs),
        **{
            f"{arm}_{key}": sum(
                (not p["draft"] and p[arm])
                if key == "repaired"
                else (p["draft"] and not p[arm])
                for p in pairs
            )
            for arm in ("ordinary", "skill")
            for key in ("repaired", "broke")
        },
        "lost_essential": sum(
            bool(p["lost_essential_vs_draft"] or p["lost_essential_vs_ordinary"])
            for p in pairs
        ),
    }


def assessment(pairs, models):
    selected = [p for p in pairs if p["model"] in models]
    groups = {}
    for p in selected:
        groups.setdefault(p["panel"], {}).setdefault(p["case"], []).append(p)
    if set(groups) != {"A", "B"} or any(len(cases) != 8 for cases in groups.values()):
        raise ValueError("Incomplete fresh panels")
    for cases in groups.values():
        if any(
            Counter(p["model"] for p in rows) != Counter(models)
            for rows in cases.values()
        ):
            raise ValueError("Incomplete or duplicate model within packet")
    total = outcomes(selected)
    by_model = {m: outcomes([p for p in selected if p["model"] == m]) for m in models}
    by_panel = {k: outcomes([p for p in selected if p["panel"] == k]) for k in groups}
    differences = [
        [outcomes(rows)["net"] for rows in cases.values()] for cases in groups.values()
    ]
    rng = random.Random(143)
    boot = [
        sum(sum(rng.choices(d, k=len(d))) for d in differences) / len(selected)
        for _ in range(5000)
    ]
    q = statistics.quantiles(boot, n=40, method="inclusive")
    return dict(
        total=total,
        by_model=by_model,
        by_panel=by_panel,
        naturally_completed=outcomes([p for p in selected if p["completed"]]),
        packet_bootstrap_95_percentage_points=[
            round(100 * v, 2) for v in (q[0], q[-1])
        ],
        qualifies=all(p["completed"] for p in selected)
        and total["net"] >= 2 * len(models)
        and not total["lost_essential"]
        and all(v["net"] > 0 for v in [*by_model.values(), *by_panel.values()]),
    )


def public_row(rec):
    s = rec["session"]
    return {
        **rec["identity"],
        "status": s["status"],
        "submission": rec["submission"],
        "grade": rec["grade"],
        "elapsed_seconds": s["elapsed_seconds"],
        "tool_calls": len(s["calls"]),
        "model_identity": s["model_identity_evidence"],
        "reported_model": s["reported_model"],
        "skill_sha256": s["input_skill_sha256"],
    }


def write_report(info):
    rows, families = [], {}
    for name in study.FAMILIES:
        counts = {m: Counter() for m in study.MODELS}
        for row, model, rep in study.assignments(info, name, "dev"):
            rec = study.checked(name, row, model, rep, "draft")
            inputs, _ = study.files_for(name, row, model, rep, "draft")
            grade = study.family(name).grade(
                row["entry"], study.final_files(inputs, rec["session"])
            )
            if grade != rec["grade"]:
                raise ValueError("Development grade changed on replay")
            rows.append(public_row(rec))
            counts[model]["passes"] += int(grade["correct"])
            counts[model][rec["session"]["status"]] += 1
        out = families[name] = {
            "drafts": counts,
            "recurs": study.recurring(info, name),
            "fresh_run": False,
        }
        if not out["recurs"]:
            continue
        for phase in ("dev", "fresh"):
            if phase == "fresh" and not study.promoted(info, name):
                break
            versions = [study.arms()]
            if phase == "dev" and study.REVISION.exists():
                versions.insert(0, ("ordinary", "skill"))
            for version in versions:
                pairs = study.paired(
                    info, name, phase, replay=True, review_arms=version
                )
                for row, model, rep in study.assignments(info, name, phase):
                    arms = (*version,) if phase == "dev" else ("draft", *version)
                    for arm in arms:
                        rows.append(
                            public_row(study.checked(name, row, model, rep, arm))
                        )
                if phase == "dev":
                    out["dev_" + version[1]] = {
                        m: outcomes([p for p in pairs if p["model"] == m])
                        for m in study.MODELS
                    }
                else:
                    out["fresh_run"] = True
                    out["primary"] = assessment(pairs, study.PRIMARY)
                    out["haiku"] = assessment(pairs, ("haiku",))
    study.save(
        study.HERE / "results.json",
        dict(
            reservation=study.digest(info),
            audit=study.digest(study.load(study.AUDIT)),
            families=families,
            rows=rows,
        ),
    )

    from .haiku import append_results

    append_results(info)
