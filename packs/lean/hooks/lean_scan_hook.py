"""Claude Code PostToolUse hook: scan a .lean file right after the agent edits it.

Configured by `scripts/install.py install --hooks` for Edit, Write and MultiEdit.
Reads the hook event from stdin. If the edited file is a .lean file containing a
blocking construct (sorry, axiom, native_decide, a kernel switch), it prints the
findings to stderr and exits with code 2, which Claude Code shows to the agent.
The challenge file may contain sorry. Anything else exits 0 silently.
"""
import importlib.util
import json
from pathlib import Path
import sys


def find_audit():
    here = Path(__file__).resolve()
    candidates = [
        here.parents[2] / "skills" / "lean-trust-audit" / "scripts" / "lean_audit.py",  # installed: .claude/sciskills-hooks/lean/
        here.parents[1] / "skills" / "lean-trust-audit" / "scripts" / "lean_audit.py",  # in the repo: packs/lean/hooks/
    ]
    for path in candidates:
        if path.is_file():
            spec = importlib.util.spec_from_file_location("lean_audit", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    return None


def project_root(path):
    for parent in [path.parent, *path.parents]:
        if (parent / "lakefile.toml").is_file() or (parent / "lakefile.lean").is_file():
            return parent
    return path.parent


def main():
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    file_path = (event.get("tool_input") or {}).get("file_path") or ""
    path = Path(file_path)
    if path.suffix != ".lean" or not path.is_file():
        return 0
    audit = find_audit()
    if audit is None:
        return 0
    root = project_root(path)
    config, _ = audit.load_config(root, None)
    challenge = audit.challenge_file(root, config) if config else set()
    rel = path.resolve().relative_to(root.resolve()).as_posix()
    code_lines = audit.blank_comments_and_strings(path.read_text(encoding="utf-8")).splitlines()
    source_lines = path.read_text(encoding="utf-8").splitlines()
    problems = []
    for number, code in enumerate(code_lines, 1):
        for rule, severity, pattern, why in audit.COMPILED:
            if severity != "error" or (rule == "sorry" and rel in challenge):
                continue
            if pattern.search(code):
                problems.append(f"{rel}:{number} [{rule}] {source_lines[number - 1].strip()}  ({why})")
    if not problems:
        return 0
    print("lean-trust-audit: this edit adds constructs that make a proof untrustworthy:", file=sys.stderr)
    for problem in problems[:10]:
        print(f"  {problem}", file=sys.stderr)
    print("Remove them before calling the proof done, or explain to the user why each is acceptable.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
