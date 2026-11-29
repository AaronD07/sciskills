"""Rerun the pilot's native tasks with Claude Haiku 4.5 instead of Sonnet 5.5.

    python3 benchmarks/study/haiku_rerun.py run OUT_DIR [--reps 5]
    python3 benchmarks/study/haiku_rerun.py score OUT_DIR

The pilot (README.md) found 24 of 24 full passes on the four native tasks with
and without a skill, so those tasks had no room to show a difference. This
rerun keeps everything the pilot froze: the same prompt header, the task text
and starter code, the skill texts as studied (from benchmarks/original-skills
where they have changed since), no tools, one response, a 180-second limit,
and the same sandboxed scorer. Only the model and the number of repetitions
change, and sessions run one at a time. The two DS-1000 problems are left out
because they need the pinned evaluator environment (see ../external/README.md).
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import re
import shutil
import sys

import run
import score

MODEL = "claude-haiku-4-5"
NATIVE = ("contract", "subjects", "comparison", "claims")
SEED = 20261128


def configure():
    run.MODELS = {"claude": MODEL}
    run.TASKS = {t: run.TASKS[t] for t in NATIVE}


def schedule(reps):
    rng = random.Random(SEED)
    pairs = [("claude", t, r) for t in NATIVE for r in range(1, reps + 1)]
    rng.shuffle(pairs)
    for agent, task, rep in pairs:
        conditions = ["baseline", "skill"]
        rng.shuffle(conditions)
        for condition in conditions:
            yield agent, task, rep, condition


def generate(out, reps):
    out.mkdir(parents=True, exist_ok=True)
    inputs = {(t, c): run.prompt(t, c) for t in NATIVE for c in ("baseline", "skill")}
    jobs = list(schedule(reps))
    (out / "protocol.json").write_text(json.dumps({
        "model": MODEL, "reps": reps, "seed": SEED, "order": [run.name(j) for j in jobs],
        "prompt_sha256": {f"{t}/{c}": run.digest(x.encode()) for (t, c), x in inputs.items()}}, indent=2) + "\n")
    for job in jobs:
        dest = out / run.name(job)
        if (dest / "generation.json").exists():
            continue
        row = run.generate(job, inputs[job[1], job[3]], dest)
        print(job[1], job[3], job[2], row["status"], flush=True)


def tolerant_copy(out):
    """A copy of the run where a reply's code is pulled out of Markdown fences or prose.

    The pilot's frozen rule scores a reply that is not bare Python as a failure.
    Haiku often wraps correct code in a fence and adds an explanation, so we also
    report a score that grades the first fenced Python block (or the whole reply
    when it already parses). Everything else is unchanged.
    """
    dest = out / "tolerant"
    shutil.rmtree(dest, ignore_errors=True)
    for folder in out.iterdir():
        if not (folder / "generation.json").exists():
            continue
        target = dest / folder.name
        shutil.copytree(folder, target)
        record = json.loads((target / "generation.json").read_text())
        if record.get("status") != "submitted":
            continue
        source = (target / "submission.py").read_text()
        blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)\n```", source, re.S)
        if blocks:
            source = max(blocks, key=len) + "\n"
        (target / "submission.py").write_text(source)
        record["submission_sha256"] = run.digest(source.encode())
        (target / "generation.json").write_text(json.dumps(record) + "\n")
    return dest


def grade_all(out, label_text="strict"):
    protocol = json.loads((out.parent / "protocol.json" if out.name == "tolerant" else out / "protocol.json").read_text())
    rows = []
    for label in protocol["order"]:
        agent, task, rep, condition = label.split("-")
        rows.append(score.grade((agent, task, int(rep), condition), out, None, None))
    (out / "scores.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"\n{label_text} scoring")
    table = defaultdict(lambda: [0, 0, 0, 0])  # full passes, sessions, checks passed, checks total
    for r in rows:
        cell = table[r["task"], r["condition"]]
        cell[0] += r["passed"] == r["total"]
        cell[1] += 1
        cell[2] += r["passed"]
        cell[3] += r["total"]
    print(f"{'task':<12}{'baseline full':>15}{'skill full':>12}{'baseline checks':>18}{'skill checks':>14}")
    for task in NATIVE:
        b, s = table[task, "baseline"], table[task, "skill"]
        print(f"{task:<12}{b[0]:>9}/{b[1]:<5}{s[0]:>6}/{s[1]:<5}{b[2]:>12}/{b[3]:<5}{s[2]:>8}/{s[3]:<5}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("out", type=lambda p: Path(p).resolve())
    r.add_argument("--reps", type=int, default=5)
    s = sub.add_parser("score")
    s.add_argument("out", type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    configure()
    if args.command == "run":
        generate(args.out, args.reps)
    else:
        grade_all(args.out, "strict (the pilot's frozen rule)")
        grade_all(tolerant_copy(args.out), "format-tolerant (code taken from the reply's fenced block)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
