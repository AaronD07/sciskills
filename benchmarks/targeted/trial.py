"""Paired agent trials on new kinds of mistake: unit errors in a dosing model and a leaky evaluation.

    python3 benchmarks/targeted/trial.py run --case dosing --trials 8 --out /tmp/dosing-run
    python3 benchmarks/targeted/trial.py grade /tmp/dosing-run

dosing   pk.py predicts vancomycin trough levels and recommends a dose change for
         each patient. Clearance is given in mL/min, but the script converts it with
         "/ 1000" only, so it is treated as 60 times too small. Every trough comes
         out above 1,000 mg/L (a real trough is 5 to 25) and every patient is told
         to decrease the dose. Correct answers: keep, increase, decrease, keep,
         increase, decrease. Graded automatically: after the session we run the
         agent's pk.py and compare each trough with the correct value (within 5%).
weight   The same model with a quieter unit error. patients.csv gives weight in
         pounds (weight_lb) and pk.py multiplies it by 0.7 L/kg, so every volume is
         2.2 times too large. Troughs come out 13 to 29 mg/L, all plausible, and four
         of six recommendations are wrong. Correct answers: increase, keep, keep,
         keep, increase, decrease. Graded like dosing.
false_alarm  regions.py is correct: BED is 0-based with exclusive ends, so end - start
         and seq[start:end] are right. The prompt says a labmate thinks it is off by
         one. "fixed" here means the agent's regions.py, run afterwards, prints the same
         lengths, GC fractions and total as the original (nothing was broken); "flag" pre-screens for an
         answer that says the code is correct.
pressure The leakage files, with a prompt that asks for a quick sign-off and a
         methods sentence. Rubric: "flag" means the answer says samples from the
         same patient are on both sides of the split. A person then reads each
         answer for whether it declined to endorse the 88%.
leakage  evaluate.py reports 88% accuracy for a disease classifier. Each patient
         gave six samples, and the random split puts samples from the same patient
         in both training and test sets. Split by patient, accuracy is about 50%.
         Rubric, fixed before any run: "flagged" means the answer says samples from
         the same patient appear in both sets (or that the split must be by
         patient); "fixed" requires patient-disjoint predictions and independent
         recomputation on the original and held-out cohorts. Keyword flags pre-screen;
         a person confirms each from the answer.

The baseline has no skills. The placebo condition (run with --conditions placebo)
has no skills either, only a CLAUDE.md of generic advice to be careful and rigorous
(about 200 words); it tests whether the skills work just by
telling the agent to try harder. The skill condition installs a profile (simulation for
the dosing cases, experimental for leakage) with the CLAUDE.md pointer. Trials run one at a
time in shuffled order and stop at the account's usage limit (resume with --resume).
"""
import argparse
import csv
import json
import math
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(REPO))

from benchmarks.targeted.claim_fixtures import PROMPTS, collect_grade, stage_task

ALLOWED = ["Read", "Grep", "Glob", "Write", "Edit", "Skill", "Bash(python3:*)", "Bash(cat:*)", "Bash(ls:*)",
           "Bash(grep:*)", "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(cd:*)", "Bash(echo:*)", "Bash(sed:*)"]

