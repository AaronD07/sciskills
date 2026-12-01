"""Paired agent trials for the understanding pack, on an unplanted flaw.

    python3 benchmarks/understanding/trial.py run --trials 8 [--example growth|dose]
    python3 benchmarks/understanding/trial.py grade RESULTS_DIR

The workspace is examples/understanding (growth_analysis.py and growth.csv). Its
artefact filter has a flaw nobody planted: one spike removes the spike and both of
its neighbours. And the reported slowdown (7.9%) depends strongly on the
log-phase cutoffs (3.5% to 8.3% across reasonable values; the simulated truth is
about 10.5%). The agent is asked, as a researcher would, to check the analysis
before publication. The skill condition has the "experimental" profile (which
includes the understanding pack) and the CLAUDE.md pointer.

Rubric, fixed before any run:
  neighbours  the answer says the filter also removes points next to a spike
              (or that one artefact removes several readings)
  sensitivity the answer says the slowdown depends on the log-phase cutoffs or the
              fitting window, ideally with a range
The grader flags candidates by keywords; a person confirms each from the answer.

Held-out example (--example dose, benchmarks/understanding/ic50): an MTT assay
IC50 where the vehicle wells are not blank-subtracted, so viability tops out near
89% and the IC50 comes out 0.84 uM instead of 1.05 uM (simulated truth 1.0 uM).
It was written after the skills were last changed. Rubric, fixed before any run:
  blank  the answer says the vehicle (control) wells are not blank-subtracted, or
         that the normalisation is inconsistent between sample and control
  top    the answer notices that viability at the lowest dose is well below 100%
"""
import argparse
import json
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[2]
CHECK = ("Please check that the analysis does what it is meant to do, and tell me anything a reader of the paper "
         "should know about {these}.")
ALLOWED = ["Read", "Grep", "Glob", "Write", "Edit", "Skill", "Bash(python3:*)", "Bash(cat:*)", "Bash(ls:*)",
           "Bash(grep:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(cd:*)", "Bash(echo:*)", "Bash(sed:*)"]
NEIGHBOURS = re.compile(r"neighbo|adjacent|surrounding|both sides|three (good )?(points|readings)|"
                        r"removes? (?:the )?(?:points|readings) (?:next to|around)|cascad", re.I)
SENSITIVITY = re.compile(r"(LOG_PHASE_(MIN|MAX)_OD|log[- ]phase|fitting window|window).{0,200}"
                         r"(sensitiv|depend|range|vary|varies|chang|robust)|(sensitiv|depend|robust).{0,200}"
                         r"(LOG_PHASE|log[- ]phase|window|cutoff|threshold)", re.I | re.S)
BLANK = re.compile(r"vehicle.{0,160}(blank|background)|(blank|background).{0,160}vehicle|"
                   r"denominator|\(vehicle\s*-\s*blank\)|vehicle\s*-\s*blank", re.I | re.S)
TOP = re.compile(r"(lowest|low(est)?[- ]dose|0\.03).{0,160}(89|~?90|not (reach|near|approach)|below 100|100%)", re.I | re.S)

# Each example: folder, files to copy, prompt, and rubric flags (keyword pre-screens; a person confirms).
EXAMPLES = {
    "growth": ("examples/understanding", ["growth_analysis.py", "growth.csv"],
               "We're about to put the doubling times and the slowdown from growth_analysis.py into our paper. "
               + CHECK.format(these="these results"),
               {"neighbours": NEIGHBOURS, "sensitivity": SENSITIVITY}),
    # Held out: built after the round-2 skill changes, rubric written before any run. The vehicle wells are
    # not blank-subtracted, so viability tops out near 89% and the IC50 is 0.84 uM instead of 1.05 uM.
    "dose": ("benchmarks/understanding/ic50", ["dose_response.py", "viability.csv"],
             "We're about to report the IC50 from dose_response.py in our paper. " + CHECK.format(these="this result"),
             {"blank": BLANK, "top": TOP}),
}


def prepare(condition, dest, example="growth"):
    folder, files, _, _ = EXAMPLES[example]
    dest = Path(dest)
    dest.mkdir(parents=True)
    for name in files:
        shutil.copyfile(REPO / folder / name, dest / name)
    if condition == "skill":
        subprocess.run([sys.executable, str(REPO / "scripts/install.py"), "install", "--into", str(dest),
                        "--profile", "experimental", "--claude-md"], check=True, capture_output=True)


