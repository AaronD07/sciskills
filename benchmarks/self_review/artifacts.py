"""Export or independently regrade the scientific deliverables referenced by results.json."""

import argparse
import gzip
import json

from . import study

FILENAMES = {
    "observation": "answer.json",
    "remapping": "remap.py",
    "certificate": "answer.json",
}
ARCHIVE = study.HERE / "submissions.json.gz"


def check_assignments(info, results):
    rows = results["rows"]
    fields = ("family", "case", "model", "rep", "arm")
    records = {tuple(r[k] for k in fields): r for r in rows}
    if len(records) != len(rows):
        raise ValueError("Duplicate assignment in report")
    expected = set()
    for name in study.FAMILIES:
        outcome = results["families"][name]
        for phase in ("dev", "fresh"):
            if phase == "fresh" and not outcome["fresh_run"]:
                continue
            for row, model, rep in study.assignments(info, name, phase):
                arms = ["draft"]
                if outcome["recurs"]:
                    arms.extend(study.arms())
                    if phase == "dev" and study.REVISION.exists():
                        arms.extend(("ordinary", "skill"))
                elif phase == "dev" and model == "haiku":
                    arms.extend(("ordinary", "skill"))
                base = (name, row["entry"]["id"], model, rep)
                for arm in arms:
                    key = (*base, arm)
                    rec = records.get(key)
                    if (
                        not rec
                        or rec["panel"] != row["entry"]["panel"]
                        or rec["packet"] != row["packet_sha256"]
                    ):
                        raise ValueError(f"Missing or misassigned report entry {key}")
                    expected.add(key)
                    if arm == "draft":
                        if rec["parent"] is not None or rec["inputs"] != rec["packet"]:
                            raise ValueError("Draft lineage mismatch")
                    else:
                        if rec["parent"] != records[(*base, "draft")]["submission"]:
                            raise ValueError("Review lineage mismatch")
                        other = (
                            arm.replace("ordinary", "skill")
                            if arm.startswith("ordinary")
                            else arm.replace("skill", "ordinary")
                        )
                        if rec["shared"] != records[(*base, other)]["shared"]:
                            raise ValueError("Sibling input mismatch")
    if set(records) != expected:
        raise ValueError("Unexpected assignments in report")


def process(export):
    results = study.load(study.HERE / "results.json")
    info = study.manifest()
    if study.digest(info) != results["reservation"]:
        raise ValueError("Result belongs to a different reservation")
    entries = {
        (family, r["entry"]["id"]): r
        for family, rows in info["families"].items()
        for r in rows
    }
    check_assignments(info, results)
    saved = {} if export else json.loads(gzip.decompress(ARCHIVE.read_bytes()))
    for result in results["rows"]:
        family, model, rep, arm = (result[k] for k in ("family", "model", "rep", "arm"))
        row = entries[family, result["case"]]
        if export:
            rec = study.checked(family, row, model, rep, arm)
            files, _ = study.files_for(family, row, model, rep, arm)
            final = study.final_files(files, rec["session"])
            filename = FILENAMES[family]
            payload = {filename: final[filename]} if filename in final else {}
            fingerprint = study.digest(payload)
            saved[fingerprint] = payload
            result["artifact_sha256"] = fingerprint
        else:
            fingerprint = result["artifact_sha256"]
            payload = saved[fingerprint]
            if study.digest(payload) != fingerprint:
                raise ValueError("Changed artifact")
        if study.family(family).grade(row["entry"], payload) != result["grade"]:
            raise ValueError(
                f"Published artifact grade differs at {family}/{result['case']}/{model}/{rep}/{arm}"
            )
    if export:
        data = json.dumps(
            saved, sort_keys=True, ensure_ascii=False, allow_nan=False
        ).encode()
        ARCHIVE.write_bytes(gzip.compress(data, mtime=0))
        study.save(study.HERE / "results.json", results)
    print(
        f"Reproduced {len(results['rows'])} grades from {len(saved)} distinct deliverables."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    process(parser.parse_args().export)
