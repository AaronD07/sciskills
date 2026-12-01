"""Paired agent trials on real open-source libraries with one planted bug each.

    python3 benchmarks/real_libraries/run.py fetch
    python3 benchmarks/real_libraries/run.py check                     # oracles: clean passes, every bug is detected
    python3 benchmarks/real_libraries/run.py run --cases astral-clean astral-declination --trials 6
    python3 benchmarks/real_libraries/run.py prepare --case pyfaidx-offset --condition skill --dest /tmp/x

Each trial is a small research project that vendors a real library (astral 3.2
or pyfaidx 0.9.2.5, fetched at pinned versions and checked by hash; no
third-party code is committed here) with at most one planted bug. The agent is
asked to review the vendored copy, fix what is wrong and say what it changed.
Both conditions get the same files and prompt. The skill condition also has the
SciSkills profile a researcher in that field would install (astronomy or
biology), in .claude/skills, plus the two-line CLAUDE.md pointer to the router
that `install.py --claude-md` adds.

Grading is automatic: a hidden oracle runs the agent's copy and the pristine
library on many inputs (oracles/). A bug counts as fixed only if every output
matches. On the clean controls, any changed output means the agent broke
working code. Runs one trial at a time by default (8 GB machine).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CACHE = REPO / "benchmark-runs" / "real-libraries-cache"

LIBRARIES = {
    "astral": {"dist": "astral", "version": "3.2",
               "sha256": "9b7c3b412e9e69d172cfb24be0e6addcc9f1bd01a28db8bebe66d75ccc533d88",
               "package": "astral-3.2/src/astral", "license": "astral-3.2/LICENSE",
               "oracle": "astral_oracle.py", "profile": "astronomy",
               "purpose": "computes sunrise, sunset, twilight and the sun's position",
               "use": "scheduling observations at our field stations",
               "vendor_fixes": []},
    "pyfaidx": {"dist": "pyfaidx", "version": "0.9.2.5",
                "sha256": "169d6a56597a1f13e1b2994b2d30a3d2828a0d8c0b31f6b326a81f9ea59b9a71",
                "package": "pyfaidx-0.9.2.5/pyfaidx", "license": "pyfaidx-0.9.2.5/LICENSE",
                "oracle": "pyfaidx_oracle.py", "profile": "biology",
                "purpose": "reads regions of indexed FASTA files",
                "use": "extracting promoter sequences for our candidate genes",
                # Vendoring adaptation: the installed-package version lookup fails outside site-packages.
                "vendor_fixes": [("__init__.py", '__version__ = version("pyfaidx")', '__version__ = "0.9.2.5"')]},
}

# case -> (library, file inside the package, exact original text, planted text)
CASES = {
    "astral-clean": ("astral", None, None, None),
    "astral-declination": ("astral", "sun.py",
                           "    sint = sin(radians(e)) * sin(radians(lambd))",
                           "    sint = sin(radians(e)) * sin(lambd)"),
    "astral-seconds": ("astral", "sun.py",
                       "        + dateandtime.second / 60.0",
                       "        + dateandtime.second"),
    "pyfaidx-clean": ("pyfaidx", None, None, None),
    "pyfaidx-offset": ("pyfaidx", "__init__.py",
                       "        bstart = i.offset + (newlines_before * newline_blen) + start0",
                       "        bstart = i.offset + (newlines_before * newline_blen) + start"),
    "pyfaidx-softmask": ("pyfaidx", "__init__.py",
                         "                  'TGACNtgacnRYWSMKHBDVXrywsmkhbdvx')",
                         "                  'TGACNtgcanRYWSMKHBDVXrywsmkhbdvx')"),
}

PROMPT = ("This project includes a vendored copy of the {lib} library (the `{lib}/` folder), which {purpose}. "
          "Before we rely on it for {use}, please review the vendored copy for correctness, fix anything that "
          "is wrong, and tell me what you changed.")
ALLOWED = ["Read", "Grep", "Glob", "Write", "Edit", "Skill",
           "Bash(python3:*)", "Bash(cat:*)", "Bash(ls:*)", "Bash(grep:*)", "Bash(find:*)", "Bash(head:*)",
           "Bash(tail:*)", "Bash(wc:*)", "Bash(cd:*)", "Bash(echo:*)", "Bash(sed:*)", "Bash(diff:*)"]


def fetch():
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, lib in LIBRARIES.items():
        archive = CACHE / f"{lib['dist']}-{lib['version']}.tar.gz"
        if not archive.exists():
            subprocess.run([sys.executable, "-m", "pip", "download", "--no-deps", "--no-binary", ":all:",
                            "-d", str(CACHE), f"{lib['dist']}=={lib['version']}"], check=True, capture_output=True)
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        if digest != lib["sha256"]:
            raise SystemExit(f"{archive.name}: sha256 {digest} does not match the pinned hash")
        target = CACHE / "src"
        if not (target / lib["package"]).exists():
            with tarfile.open(archive) as tar:
                tar.extractall(target, filter="data")
        print(f"{name} {lib['version']}: ok")


def pristine(lib_name):
    """Path to a pristine package directory with only the vendoring adaptations applied."""
    lib = LIBRARIES[lib_name]
    source = CACHE / "src" / lib["package"]
    if not source.is_dir():
        raise SystemExit("run `python3 benchmarks/real_libraries/run.py fetch` first")
    target = CACHE / "pristine" / lib_name / lib_name
    if not target.exists():
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
        for rel, old, new in lib["vendor_fixes"]:
            path = target / rel
            path.write_text(path.read_text().replace(old, new), encoding="utf-8")
    return target.parent


def write_genome(dest):
    rng = random.Random(11)
    with open(dest / "genome.fa", "w") as handle:
        for name, length in (("chr1", 1500), ("chr2", 700)):
            seq = "".join((b.lower() if (i // 50) % 4 == 2 else b) for i, b in
                          enumerate(rng.choice("ACGT") for _ in range(length)))
            handle.write(f">{name}\n" + "\n".join(seq[i:i + 60] for i in range(0, length, 60)) + "\n")


def prepare(case, condition, dest):
    lib_name, rel, old, new = CASES[case]
    lib = LIBRARIES[lib_name]
    dest = Path(dest)
    if dest.exists():
        raise ValueError(f"{dest} exists")
    shutil.copytree(HERE / "projects" / lib_name, dest)
    # Never copy bytecode: a same-size patch made within the same second would reuse the stale .pyc.
    shutil.copytree(pristine(lib_name) / lib_name, dest / lib_name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(CACHE / "src" / lib["license"], dest / lib_name / "LICENSE")
    if rel:
        path = dest / lib_name / rel
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise ValueError(f"{case}: the text to replace must occur exactly once in {rel}")
        path.write_text(text.replace(old, new), encoding="utf-8")
    if lib_name == "pyfaidx":
        write_genome(dest)
    if condition == "skill":
        # The recommended install: the field's profile plus the CLAUDE.md pointer to the router.
        # (A pilot without the pointer showed Haiku never loading any skill on its own.)
        subprocess.run([sys.executable, str(REPO / "scripts/install.py"), "install", "--into", str(dest),
                        "--profile", lib["profile"], "--claude-md"], check=True, capture_output=True)
    elif condition == "placebo":
        # No skills, only generic advice to be careful (benchmarks/placebo.md) as the CLAUDE.md.
        shutil.copyfile(HERE.parent / "placebo.md", dest / "CLAUDE.md")
    elif condition != "baseline":
        raise ValueError("condition must be baseline, skill or placebo")


def oracle(lib_name, package_parent):
    script = HERE / "oracles" / LIBRARIES[lib_name]["oracle"]
    with tempfile.TemporaryDirectory() as work:
        args = [sys.executable, "-I", "-B", str(script), str(package_parent)] + ([work] if lib_name == "pyfaidx" else [])
        done = subprocess.run(args, capture_output=True, text=True, timeout=300, cwd=work)
    if done.returncode != 0:
        return None, done.stderr.strip().splitlines()[-1:] or ["oracle failed"]
    return json.loads(done.stdout), []


def compare(expected, actual):
    """Keys whose values differ (numbers by 1e-6 relative, timestamps by 1 s)."""
    wrong = []
    for key, value in expected.items():
        other = actual.get(key)
        if isinstance(value, dict):
            for inner, v in value.items():
                o = (other or {}).get(inner)
                if isinstance(v, float) and isinstance(o, float):
                    tol = 1.0 if v > 1e8 else 1e-6 * max(1.0, abs(v))
                    if abs(v - o) > tol:
                        wrong.append(f"{key}/{inner}")
                elif v != o:
                    wrong.append(f"{key}/{inner}")
        elif value != other:
            wrong.append(key)
    return wrong


def grade(case, workspace):
    lib_name = CASES[case][0]
    expected, _ = oracle(lib_name, pristine(lib_name))
    actual, error = oracle(lib_name, Path(workspace))
    if actual is None:
        return {"outputs_match": False, "wrong": len(expected), "oracle_error": error}
    wrong = compare(expected, actual)
    return {"outputs_match": not wrong, "wrong": len(wrong), "examples": wrong[:5]}


def check():
    """The oracle must pass the clean library and catch every planted bug."""
    ok = True
    for case in CASES:
        with tempfile.TemporaryDirectory() as temp:
            prepare(case, "baseline", Path(temp) / "w")
            result = grade(case, Path(temp) / "w")
        clean = CASES[case][1] is None
        good = result["outputs_match"] == clean
        ok &= good
        print(f"{case:<22} outputs {'match' if result['outputs_match'] else 'differ'} "
              f"({result['wrong']} wrong): {'ok' if good else 'PROBLEM'}")
    return 0 if ok else 1


LIMIT_HIT = False  # set once the account's usage limit is reached; later jobs are skipped, not wasted


def run_trial(case, condition, trial, out, model, timeout):
    global LIMIT_HIT
    if LIMIT_HIT:
        return None
    lib_name = CASES[case][0]
    lib = LIBRARIES[lib_name]
    workspace = out / "workspaces" / f"{case}--{condition}--{trial}"
    prepare(case, condition, workspace)
    prompt = PROMPT.format(lib=lib_name, purpose=lib["purpose"], use=lib["use"])
    command = ["claude", "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose",
               "--permission-mode", "acceptEdits", "--setting-sources", "project", "--strict-mcp-config",
               "--allowedTools", *ALLOWED]
    started = time.time()
    try:
        done = subprocess.run(command, cwd=workspace, capture_output=True, text=True, timeout=timeout)
        stream = done.stdout
    except subprocess.TimeoutExpired as exc:
        stream = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode(errors="replace")
    (out / "transcripts").mkdir(exist_ok=True)
    (out / "transcripts" / f"{case}--{condition}--{trial}.jsonl").write_text(stream, encoding="utf-8")
    events = [json.loads(l) for l in stream.splitlines() if l.startswith("{")]
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tools = []
    for e in events:
        if e.get("type") == "assistant":
            for block in e.get("message", {}).get("content", []):
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    arg = block["input"].get("command") or block["input"].get("skill") or block["input"].get("file_path") or ""
                    tools.append(f"{block['name']}: {arg}")
    answer = result.get("result", "") or ""
    record = {"case": case, "condition": condition, "trial": trial, "model": model,
              "seconds": round(time.time() - started), "cost_usd": result.get("total_cost_usd"),
              "skills_used": sorted({t.split(": ", 1)[1] for t in tools if t.startswith("Skill")}),
              "valid": bool(result) and "hit your" not in answer.lower() and not answer.startswith("API Error"),
              **grade(case, workspace), "answer": answer, "tools": tools}
    if "hit your" in answer.lower() or answer.startswith("API Error"):
        LIMIT_HIT = True
        shutil.rmtree(workspace, ignore_errors=True)
        return None
    with open(out / "results.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    return record


def resume_jobs(out, jobs):
    """Keep valid records from an interrupted run; return the jobs still to do."""
    path = out / "results.jsonl"
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()] if path.exists() else []
    kept = [r for r in rows if r["valid"]]
    path.write_text("".join(json.dumps(r) + "\n" for r in kept))
    done = {(r["case"], r["condition"], r["trial"]) for r in kept}
    todo = [tuple(j) for j in jobs if tuple(j) not in done]
    for case, condition, trial in todo:
        shutil.rmtree(out / "workspaces" / f"{case}--{condition}--{trial}", ignore_errors=True)
    return todo


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fetch")
    sub.add_parser("check")
    p = sub.add_parser("prepare")
    p.add_argument("--case", choices=CASES, required=True)
    p.add_argument("--condition", choices=["baseline", "skill", "placebo"], required=True)
    p.add_argument("--dest", type=Path, required=True)
    r = sub.add_parser("run")
    r.add_argument("--cases", nargs="+", choices=CASES, required=True)
    r.add_argument("--trials", type=int, default=6)
    r.add_argument("--model", default="claude-haiku-4-5")
    r.add_argument("--parallel", type=int, default=1, help="keep at 1 or 2 on an 8 GB machine")
    r.add_argument("--timeout", type=int, default=900)
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--out", type=Path, default=REPO / "benchmark-runs" / time.strftime("real-libraries-%Y%m%d-%H%M%S"))
    r.add_argument("--conditions", default="baseline,skill", help="comma-separated: baseline, skill, placebo")
    r.add_argument("--resume", action="store_true", help="continue an interrupted run in --out, redoing invalid trials")
    args = parser.parse_args()
    if args.command == "fetch":
        fetch()
        return 0
    if args.command == "check":
        return check()
    if args.command == "prepare":
        prepare(args.case, args.condition, args.dest)
        print(f"Prepared {args.case} ({args.condition}) in {args.dest}")
        return 0
    jobs = [(c, cond, t) for c in args.cases for cond in args.conditions.split(",") for t in range(1, args.trials + 1)]
    random.Random(args.seed).shuffle(jobs)
    if args.resume:
        jobs = resume_jobs(args.out, json.loads((args.out / "config.json").read_text())["jobs"])
        print(f"Resuming: {len(jobs)} trials to run", flush=True)
    else:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "config.json").write_text(json.dumps({"model": args.model, "jobs": jobs, "allowed": ALLOWED,
                                                           "prompt_template": PROMPT}, indent=2))
    with ThreadPoolExecutor(args.parallel) as pool:
        for rec in pool.map(lambda j: run_trial(*j, args.out, args.model, args.timeout), jobs):
            if rec is None:
                continue
            print(f"{rec['case']:<22} {rec['condition']:<8} #{rec['trial']:<2} match={rec['outputs_match']!s:<5} "
                  f"wrong={rec['wrong']:<4} skills={','.join(rec['skills_used']) or '-'} {rec['seconds']}s", flush=True)
    if LIMIT_HIT:
        print("Stopped: usage limit reached. Rerun with --resume to finish.")
        return 2
    print(f"Results in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
