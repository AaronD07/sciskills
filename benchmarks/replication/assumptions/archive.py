"""Run or regrade matched assumption reviews of seven frozen development drafts.

Pass --legacy pointing to a separate checkout of the revision below. The pinned
physics and payments adapters verify their local data caches and fetch missing
source files. The check command regrades one round. Export regrades all three
rounds and writes archive-results.json. Both run without model calls. For run, follow the
macOS environment and subscription setup in the legacy external_review README.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import gzip
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE.parents[2] / "benchmark-runs" / "assumptions"
REVISION = "020fb08c735597673c6996761c6eb91a8d0d8ecc"
PROTOCOL_SHA = "b4e49c91a4c2d824a06c10ddba46021a8053bb08eb748cf23aa026d3608428a2"
SKILL_SHA = "155cd075d2b4e24e39c0ffe9f75a5797b38a634dcb0bbce65ab0c6c4ac067293"
# Hash of the per-draft maps of reviewer filenames to UTF-8 content hashes.
REVIEW_PACKETS_SHA = "7f005a664df0a98ecb6a11e6b08064e51bb6a2cd4d5d0e946640070eb12429a7"
ARMS = ("ordinary", "assumption")
MODES = ("physics", "payments")
SEEDS = {1: 14392, 2: 14394, 3: 14395}
RETRYABLE = {"cli_error", "no_python_receipt", "incomplete_turn"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_file(path, digest):
    require(
        hashlib.sha256(path.read_bytes()).hexdigest() == digest,
        f"SHA-256 mismatch: {path}",
    )


def load_trial(legacy):
    git = ["git", "-C", str(legacy)]
    head = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    require(head == REVISION, f"Expected legacy revision {REVISION}, found {head}")
    src = legacy / "benchmarks/external_review/results"
    check_file(src / "protocol.json", PROTOCOL_SHA)
    protocol = json.loads((src / "protocol.json").read_text())
    for rel, digest in protocol["implementation"].items():
        check_file(legacy / rel, digest)
    for name, digest in protocol["archives"].items():
        check_file(src / name, digest)
    # The original implementation manifest omits these transitive imports.
    subprocess.run(
        [
            *git,
            "diff",
            "--quiet",
            REVISION,
            "--",
            "benchmarks/ledger-replay/cases.py",
            "benchmarks/fieldstudy/comparisons.py",
            "benchmarks/fieldstudy/records.py",
        ],
        check=True,
    )

    sys.path.insert(0, str(legacy))
    from benchmarks.external_review import trial

    require(
        trial.HERE == src.parent
        and trial.runner.HERE == legacy / "benchmarks/paired_review",
        "Legacy trial or runner imported from a different checkout",
    )
    return trial, protocol


def apply_record(files, record):
    result = {**files, **record["artifacts"]}
    for name in record["deleted"]:
        result.pop(name, None)
    return result


def load_inputs(trial, protocol):
    cases = {}
    for mode in MODES:
        suite = protocol["suites"][mode]
        split = {}
        for case in trial.adapter(mode).cases("dev"):
            split[case["id"]] = {
                "family": case["family"],
                "reference": trial.digest(trial.encode(case["gold"])),
                "files": {
                    name: trial.digest(value) for name, value in case["files"].items()
                },
            }
            cases[case["id"]] = case
        require(
            split == suite["splits"]["dev"],
            f"Development packet or reference differs for {mode}",
        )
        require(
            (trial.runner.MODELS, trial.runner.PROMPTS, trial.TIMEOUT)
            == (suite["models"], suite["prompts"], suite["timeout"]),
            f"Session settings differ for {mode}",
        )

    src = trial.HERE / "results"
    rows = [
        json.loads(line) for line in (src / "scores.jsonl").read_text().splitlines()
    ]
    rows = [
        row
        for row in rows
        if row["mode"] in MODES and row["phase"] == "dev" and row["arm"] == "draft"
    ]
    wrong = [row for row in rows if not row["score"]["correct"]]
    selected = wrong.copy()
    for case_id in sorted({row["case"] for row in wrong}):
        selected.append(
            next(
                row
                for client in ("terra", "sonnet", "luna")
                for row in rows
                if row["case"] == case_id
                and row["client"] == client
                and row["score"]["correct"]
            )
        )

    with gzip.open(src / "drafts.json.gz") as stream:
        drafts = json.load(stream)
    with gzip.open(src / "submissions.json.gz") as stream:
        submissions = json.load(stream)
    packets, inputs = {}, []
    for row in selected:
        case = cases[row["case"]]
        draft = drafts[row["draft_sha256"]]
        label = f"{case['id']}.{row['client']}"
        require(
            trial.digest(trial.encode(draft)) == row["draft_sha256"],
            f"Damaged draft: {label}",
        )
        fields = ("mode", "phase", "case", "client", "model", "arm", "status", "score")
        require(
            all(draft[k] == row[k] for k in fields) and draft["status"] == "submitted",
            f"Draft/row mismatch: {label}",
        )
        files = apply_record(case["files"], draft)
        submission = {
            k: v
            for k, v in files.items()
            if (k == "answer.json" or k.endswith(".py"))
            and not k.startswith("original_packet/")
        }
        require(
            submission == submissions[row["files_sha256"]]
            and trial.digest(trial.encode(submission)) == row["files_sha256"],
            f"Submission mismatch: {label}",
        )
        require(
            trial.grade(case, files) == row["score"], f"Draft did not regrade: {label}"
        )
        review = trial.runner.review_files(case["files"], draft)
        packets[label] = {k: trial.digest(v) for k, v in review.items()}
        inputs.append((case, draft, review))
    require(
        trial.digest(trial.encode(packets)) == REVIEW_PACKETS_SHA,
        "Frozen reviewer inputs differ",
    )
    return inputs


def checked_records(trial, out, inputs, skill):
    for case, draft, review in inputs:
        original = trial.record(
            out, case["mode"], "dev", case, draft["client"], "draft"
        )
        require(
            original.is_file() and trial.read(original) == draft,
            f"Missing or changed draft: {original}",
        )
        yield case, draft, draft
        for arm in ARMS:
            path = trial.record(out, case["mode"], "dev", case, draft["client"], arm)
            require(path.is_file(), f"Missing review: {path}")
            record = trial.read(path)
            require(
                record["arm"] == arm
                and all(
                    record[k] == draft[k]
                    for k in ("mode", "phase", "case", "client", "model")
                ),
                f"Review identity differs: {path}",
            )
            status = record["status"]
            if status == "submitted":
                packet = (
                    {**review, "SKILL.md": skill} if arm == "assumption" else review
                )
                score = trial.grade(case, apply_record(packet, record))
                require(score == record["score"], f"Review did not regrade: {path}")
            else:
                require(
                    record["score"] is None, f"Unexpected score for {status}: {path}"
                )
            yield case, draft, record


def check_outputs(trial, out, inputs, skill):
    counts = {arm: Counter() for arm in ARMS}
    for _, draft, record in checked_records(trial, out, inputs, skill):
        arm = record["arm"]
        if arm == "draft":
            continue
        counts[arm][record["status"]] += 1
        if record["status"] == "submitted":
            correct = record["score"]["correct"]
            if draft["score"]["correct"]:
                counts[arm]["retained" if correct else "regressed"] += 1
            else:
                counts[arm]["repaired" if correct else "still_wrong"] += 1
    print(json.dumps(counts, sort_keys=True))


def public_answer(case, score):
    if not score or "answer" not in score:
        return None
    answer = score["answer"]
    if case["kind"] != "set":
        return answer
    values = answer.split(",") if isinstance(answer, str) else answer
    if not isinstance(values, list):
        return answer
    submitted = {str(value).strip() for value in values}
    expected = set(case["gold"]["answer"])
    if case["id"] == "dabstep-1464":
        require(
            len(expected) == 416,
            "The pinned eligibility reference must contain 416 IDs",
        )
    missing, extra = len(expected - submitted), len(submitted - expected)
    require(
        score["correct"] == (score["valid"] and missing == extra == 0),
        "Eligibility membership counts disagree with the pinned grader",
    )
    return {
        "submitted_count": len(submitted),
        "expected_count": len(expected),
        "missing": missing,
        "extra": extra,
    }


def round_path(base, number):
    return base / ("archive" if number == 1 else f"archive-repeat-{number}")


def export(trial, base, inputs, skill, output):
    rows = []
    for number in SEEDS:
        records = checked_records(trial, round_path(base, number), inputs, skill)
        for case, draft, record in sorted(
            records, key=lambda item: (item[0]["id"], item[2]["client"], item[2]["arm"])
        ):
            arm = record["arm"]
            if arm == "draft" and number > 1:
                continue
            score = record["score"]
            row = {
                "case": case["id"],
                "model": record["model"],
                "condition": arm,
                "round": None if arm == "draft" else number,
                "correct": score["correct"] if score is not None else None,
                "answer": public_answer(case, score),
                "seconds": record["elapsed_seconds"],
                "record_sha256": trial.digest(trial.encode(record)),
                "draft_sha256": trial.digest(trial.encode(draft)),
            }
            if record["status"] != "submitted":
                row["status"] = record["status"]
            rows.append(row)
    output.write_text(
        json.dumps({"source_commit": REVISION, "rows": rows}, indent=2) + "\n"
    )


def run(trial, out, inputs, skill, seed):
    jobs = []
    for case, draft, _ in inputs:
        client = draft["client"]
        path = trial.record(out, case["mode"], "dev", case, client, "draft")
        if path.exists():
            require(trial.read(path) == draft, f"Existing draft differs: {path}")
        else:
            trial.save(path, draft)
        jobs.extend((case, client, arm) for arm in ARMS)
    random.Random(seed).shuffle(jobs)

    def pending(job):
        case, client, arm = job
        path = trial.record(out, case["mode"], "dev", case, client, arm)
        return not path.exists() or (
            trial.read(path)["status"] in RETRYABLE
            and not (path.parent / "infrastructure-attempts" / path.name).exists()
        )

    jobs = [job for job in jobs if pending(job)]
    if jobs:
        trial.runner.authenticate()

        def review_one(job):
            case, client, arm = job
            return trial.run_one(
                out, out / "scratch", case, "dev", client, arm, {"assumption": skill}
            )

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(review_one, jobs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "run", "export"))
    parser.add_argument(
        "--legacy", required=True, type=Path, help="pinned legacy checkout"
    )
    parser.add_argument("--round", type=int, choices=SEEDS)
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="parent of the three round directories",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="public JSON destination for export (default: archive-results.json beside this driver)",
    )
    args = parser.parse_args()
    if args.action == "export" and args.round is not None:
        parser.error("export includes all three rounds")
    if args.output is not None and args.action != "export":
        parser.error("--output applies only to export")
    check_file(HERE / "skill.md", SKILL_SHA)
    skill = (HERE / "skill.md").read_text()
    trial, protocol = load_trial(args.legacy.resolve())
    inputs = load_inputs(trial, protocol)
    if args.action == "export":
        export(
            trial, args.out, inputs, skill, args.output or HERE / "archive-results.json"
        )
        return
    number = args.round or 1
    out = round_path(args.out, number)
    if args.action == "run":
        out.mkdir(parents=True, exist_ok=True)
        with (out / ".run.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run(trial, out, inputs, skill, SEEDS[number])
    check_outputs(trial, out, inputs, skill)


if __name__ == "__main__":
    main()