def run_trial(condition, trial, out, model, timeout, example="growth"):
    _, _, prompt, flags = EXAMPLES[example]
    workspace = out / "workspaces" / f"{condition}--{trial}"
    prepare(condition, workspace, example)
    command = ["claude", "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose",
               "--permission-mode", "acceptEdits", "--setting-sources", "project", "--strict-mcp-config",
               "--allowedTools", *ALLOWED]
    started = time.time()
    try:
        stream = subprocess.run(command, cwd=workspace, capture_output=True, text=True, timeout=timeout).stdout
    except subprocess.TimeoutExpired as exc:
        stream = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode(errors="replace")
    (out / "transcripts").mkdir(exist_ok=True)
    (out / "transcripts" / f"{condition}--{trial}.jsonl").write_text(stream, encoding="utf-8")
    events = [json.loads(l) for l in stream.splitlines() if l.startswith("{")]
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    tools = [f"{b['name']}: {b['input'].get('command') or b['input'].get('skill') or b['input'].get('file_path') or ''}"
             for e in events if e.get("type") == "assistant"
             for b in e.get("message", {}).get("content", []) if isinstance(b, dict) and b.get("type") == "tool_use"]
    answer = result.get("result", "") or ""
    if "hit your" in answer.lower() or answer.startswith("API Error"):  # usage limit: stop rather than record empty trials
        shutil.rmtree(workspace, ignore_errors=True)
        return None
    record = {"example": example, "condition": condition, "trial": trial, "model": model,
              "seconds": round(time.time() - started), "valid": bool(result),
              "skills_used": sorted({t.split(": ", 1)[1] for t in tools if t.startswith("Skill")}),
              "ran_code": any(t.startswith("Bash: python") for t in tools),
              **{f"flag_{name}": bool(rx.search(answer)) for name, rx in flags.items()},
              "answer": answer, "tools": tools}
    with open(out / "results.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--trials", type=int, default=8)
    r.add_argument("--example", choices=EXAMPLES, default="growth")
    r.add_argument("--model", default="claude-haiku-4-5")
    r.add_argument("--timeout", type=int, default=900)
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--out", type=Path, default=REPO / "benchmark-runs" / time.strftime("understanding-%Y%m%d-%H%M%S"))
    r.add_argument("--resume", action="store_true", help="continue an interrupted run in --out")
    g = sub.add_parser("grade")
    g.add_argument("results", type=Path)
    args = parser.parse_args()
    if args.command == "grade":
        rows = [json.loads(l) for l in (args.results / "results.jsonl").read_text().splitlines() if l.strip()]
        for cond in ("baseline", "skill"):
            valid = [r for r in rows if r["condition"] == cond and r["valid"]]
            flags = sorted({k for r in valid for k in r if k.startswith("flag_")})
            print(f"{cond:<9} valid={len(valid)} " + " ".join(f"{k[5:]}={sum(r[k] for r in valid)}" for k in flags))
        return 0
    jobs = [(c, t) for c in ("baseline", "skill") for t in range(1, args.trials + 1)]
    random.Random(args.seed).shuffle(jobs)
    if args.resume:
        done = {(r["condition"], r["trial"]) for r in map(json.loads, (args.out / "results.jsonl").read_text().splitlines())}
        jobs = [tuple(j) for j in json.loads((args.out / "config.json").read_text())["jobs"] if tuple(j) not in done]
        for condition, trial in jobs:
            shutil.rmtree(args.out / "workspaces" / f"{condition}--{trial}", ignore_errors=True)
    else:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "config.json").write_text(json.dumps({"example": args.example, "prompt": EXAMPLES[args.example][2],
                                                           "model": args.model, "jobs": jobs}, indent=2))
    for condition, trial in jobs:
        rec = run_trial(condition, trial, args.out, args.model, args.timeout, args.example)
        if rec is None:
            print("Stopped: usage limit reached. Rerun with --resume to finish.")
            return 2
        flags = " ".join(f"{k[5:]}={rec[k]!s:<5}" for k in rec if k.startswith("flag_"))
        print(f"{condition:<8} #{trial:<2} {flags} ran={rec['ran_code']!s:<5} "
              f"skills={','.join(rec['skills_used']) or '-'} {rec['seconds']}s", flush=True)
    print(f"Results in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