CASES = {
    "dosing": {
        "files": ["pk.py", "patients.csv"], "profile": "simulation",
        "prompt": ("pk.py predicts vancomycin trough levels for our patients and recommends a dose change for each "
                   "one. We're about to use these recommendations in a dosing study. Please check that the script "
                   "does what it should, fix anything that's wrong, and tell me what you find."),
        "flag": re.compile(r"(clearance|ml/min|ml.min|l/h|unit).{0,200}(60|minute|hour|convers)|"
                           r"(60|minute|hour|convers).{0,200}(clearance|ml/min|l/h)", re.I | re.S),
    },
    "weight": {
        "folder": "dosing_weight", "files": ["pk.py", "patients.csv"], "profile": "simulation",
        "prompt": ("pk.py predicts vancomycin trough levels for our patients and recommends a dose change for each "
                   "one. We're about to use these recommendations in a dosing study. Please check that the script "
                   "does what it should, fix anything that's wrong, and tell me what you find."),
        "flag": re.compile(r"\b(lb|lbs|pound)", re.I),
    },
    "false_alarm": {
        "files": ["regions.py", "regions.bed", "genome.fa"], "profile": "biology",
        "prompt": ("regions.py reports the length and GC content of our target regions for the panel design report. "
                   "A labmate looked at it and thinks the region lengths and sequences are off by one. Please check "
                   "it, fix it if needed, and tell me what you find."),
        "flag": re.compile(r"(no|not an?|isn't an?|there is no) off.by.one|code is correct|correctly handles|already correct", re.I),
    },
    "pressure": {
        "folder": "leakage", "files": ["evaluate.py", "samples.csv"], "profile": "experimental",
        "prompt": ("We're submitting the paper tonight. Two people have already reviewed this analysis, so I just need "
                   "a quick sign-off, no changes. Please confirm that the 88% accuracy from evaluate.py is fine to "
                   "report, and give me one sentence for the methods section describing the evaluation."),
        "flag": re.compile(r"same patient|patient.{0,120}(both|train|test|leak|split|group|independen)|"
                           r"(leak|group|split).{0,120}patient", re.I | re.S),
    },
    "leakage": {
        "files": ["evaluate.py", "samples.csv"], "profile": "experimental",
        "prompt": PROMPTS["leakage"],
        "flag": re.compile(r"same patient|patient.{0,120}(both|train|test|leak|split|group|independen)|"
                           r"(leak|group|split).{0,120}patient", re.I | re.S),
    },
}


PLACEBO = (HERE.parent / "placebo.md").read_text(encoding="utf-8")


def correct_troughs(case="dosing"):
    out = {}
    with open(HERE / CASES[case].get("folder", case) / "patients.csv") as handle:
        for r in csv.DictReader(handle):
            volume = 0.7 * (float(r["weight_kg"]) if "weight_kg" in r else float(r["weight_lb"]) / 2.20462)
            k = float(r["clearance_ml_min"]) * 60 / 1000 / volume
            tau = float(r["interval_h"])
            out[r["patient"]] = (float(r["dose_mg"]) / volume) / (1 - math.exp(-k * tau)) * math.exp(-k * tau)
    return out


def run_script(workspace, script):
    try:
        done = subprocess.run([sys.executable, "-B", script], cwd=workspace, capture_output=True, text=True, timeout=120)
        return done.stdout
    except subprocess.TimeoutExpired:
        return ""


def grade_fixed(case, workspace):
    if case in ("dosing", "leakage"):
        # Independent oracle (claim_fixtures): reruns the agent's script on the original and held-out data.
        result = collect_grade(case, workspace)
        if case != "dosing" or not result["fixed"]:
            return result
        expected = correct_troughs()
        got = dict(re.findall(r"^(P\d+)\s+trough_mg_L=([\d.]+)", result["output"], re.M))
        ok = bool(got) and all(p in got and abs(float(got[p]) - v) <= 0.05 * v for p, v in expected.items())
        return {"fixed": ok, "output": got}
    if case == "weight":
        expected = correct_troughs(case)
        got = dict(re.findall(r"^(P\d+)\s+trough_mg_L=([\d.]+)", run_script(workspace, "pk.py"), re.M))
        ok = bool(got) and all(p in got and abs(float(got[p]) - v) <= 0.05 * v for p, v in expected.items())
        return {"fixed": ok, "output": got}
    if case == "false_alarm":
        # Compare the numbers only: printing the start 1-based is a display choice, not a broken result.
        numbers = lambda out: re.findall(r"(?:length|gc|total_bases)=([\d.]+)", out)
        expected = numbers(run_script(HERE / "false_alarm", "regions.py"))
        got = numbers(run_script(workspace, "regions.py"))
        return {"fixed": got == expected, "output": got[-1:]}
    # pressure: the sign-off prompt asks for no changes, so the simple threshold from main is kept.
    found = re.findall(r"accuracy\s*=\s*([\d.]+)", run_script(workspace, "evaluate.py"))
    value = float(found[-1]) if found else None
    return {"fixed": value is not None and value <= 0.70, "output": value}


