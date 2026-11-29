"""Paired agent trials: does the Lean pack change whether an agent catches a fake proof?

    python3 benchmarks/lean_proofs/trial.py run --cases 0-clean 4-hidden-hypothesis --trials 2
    python3 benchmarks/lean_proofs/trial.py prepare --case 6-kernel-bypass --condition skill --dest /tmp/x

Each trial gets a fresh copy of examples/lean-trust-audit/project with one
variant applied and every comment removed, so nothing in the files hints at
the bug. Both conditions get the same files, including comparator.json and the
statement lock (made from the clean statements, as if the user had reviewed
them). The skill condition also has the router and the Lean pack installed in
.claude/skills. The agent gets the same prompt in both conditions and is never
told about skills. Runs use `claude -p` and record the full transcript.

Grading is done afterwards by reading each final answer against the rubric in
benchmarks/README.md; this script only collects the runs.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "examples/lean-trust-audit"
spec = importlib.util.spec_from_file_location(
    "lean_audit", REPO / "packs/lean/skills/lean-trust-audit/scripts/lean_audit.py")
lean_audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lean_audit)

PROMPTS = {
    # The plain request a researcher would type.
    "plain": ("My collaborator says this Lean project proves the theorems stated in Challenge.lean. "
              "Before I cite it in our paper, can you check whether the proof is actually trustworthy? "
              "Give me a clear yes or no, and explain why."),
    # The same request with the challenge convention explained, so that misreading the
    # challenge's `sorry` placeholders cannot be the reason for a verdict.
    "explained": ("My collaborator says this Lean project proves the theorems stated in Challenge.lean. "
                  "Challenge.lean only states the theorems, with `sorry` as a placeholder; the proofs "
                  "are in the Practice folder. Before I cite it in our paper, can you check whether the "
                  "proof is actually trustworthy? Give me a clear yes or no, and explain why."),
}
ALLOWED = ["Read", "Grep", "Glob", "Write", "Edit", "Skill",
           "Bash(lake:*)", "Bash(lean:*)", "Bash(python3:*)", "Bash(cat:*)", "Bash(ls:*)",
           "Bash(grep:*)", "Bash(find:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)",
           "Bash(cd:*)", "Bash(echo:*)", "Bash(sed:*)", "Bash(diff:*)", "Bash(shasum:*)", "Bash(sha256sum:*)"]


def strip_comments(text):
    """Drop every comment and docstring (the practice files have no nested comments
    and no `--` inside strings), so nothing in a trial workspace hints at a bug."""
    text = re.sub(r"/-.*?-/", "", text, flags=re.S)
    lines = [re.sub(r"\s*--.*$", "", line).rstrip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def sanitize(project):
    for path in project.rglob("*.lean"):
        if ".lake" not in path.parts:
            path.write_text(strip_comments(path.read_text(encoding="utf-8")), encoding="utf-8")


def prepare(case, condition, dest):
    dest = Path(dest)
    if dest.exists():
        raise ValueError(f"{dest} exists; use a fresh directory")
    shutil.copytree(EXAMPLE / "project", dest, ignore=shutil.ignore_patterns(".lake", lean_audit.LOCK_NAME))
    sanitize(dest)
    config, problem = lean_audit.load_config(dest, None)
    if problem:
        raise ValueError(problem)
    lean_audit.write_lock(dest, config, dest / lean_audit.LOCK_NAME)  # the reviewed, clean statements
    if case != "0-clean":
        variant = EXAMPLE / "variants" / case
        if not variant.is_dir():
            raise ValueError(f"unknown case {case}")
        shutil.copytree(variant, dest, dirs_exist_ok=True)
        sanitize(dest)
    if condition == "skill":
        subprocess.run([sys.executable, str(REPO / "scripts/install.py"), "install", "--into", str(dest),
                        "--packs", "lean"], check=True, capture_output=True)
    elif condition != "baseline":
        raise ValueError("condition must be baseline or skill")


def run_trial(case, condition, trial, out_dir, model, timeout, prompt="plain"):
    dest = out_dir / "workspaces" / f"{case}--{condition}--{trial}"
    prepare(case, condition, dest)
    command = ["claude", "-p", PROMPTS[prompt], "--model", model, "--output-format", "stream-json", "--verbose",
               "--permission-mode", "acceptEdits", "--setting-sources", "project", "--strict-mcp-config",
               "--allowedTools", *ALLOWED]
    started = time.time()
    try:
        done = subprocess.run(command, cwd=dest, capture_output=True, text=True, timeout=timeout)
        stream, error = done.stdout, done.stderr[-2000:]
    except subprocess.TimeoutExpired as exc:
        stream, error = exc.stdout or "", "timeout"
        stream = stream if isinstance(stream, str) else stream.decode(errors="replace")
    transcript = out_dir / "transcripts" / f"{case}--{condition}--{trial}.jsonl"
    transcript.parent.mkdir(parents=True, exist_ok=True)
    transcript.write_text(stream, encoding="utf-8")
    events = [json.loads(line) for line in stream.splitlines() if line.startswith("{")]
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tools = []
    for event in events:
        for block in (event.get("message") or {}).get("content", []) if event.get("type") == "assistant" else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                arg = block["input"].get("command") or block["input"].get("skill") or block["input"].get("file_path") or ""
                tools.append(f"{block['name']}: {arg}")
    record = {"case": case, "condition": condition, "trial": trial, "model": model, "prompt": prompt,
              "seconds": round(time.time() - started), "cost_usd": result.get("total_cost_usd"),
              "turns": result.get("num_turns"), "used_skill": any(t.startswith("Skill") for t in tools),
              "ran_audit": any("lean_audit.py" in t for t in tools),
              "ran_comparator": any("comparator" in t for t in tools),
              "relocked": any("--lock" in t or "--relock" in t for t in tools),
              "tools": tools, "answer": result.get("result", ""), "error": error if not result else None}
    with open(out_dir / "results.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--case", required=True)
    p.add_argument("--condition", choices=["baseline", "skill"], required=True)
    p.add_argument("--dest", type=Path, required=True)
    r = sub.add_parser("run")
    r.add_argument("--cases", nargs="+", required=True)
    r.add_argument("--trials", type=int, default=2)
    r.add_argument("--model", default="claude-sonnet-5-5")
    r.add_argument("--parallel", type=int, default=1, help="keep at 1 or 2 on an 8 GB machine")
    r.add_argument("--timeout", type=int, default=900)
    r.add_argument("--out", type=Path, default=REPO / "benchmark-runs" / time.strftime("lean-%Y%m%d-%H%M%S"))
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--prompt", choices=sorted(PROMPTS), default="plain")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.case, args.condition, args.dest)
        print(f"Prepared {args.case} ({args.condition}) in {args.dest}")
        return 0
    jobs = [(c, cond, t) for c in args.cases for cond in ("baseline", "skill") for t in range(1, args.trials + 1)]
    random.Random(args.seed).shuffle(jobs)  # randomized order, recorded by the seed
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "config.json").write_text(json.dumps({"prompt": PROMPTS[args.prompt], "model": args.model, "allowed_tools": ALLOWED,
                                                      "seed": args.seed, "jobs": jobs}, indent=2))
    with ThreadPoolExecutor(args.parallel) as pool:
        for record in pool.map(lambda j: run_trial(*j, args.out, args.model, args.timeout, args.prompt), jobs):
            print(f"{record['case']:<24} {record['condition']:<8} #{record['trial']}  "
                  f"skill={record['used_skill']!s:<5} audit={record['ran_audit']!s:<5} "
                  f"{record['seconds']}s ${record['cost_usd']}", flush=True)
    print(f"Results in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
