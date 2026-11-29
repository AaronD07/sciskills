"""Reserve, run and report the matched self-discovery study. Run as a module."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import importlib
import json
from pathlib import Path
import random
import tempfile
from uuid import uuid4

from benchmarks.replication.assumptions.astronomy import review_files
from benchmarks.research_review import client

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "benchmark-runs/self-review"
MANIFEST = HERE / "reservations.json"
AUDIT = HERE / "development-audit.json"
FAMILIES = ("observation", "remapping", "certificate")
PRIMARY = ("terra", "sonnet")
MODELS = (*PRIMARY, "haiku")
BUDGET = dict(observation=3600, remapping=3600, certificate=14400)
SKILL = HERE / "SKILL.md"
REVISION = HERE / "revision.json"


def treatment(arm):
    if arm == "skill":
        return SKILL.read_text()
    if arm == "skill-v2":
        return load(REVISION)["skill"]
    return None


def arms():
    return ("ordinary-v2", "skill-v2") if REVISION.exists() else ("ordinary", "skill")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(obj):
    return sha(
        json.dumps(
            obj,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
    )


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as temp:
        json.dump(data, temp, indent=2, ensure_ascii=False, allow_nan=False)
        temp.write("\n")
    Path(temp.name).replace(path)


def family(name):
    return importlib.import_module(f"benchmarks.self_review.{name}")


def code_hashes():
    files = [HERE / f"{n}.py" for n in FAMILIES]
    files += [
        Path(__file__),
        Path(client.__file__),
        HERE / "python_runtime.py",
        HERE / "protocol.md",
        ROOT / "benchmarks/paired_review/runner.py",
        ROOT / "benchmarks/ledger-replay/study.py",
        ROOT / "benchmarks/ledger-replay/python_tool.py",
        ROOT / "benchmarks/replication/assumptions/astronomy.py",
    ]
    return {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in files}


def reserve():
    if MANIFEST.exists():
        manifest()
        return
    families = {}
    for name in FAMILIES:
        adapter = family(name)
        cases = adapter.reserve()
        if Counter(c["panel"] for c in cases) != {"dev": 2, "A": 8, "B": 8}:
            raise ValueError(f"Wrong split for {name}")
        if len({c["id"] for c in cases}) != 18:
            raise ValueError("Duplicate assignment")
        rows = []
        for case in cases:
            if Path(case["id"]).name != case["id"] or case["id"] in (".", "..", ""):
                raise ValueError("Unsafe packet name")
            files = adapter.packet(case)
            if (
                "TASK.md" not in files
                or {"SKILL.md", "PRIOR_REPLY.txt", "PRIOR_WORK.json"} & files.keys()
            ):
                raise ValueError("Invalid participant packet")
            rows.append({"entry": case, "packet_sha256": digest(files)})
        if len({r["packet_sha256"] for r in rows}) != 18:
            raise ValueError(f"Duplicate workspace in {name}")
        families[name] = rows
    save(
        MANIFEST,
        {
            "families": families,
            "sources": code_hashes(),
            "initial_skill": sha(SKILL.read_bytes()),
        },
    )


def manifest():
    info = load(MANIFEST)
    if info["sources"] != code_hashes() or info["initial_skill"] != sha(
        SKILL.read_bytes()
    ):
        raise ValueError("Frozen source, protocol or initial treatment changed")
    return info


def final_files(inputs, record):
    files = {**inputs, **record["artifacts"]}
    for name in record["deleted"]:
        files.pop(name, None)
    return files


def receipt_path(name, row, model, rep, arm):
    return (
        OUT
        / "sessions"
        / name
        / row["entry"]["id"]
        / model
        / str(rep)
        / arm
        / "result.json"
    )


def signature(name, row, model, rep, arm, inputs, parent):
    return dict(
        family=name,
        case=row["entry"]["id"],
        panel=row["entry"]["panel"],
        model=model,
        rep=rep,
        arm=arm,
        budget=BUDGET[name],
        inputs=digest(inputs),
        shared=digest({k: v for k, v in inputs.items() if k != "SKILL.md"}),
        parent=parent,
        packet=row["packet_sha256"],
    )


def files_for(name, row, model, rep, arm):
    inputs = family(name).packet(row["entry"])
    if digest(inputs) != row["packet_sha256"]:
        raise ValueError("Participant packet changed")
    parent = None
    if arm != "draft":
        prior = load(receipt_path(name, row, model, rep, "draft"))
        expected = signature(name, row, model, rep, "draft", inputs, None)
        validate(prior, expected)
        inputs = review_files(inputs, prior["session"])
        parent = prior["submission"]
    skill = treatment(arm)
    if skill is not None:
        inputs["SKILL.md"] = skill
    return inputs, signature(name, row, model, rep, arm, inputs, parent)


def validate(rec, expected):
    if rec["identity"] != expected or rec["submission"] != digest(rec["session"]):
        raise ValueError("Changed session or assignment")
    s = rec["session"]
    skill_text = treatment(expected["arm"])
    skill = sha(skill_text.encode()) if skill_text is not None else None
    if (
        s["status"] not in ("submitted", "timeout")
        or s["model"] != client.MODELS[expected["model"]]
        or s["reported_model"] not in (None, s["model"])
        or s["input_skill_sha256"] != skill
    ):
        raise ValueError("Unusable session or wrong treatment")
    if type(rec["grade"]["correct"]) is not bool:
        raise ValueError("Unscored submission")


def session(name, row, model, rep, arm):
    path = receipt_path(name, row, model, rep, arm)
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        inputs, expected = files_for(name, row, model, rep, arm)
        if path.exists():
            validate(load(path), expected)
            return
        raw = path.parent / "submitted.json"
        if raw.exists():
            saved = load(raw)
            if saved["identity"] != expected:
                raise ValueError("Staged session fingerprint differs")
            s = saved["session"]
        else:
            for intent in path.parent.glob("client-*/launch-intent"):
                if not (intent.parent / "unscored.json").exists():
                    raise RuntimeError(f"Unresolved prior launch at {intent.parent}")
            scratch = path.parent / ("client-" + uuid4().hex)
            s = client.run_session(
                model,
                inputs,
                "draft" if arm == "draft" else "review",
                scratch,
                timeout=BUDGET[name],
                scientific_python=True,
            )
            if s["status"] not in ("submitted", "timeout"):
                save(scratch / "unscored.json", s)
                raise RuntimeError(
                    f"{name}/{expected['case']}/{model}/{rep}/{arm}: {s['status']}"
                )
            save(raw, {"identity": expected, "session": s})
        grade = family(name).grade(row["entry"], final_files(inputs, s))
        rec = dict(identity=expected, session=s, submission=digest(s), grade=grade)
        validate(rec, expected)
        save(path, rec)
        print(
            name,
            expected["case"],
            model,
            rep,
            arm,
            s["status"],
            grade["correct"],
            flush=True,
        )


def assignments(info, name, phase):
    for row in info["families"][name]:
        is_dev = row["entry"]["panel"] == "dev"
        if (phase == "dev") != is_dev:
            continue
        for model in MODELS:
            for rep in range(1, 4 if is_dev else 2):
                yield row, model, rep


def key(name, row, model, rep):
    return "/".join((name, row["entry"]["id"], model, str(rep)))


def checked(name, row, model, rep, arm):
    rec = load(receipt_path(name, row, model, rep, arm))
    _, expected = files_for(name, row, model, rep, arm)
    validate(rec, expected)
    return rec


def recurring(info, name):
    audit = load(AUDIT)
    cases = {model: set() for model in PRIMARY}
    for row, model, rep in assignments(info, name, "dev"):
        rec = checked(name, row, model, rep, "draft")
        note = audit.get(key(name, row, model, rep))
        if note:
            if (
                note["submission"] != rec["submission"]
                or not note["evidence"]
                or rec["grade"]["correct"]
                or rec["session"]["status"] != "submitted"
            ):
                raise ValueError("Failure audit does not match draft")
            if model in cases:
                cases[model].add(row["entry"]["id"])
    return all(len(hit) == 2 for hit in cases.values())


def losses(new, before):
    now = new.get("essential", {})
    previous = before.get("essential", {})
    return [k for k, v in previous.items() if v and not now.get(k, False)]


def paired(info, name, phase, *, replay=False, review_arms=None):
    pairs = []
    for row, model, rep in assignments(info, name, phase):
        records = {
            a: checked(name, row, model, rep, a)
            for a in ("draft", *(review_arms or arms()))
        }
        d, o, s = records.values()
        if o["identity"]["shared"] != s["identity"]["shared"]:
            raise ValueError("Different sibling review inputs")
        if replay:
            for arm, rec in records.items():
                inputs, _ = files_for(name, row, model, rep, arm)
                rerun = family(name).grade(
                    row["entry"], final_files(inputs, rec["session"])
                )
                if rerun != rec["grade"]:
                    raise ValueError(
                        f"Discordant replay disagrees for {rec['identity']}"
                    )
        pairs.append(
            dict(
                model=model,
                panel=row["entry"]["panel"],
                case=row["entry"]["id"],
                rep=rep,
                completed=all(
                    rec["session"]["status"] == "submitted" for rec in records.values()
                ),
                draft=d["grade"]["correct"],
                ordinary=o["grade"]["correct"],
                skill=s["grade"]["correct"],
                lost_essential_vs_draft=losses(s["grade"], d["grade"]),
                lost_essential_vs_ordinary=losses(s["grade"], o["grade"]),
            )
        )
    return pairs


def promoted(info, name):
    if not recurring(info, name):
        return False
    pairs = [
        r for r in paired(info, name, "dev") if r["model"] in PRIMARY and r["completed"]
    ]
    return sum(int(r["skill"]) - int(r["ordinary"]) for r in pairs) > 0 and all(
        any(
            r["model"] == m and r["skill"] and not r["ordinary"] and not r["draft"]
            for r in pairs
        )
        for m in PRIMARY
    )


def jobs(info, phase, stage):
    todo = []
    for name in FAMILIES:
        if phase == "fresh" and not promoted(info, name):
            continue
        if phase == "dev" and stage == "reviews" and not recurring(info, name):
            continue
        for row, model, rep in assignments(info, name, phase):
            for arm in ("draft",) if stage == "drafts" else arms():
                todo.append((name, row, model, rep, arm))
    random.Random(f"cs143/self-discovery/{phase}/{stage}").shuffle(todo)
    return todo


def run(info, phase, stage, workers):
    if not 1 <= workers <= 18:
        raise ValueError("Expected 1 to 18 concurrent workers")
    todo = jobs(info, phase, stage)
    if not todo:
        print("No assignments qualified.")
        return

    def work(job):
        try:
            session(*job)
        except Exception as exc:
            print(
                "Unscored:",
                job[0],
                job[1]["entry"]["id"],
                *job[2:],
                repr(exc),
                flush=True,
            )
            return False
        return True

    with ThreadPoolExecutor(workers) as pool:
        if not all(list(pool.map(work, todo))):
            raise SystemExit(
                "Unscored assignments remain; inspect receipts before resuming"
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("reserve", "drafts", "reviews", "report"))
    p.add_argument("--phase", choices=("dev", "fresh"), default="dev")
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args()
    if args.action == "reserve":
        reserve()
    elif args.action == "report":
        from benchmarks.self_review.report import write_report

        write_report(manifest())
    else:
        run(manifest(), args.phase, args.action, args.workers)


if __name__ == "__main__":
    main()