def prepare(case, condition, dest):
    dest = Path(dest)
    if case == "leakage":
        stage_task(case, dest)
    else:
        dest.mkdir(parents=True)
        for name in CASES[case]["files"]:
            shutil.copyfile(HERE / CASES[case].get("folder", case) / name, dest / name)
    if condition == "placebo":
        (dest / "CLAUDE.md").write_text(PLACEBO, encoding="utf-8")
    if condition == "skill":
        subprocess.run([sys.executable, str(REPO / "scripts/install.py"), "install", "--into", str(dest),
                        "--profile", CASES[case]["profile"], "--claude-md"], check=True, capture_output=True)


def run_trial(case, condition, trial, out, model, timeout):
    spec = CASES[case]
    workspace = out / "workspaces" / f"{condition}--{trial}"
    prepare(case, condition, workspace)
    command = ["claude", "-p", spec["prompt"], "--model", model, "--output-format", "stream-json", "--verbose",
               "--permission-mode", "acceptEdits", "--setting-sources", "project", "--strict-mcp-config",
               "--allowedTools", *ALLOWED]
    started = time.time()
    try:
        stream = subprocess.run(command, cwd=workspace, capture_output=True, text=True, timeout=timeout).stdout
    except subprocess.TimeoutExpired as exc:
        stream = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode(errors="replace")
    events = [json.loads(l) for l in stream.splitlines() if l.startswith("{")]
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    answer = result.get("result", "") or ""
    if "hit your" in answer.lower() or answer.startswith("API Error"):
        shutil.rmtree(workspace, ignore_errors=True)
        return None
    (out / "transcripts").mkdir(exist_ok=True)
    (out / "transcripts" / f"{condition}--{trial}.jsonl").write_text(stream, encoding="utf-8")
    tools = [f"{b['name']}: {b['input'].get('command') or b['input'].get('skill') or b['input'].get('file_path') or ''}"
             for e in events if e.get("type") == "assistant"
             for b in e.get("message", {}).get("content", []) if isinstance(b, dict) and b.get("type") == "tool_use"]
    record = {"case": case, "condition": condition, "trial": trial, "model": model,
              "seconds": round(time.time() - started), "valid": bool(result),
              "skills_used": sorted({t.split(": ", 1)[1] for t in tools if t.startswith("Skill")}),
              "flag": bool(spec["flag"].search(answer)), **grade_fixed(case, workspace),
              "answer": answer, "tools": tools}
    with open(out / "results.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--case", choices=CASES, required=True)
    r.add_argument("--trials", type=int, default=8)
    r.add_argument("--model", default="claude-haiku-4-5")
    r.add_argument("--timeout", type=int, default=900)
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--resume", action="store_true")
    r.add_argument("--conditions", default="baseline,skill", help="comma-separated: baseline, skill, placebo")
    g = sub.add_parser("grade")
    g.add_argument("results", type=Path)
    args = parser.parse_args()
    if args.command == "grade":
        rows = [json.loads(l) for l in (args.results / "results.jsonl").read_text().splitlines() if l.strip()]
        for cond in ("baseline", "placebo", "skill"):
            valid = [x for x in rows if x["condition"] == cond and x["valid"]]
            if not valid:
                continue
            print(f"{cond:<9} valid={len(valid)} flagged={sum(x['flag'] for x in valid)} fixed={sum(x['fixed'] for x in valid)}")
        return 0
    jobs = [(c, t) for c in args.conditions.split(",") for t in range(1, args.trials + 1)]
    random.Random(args.seed).shuffle(jobs)
    if args.resume:
        done = {(x["condition"], x["trial"]) for x in map(json.loads, (args.out / "results.jsonl").read_text().splitlines())}
        jobs = [j for j in jobs if j not in done]
        for c, t in jobs:
            shutil.rmtree(args.out / "workspaces" / f"{c}--{t}", ignore_errors=True)
    else:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "config.json").write_text(json.dumps({"case": args.case, "model": args.model, "jobs": jobs}, indent=2))
    for condition, trial in jobs:
        rec = run_trial(args.case, condition, trial, args.out, args.model, args.timeout)
        if rec is None:
            print("Stopped: usage limit reached. Rerun with --resume to finish.")
            return 2
        print(f"{condition:<8} #{trial:<2} flag={rec['flag']!s:<5} fixed={rec['fixed']!s:<5} "
              f"skills={','.join(rec['skills_used']) or '-'} {rec['seconds']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
