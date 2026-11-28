"""Check SLURM batch scripts for common mistakes before they waste queue time.

    python3 slurm_lint.py job.sh [more.sh ...] [--json]

Rules:
  ignored-directive  #SBATCH lines after the first command are silently ignored
  no-time            no --time: the job gets the partition default, which may be short or very long
  no-memory          no --mem, --mem-per-cpu or --mem-per-gpu: the default may be tiny
  array-log-clash    an array job's --output or --error lacks %a or %A, so tasks overwrite one log
  array-unused       --array is set but SLURM_ARRAY_TASK_ID is never used, so every task does the same work
  thread-mismatch    --cpus-per-task is set but OMP_NUM_THREADS (or similar) is unset, or set to
                     a different number, so threaded libraries use too many or too few cores
  no-fail-fast       no `set -e` (or `set -euo pipefail`): a failed step lets the job continue
  buffered-python    `python` without -u or PYTHONUNBUFFERED: logs appear late or are lost if the job is killed

It checks the script text only; it does not know your cluster's limits.
Standard library only.
"""
import argparse
import json
from pathlib import Path
import re
import sys

DIRECTIVE = re.compile(r"^#SBATCH\s+(.*)$")
THREAD_VARS = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")


def parse_options(text):
    """{option: value} from #SBATCH lines, normalizing short flags."""
    short = {"-t": "--time", "-o": "--output", "-e": "--error", "-a": "--array", "-c": "--cpus-per-task",
             "-n": "--ntasks", "-N": "--nodes", "-p": "--partition", "-J": "--job-name", "-G": "--gpus"}
    options = {}
    for line in text.splitlines():
        match = DIRECTIVE.match(line.strip())
        if not match:
            continue
        for token in re.findall(r"(--?[\w-]+)(?:[=\s]+([^\s#]+))?", match.group(1)):
            flag, value = token
            options[short.get(flag, flag)] = value
    return options


def lint(path):
    text = Path(path).read_text(encoding="utf-8")
    lines = text.splitlines()
    findings = []

    def add(rule, severity, message, line=None):
        findings.append({"file": str(path), "line": line, "rule": rule, "severity": severity, "message": message})

    first_command = None
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if number == 1 and stripped.startswith("#!"):
            continue
        if stripped.startswith("#SBATCH") and first_command:
            add("ignored-directive", "error",
                f"#SBATCH after the first command (line {first_command}) is ignored by SLURM; move it up", number)
        elif stripped and not stripped.startswith("#") and first_command is None:
            first_command = number

    # SLURM reads #SBATCH lines only up to the first command; later ones do not count.
    honored = lines if first_command is None else lines[:first_command - 1]
    options = parse_options("\n".join(honored))
    if "--time" not in options:
        add("no-time", "warning", "no --time limit; set one a little above the expected run time")
    if not any(k in options for k in ("--mem", "--mem-per-cpu", "--mem-per-gpu")):
        add("no-memory", "warning", "no memory request (--mem); the cluster default may be far too small")
    if "--array" in options:
        for key in ("--output", "--error"):
            value = options.get(key)
            if value and not re.search(r"%[aA]", value):
                add("array-log-clash", "error", f"{key}={value} has no %a or %A, so array tasks overwrite one log file")
        body = "\n".join(l for l in lines if not l.strip().startswith("#"))
        if "SLURM_ARRAY_TASK_ID" not in body:
            add("array-unused", "warning", "--array is set but SLURM_ARRAY_TASK_ID is never used: every task runs the same thing")
    cpus = options.get("--cpus-per-task")
    if cpus:
        settings = {var: re.search(rf"\b{var}=(\S+)", text) for var in THREAD_VARS}
        set_values = {var: m.group(1).strip("\"'") for var, m in settings.items() if m}
        if not set_values:
            add("thread-mismatch", "warning",
                f"--cpus-per-task={cpus} but OMP_NUM_THREADS is never set; "
                "use export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK")
        for var, value in set_values.items():
            if value.isdigit() and value != cpus:
                add("thread-mismatch", "warning", f"{var}={value} but --cpus-per-task={cpus}")
    if not re.search(r"^\s*set\s+-[a-z]*e", text, re.M):
        add("no-fail-fast", "info", "no `set -e`; add `set -euo pipefail` so a failed step stops the job")
    if re.search(r"^\s*(?:srun\s+)?python3?\s+(?!-u)", text, re.M) and "PYTHONUNBUFFERED" not in text:
        add("buffered-python", "info", "python runs buffered; use `python -u` or export PYTHONUNBUFFERED=1 to see logs live")
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scripts", nargs="+", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    findings = []
    for script in args.scripts:
        if not script.is_file():
            parser.error(f"{script} is not a file")
        findings += lint(script)
    if args.json:
        print(json.dumps(findings, indent=2))
    else:
        for f in findings:
            where = f"{f['file']}" + (f":{f['line']}" if f["line"] else "")
            print(f"{where} [{f['rule']}, {f['severity']}] {f['message']}")
        print(f"{len(findings)} finding(s). Check your cluster's documentation for its limits and defaults.")
    return 1 if any(f["severity"] == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
