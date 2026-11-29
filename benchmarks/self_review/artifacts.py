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
