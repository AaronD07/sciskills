"""Claude Code Stop hook: do not let the agent claim a Lean proof is done without a passing audit.

Configured by `scripts/install.py install --hooks`. When the agent is about to
finish, this reads its last message. If the message claims a proof is proved,
verified or trustworthy, and the project has a comparator.json, the hook
requires a lean_audit.py report (saved in .lake/sciskills/last-audit.json) that:
  - ran at the standard or full level,
  - passed, with the statements reviewed and locked, and
  - is newer than every .lean file in the project.
Otherwise it blocks the stop and tells the agent what to run. It never blocks
twice in a row (stop_hook_active), and does nothing outside Lean projects.
"""
import json
from pathlib import Path
import re
import sys

CLAIM = re.compile(r"\b(proved|proven|verified|is trustworthy|can be trusted|proof is (?:complete|correct|valid|done|sound)"
                   r"|all (?:checks|layers) pass(?:ed)?|kernel[- ]checked)\b", re.I)
NEGATION = re.compile(r"\b(not|n't|never|cannot|unverified|un-?proven|no longer|isn't|wasn't)\W+(?:\w+\W+){0,3}$", re.I)
LAST_REPORT = Path(".lake") / "sciskills" / "last-audit.json"


def last_assistant_text(transcript_path):
    text = ""
    try:
        with open(transcript_path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                message = entry.get("message") or {}
                if entry.get("type") == "assistant" or message.get("role") == "assistant":
                    content = message.get("content")
                    if isinstance(content, str):
                        text = content
                    elif isinstance(content, list):
                        parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
                        if parts:
                            text = "\n".join(parts)
    except OSError:
        return ""
    return text


def makes_claim(text):
    for match in CLAIM.finditer(text):
        if not NEGATION.search(text[max(0, match.start() - 60):match.start()]):
            return True
    return False


def lean_project(start):
    for parent in [start, *start.parents][:4]:
        if (parent / "comparator.json").is_file():
            return parent
    return None


def newest_lean(project):
    times = [p.stat().st_mtime for p in project.rglob("*.lean") if ".lake" not in p.parts]
    return max(times) if times else 0


def problem_with_report(project):
    path = project / LAST_REPORT
    if not path.is_file():
        return "no lean_audit.py report exists for this project"
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("level") not in {"standard", "full"}:
        return f"the last audit ran at level {report.get('level')!r}, which does not build or check the proof"
    if report.get("verdict") != "PASSED":
        return f"the last audit's verdict was {report.get('verdict')!r}"
    if report.get("finished_at", 0) < newest_lean(project):
        return ".lean files changed after the last audit"
    return None


def main():
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    if event.get("stop_hook_active"):
        return 0
    project = lean_project(Path(event.get("cwd") or ".").resolve())
    if project is None:
        return 0
    if not makes_claim(last_assistant_text(event.get("transcript_path") or "")):
        return 0
    problem = problem_with_report(project)
    if problem is None:
        return 0
    print(json.dumps({"decision": "block", "reason": (
        f"You described the Lean proof as proved or verified, but {problem}. Run the lean-trust-audit skill's "
        "lean_audit.py at the standard level (and have the user review and lock the statements). Then report its "
        "verdict, or say plainly that the proof is not verified.")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
