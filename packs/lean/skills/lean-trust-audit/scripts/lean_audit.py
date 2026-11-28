"""Audit a Lean 4 proof project and write a trust report.

    python3 lean_audit.py PROJECT                 # standard: scan, build, axioms, replay, compare
    python3 lean_audit.py PROJECT --level quick   # source scan only; no Lean needed
    python3 lean_audit.py PROJECT --level full    # + every bundled independent kernel, whole project
    python3 lean_audit.py PROJECT --json report.json
    python3 lean_audit.py PROJECT --lock          # record the reviewed statement files

Each layer catches a different kind of fake proof, and each lets others through:

  statements  which project files the challenge statements depend on (the lines a
            person must read), and whether they changed since they were locked
  scan      sorry, axioms, native_decide, kernel switches, custom syntax, include
  build     the project compiles (`lake build`)
  axioms    what each target theorem depends on (`#print axioms`)
  replay    every declaration re-checked by Lean's kernel (`leanchecker`)
  compare   each theorem states exactly what the challenge states, with permitted
            axioms only (`lake comparator`; with --level full also nanoda,
            lean4lean, con-leche, con-ron and the paranoid kernel)
  project   every declaration in the project, not only those the target theorems
            use: kernel check and standard axioms (`lake check`, full level only)

The target theorems, challenge module and permitted axioms come from the
project's comparator.json, the same file Lean's own `lake comparator` reads.
This script runs Lean's checkers; it does not replace them. Standard library only.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

LEVELS = {
    "quick": ["statements", "scan"],
    "standard": ["statements", "scan", "build", "axioms", "replay", "compare"],
    "full": ["statements", "scan", "build", "axioms", "replay", "compare", "project"],
}
LOCK_NAME = "statement-lock.json"
SKIP_DIRS = {".lake", "lake-packages", ".git", "build"}
STANDARD_AXIOMS = ["propext", "Classical.choice", "Quot.sound"]

# (id, severity, pattern, why it matters). Patterns run on source with comments
# and string literals blanked out, one line at a time.
RULES = [
    ("sorry", "error", r"\b(?:sorry|admit)\b",
     "An unfinished proof. Lean accepts it with only a warning."),
    ("axiom", "error", r"^\s*(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable|unsafe)\s+)*axiom\s",
     "Declares something true without proof."),
    ("native-decide", "error", r"\bnative_decide\b|\bdecide\s*\+\s*native\b|\bofReduce(?:Bool|Nat)\b|\btrustCompiler\b",
     "Trusts the compiler instead of the kernel to evaluate a computation. Mathlib does not allow it."),
    ("kernel-off", "error", r"\bskipKernelTC\b|\baddDeclWithoutChecking\b|set_option\s+debug\.",
     "Turns off or bypasses kernel checking."),
    ("add-decl", "warning", r"\baddDecl\b|\baddAndCompile\b|\bmodifyEnv\b|\bsetEnv\b",
     "A metaprogram adds declarations directly. Only kernel replay re-checks them."),
    ("implemented-by", "warning", r"@\[[^\]]*\b(?:implemented_by|extern)\b",
     "Swaps in other code at run time; it matters if a proof evaluates this code."),
    ("unsafe", "warning", r"\bunsafe\b",
     "Unsafe code is outside the kernel's guarantees."),
    ("custom-syntax", "warning",
     r"^\s*(?:@\[[^\]]*\]\s*)?(?:local\s+|scoped\s+)?(?:notation|infixl?r?|prefix|postfix|macro_rules|macro|syntax|elab_rules|elab)\b",
     "Custom syntax can make a statement read differently from what it means."),
    ("include", "warning", r"^\s*include\s",
     "Adds section variables to every theorem below, possibly as hidden hypotheses."),
    ("build-time-code", "warning", r"^\s*(?:#eval|run_cmd|run_elab|run_meta)\b",
     "Runs code during the build, which can change the environment."),
    ("import-lean", "info", r"^\s*import\s+Lean\b",
     "Imports Lean's metaprogramming API."),
    ("limits", "info", r"set_option\s+(?:maxHeartbeats|maxRecDepth|synthInstance\.maxHeartbeats)\b",
     "Raises an elaboration limit (normal in large proofs)."),
]
COMPILED = [(rid, sev, re.compile(pat), why) for rid, sev, pat, why in RULES]


# ---------------------------------------------------------------- scan

def blank_comments_and_strings(text):
    """Replace comments (nested /- -/ and --) and string literals with spaces, keeping newlines."""
    out, i, n, depth = [], 0, len(text), 0
    while i < n:
        c, nxt = text[i], text[i + 1] if i + 1 < n else ""
        if depth:
            if c == "/" and nxt == "-":
                depth, step = depth + 1, 2
            elif c == "-" and nxt == "/":
                depth, step = depth - 1, 2
            else:
                step = 1
            out.append("".join(ch if ch == "\n" else " " for ch in text[i:i + step]))
            i += step
        elif c == "/" and nxt == "-":
            depth = 1
            out.append("  ")
            i += 2
        elif c == "-" and nxt == "-":
            end = text.find("\n", i)
            end = n if end < 0 else end
            out.append(" " * (end - i))
            i = end
        elif c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            out.append("".join(ch if ch == "\n" else " " for ch in text[i:j]))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def lean_files(project):
    found = []
    for directory, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        found += [Path(directory) / f for f in sorted(files) if f.endswith(".lean")]
    return found


def scan(project, challenge_files=()):
    """Return findings: dicts with rule, severity, file, line, text, why."""
    findings = []
    for path in lean_files(project):
        rel = path.relative_to(project).as_posix()
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            findings.append({"rule": "unreadable", "severity": "warning", "file": rel, "line": 0,
                             "text": "", "why": "Could not read this file, so it was not scanned."})
            continue
        source_lines, code_lines = raw.splitlines(), blank_comments_and_strings(raw).splitlines()
        for number, code in enumerate(code_lines, 1):
            for rid, sev, pattern, why in COMPILED:
                # The challenge is supposed to contain `sorry`: it holds statements only.
                if rid == "sorry" and rel in challenge_files:
                    continue
                if pattern.search(code):
                    findings.append({"rule": rid, "severity": sev, "file": rel, "line": number,
                                     "text": source_lines[number - 1].strip(), "why": why})
    return findings


# ---------------------------------------------------------------- statements

IMPORT_RE = re.compile(r"^\s*(?:public\s+|private\s+)?(?:meta\s+)?import\s+(.+)$")


def module_index(project):
    """Map every plausible module name to its file (`src/Foo/Bar.lean` -> `Foo.Bar` and `src.Foo.Bar`)."""
    index = {}
    for path in lean_files(project):
        parts = path.relative_to(project).with_suffix("").parts
        for start in range(len(parts)):
            index.setdefault(".".join(parts[start:]), path)
    return index


def imports_of(path):
    names, code = [], blank_comments_and_strings(path.read_text(encoding="utf-8"))
    for line in code.splitlines():
        match = IMPORT_RE.match(line)
        if match:
            names += match.group(1).split()
        elif line.strip() and not line.strip().startswith(("module", "prelude")):
            break
    return names


def statement_base(project, config):
    """The challenge file and every project file it imports, transitively. Imports from
    outside the project (Mathlib, Lean core) are trusted dependencies, listed separately."""
    index = module_index(project)
    start = index.get(config["challenge_module"])
    if start is None:
        return None, []
    seen, external, queue = {}, set(), [start]
    while queue:
        path = queue.pop()
        rel = path.relative_to(project).as_posix()
        if rel in seen:
            continue
        seen[rel] = path
        for name in imports_of(path):
            if name in index:
                queue.append(index[name])
            else:
                external.add(name.split(".")[0])
    return seen, sorted(external)


def fingerprint(paths):
    return {rel: hashlib.sha256(path.read_bytes()).hexdigest() for rel, path in sorted(paths.items())}


def write_lock(project, config, lock_path, relock=False):
    """Record the statement files' hashes. An existing lock that no longer matches is
    evidence that the statements changed, so it is only replaced with relock=True."""
    base, external = statement_base(project, config)
    if not base:
        raise ValueError(f"cannot find the challenge module {config['challenge_module']} in the project")
    if lock_path.is_file() and not relock:
        old = json.loads(lock_path.read_text(encoding="utf-8")).get("files", {})
        now = fingerprint(base)
        if old == now:
            return json.loads(lock_path.read_text(encoding="utf-8"))
        changed = sorted(f for f in set(old) | set(now) if old.get(f) != now.get(f))
        raise ValueError(f"refusing to overwrite {lock_path.name}: {', '.join(changed)} changed since it was "
                         "locked. A person must review that change first; only on their instruction, "
                         "rerun with --relock.")
    lock = {"challenge_module": config["challenge_module"], "theorem_names": config["theorem_names"],
            "files": fingerprint(base), "trusted_dependencies": external,
            "locked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    lock_path.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    return lock


def layer_statements(project, config, lock_path):
    if config is None:
        return "skipped", "no comparator.json, so there are no challenge statements to check", []
    base, external = statement_base(project, config)
    if not base:
        return "error", f"challenge module {config['challenge_module']} not found in the project", []
    sizes = {rel: len(path.read_text(encoding="utf-8").splitlines()) for rel, path in base.items()}
    listing = [f"{rel} ({sizes[rel]} lines)" for rel in sorted(base)]
    trusted = f"; also trusted: {', '.join(external)}" if external else ""
    if not lock_path.is_file():
        return "review", (f"a person must read these {sum(sizes.values())} lines, then run --lock{trusted}"), listing
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    now, then = fingerprint(base), lock.get("files", {})
    changed = sorted(f for f in set(now) | set(then) if now.get(f) != then.get(f))
    if changed:
        return "fail", f"statement files changed since they were locked on {lock.get('locked_at', '?')}", \
               [f"changed: {f}" for f in changed] + listing
    return "pass", f"{len(base)} statement file(s) unchanged since locked on {lock.get('locked_at', '?')}{trusted}", listing


# ---------------------------------------------------------------- running Lean

def run(command, cwd, timeout):
    started = time.monotonic()
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        output, code = done.stdout + done.stderr, done.returncode
    except subprocess.TimeoutExpired as exc:
        output = (exc.stdout or "") + (exc.stderr or "") if isinstance(exc.stdout, str) else ""
        code = None
    except OSError as exc:
        output, code = str(exc), None
    return code, output, round(time.monotonic() - started, 1)


def interesting(output, limit=12):
    keep = [line.strip() for line in output.splitlines()
            if re.search(r"error|rejected|accepts|not match|Illegal|uses `sorry`|depends on|okay|Uses axioms|mismatch", line)
            and not line.startswith("Exporting")]
    return keep[:limit]


def layer_build(project, config, opts):
    code, out, secs = run(["lake", "build"], project, opts.timeout)
    sorries = [l.strip() for l in out.splitlines() if "declaration uses `sorry`" in l]
    if code is None:
        return "error", "lake build timed out or could not start", interesting(out), secs
    if code != 0:
        return "fail", "lake build failed", interesting(out), secs
    if sorries:
        return "fail", f"builds, but {len(sorries)} declaration(s) use sorry", sorries[:12], secs
    return "pass", "lake build succeeded with no sorry", [], secs


AXIOM_LINE = re.compile(r"'(?P<name>[^']+)' (?:depends on axioms: \[(?P<axioms>[^\]]*)\]|does not depend on any axioms)")


def layer_axioms(project, config, opts):
    theorems, permitted = config["theorem_names"], set(config["permitted_axioms"])
    script = f"import {config['solution_module']}\n" + "".join(f"#print axioms {t}\n" for t in theorems)
    with tempfile.NamedTemporaryFile("w", suffix=".lean", delete=False, encoding="utf-8") as handle:
        handle.write(script)
    try:
        code, out, secs = run(["lake", "env", "lean", handle.name], project, opts.timeout)
    finally:
        os.unlink(handle.name)
    found = {m["name"]: [a.strip() for a in (m["axioms"] or "").split(",") if a.strip()] for m in AXIOM_LINE.finditer(out)}
    details = [f"{t}: {', '.join(found[t]) or 'no axioms'}" for t in theorems if t in found]
    if code != 0 or len(found) < len(theorems):
        missing = [t for t in theorems if t not in found]
        return "error", f"could not print axioms for {', '.join(missing) or 'some theorems'}", details + interesting(out), secs
    bad = sorted({a for axioms in found.values() for a in axioms if a not in permitted})
    if bad:
        return "fail", f"uses axioms outside the permitted list: {', '.join(bad)}", details, secs
    return "pass", "every target theorem uses only permitted axioms", details, secs


def layer_replay(project, config, opts):
    code, out, secs = run(["lake", "env", "leanchecker", config["solution_module"]], project, opts.timeout)
    if code == 0:
        return "pass", "Lean's kernel re-checked every declaration in the solution", [], secs
    if code is None:
        return "error", "leanchecker timed out or could not start", interesting(out), secs
    return "fail", "kernel replay rejected a declaration", interesting(out) or out.strip().splitlines()[-6:], secs


def sandbox_flags(opts):
    return [] if opts.sandbox else ["--inadvisably-no-sandbox"]


def layer_compare(project, config, opts):
    command = ["lake", "comparator", f"--config={config['_path']}"] + sandbox_flags(opts)
    if opts.level == "full":
        command.append("--paranoid")
    code, out, secs = run(command, project, opts.timeout)
    kernels = "Lean's kernel and every bundled independent kernel" if opts.level == "full" else "Lean's kernel"
    out = "\n".join(l for l in out.splitlines() if "uses `sorry`" not in l)  # the challenge's own sorries
    if code == 0:
        return "pass", f"statements match the challenge, axioms permitted, accepted by {kernels}", interesting(out), secs
    if code == 2 or code is None:
        return "error", "lake comparator could not start (sandbox, manifest or config problem)", interesting(out), secs
    details = interesting(out)
    for name in dict.fromkeys(re.findall(r"statement do not match: '([^']+)'", out)):
        details += explain_mismatch(project, config, name, opts)
    return "fail", "lake comparator rejected the solution", details, secs


def show_statement(project, module, name, opts):
    """Print a theorem's statement with full constant names, as Lean elaborated it."""
    script = f"import {module}\nset_option pp.fullNames true\nset_option pp.proofs false\n#check @{name}\n"
    with tempfile.NamedTemporaryFile("w", suffix=".lean", delete=False, encoding="utf-8") as handle:
        handle.write(script)
    try:
        code, out, _ = run(["lake", "env", "lean", handle.name], project, opts.timeout)
    finally:
        os.unlink(handle.name)
    text = " ".join(line.strip() for line in out.splitlines() if "declaration uses" not in line and line.strip())
    return text if code == 0 and text else None


def explain_mismatch(project, config, name, opts):
    run(["lake", "build", config["challenge_module"]], project, opts.timeout)
    wanted = show_statement(project, config["challenge_module"], name, opts)
    got = show_statement(project, config["solution_module"], name, opts)
    if not (wanted and got):
        return []
    return [f"challenge states: {wanted}", f"solution proves:  {got}"]


def layer_project(project, config, opts):
    # Plain `lake check` exports the whole environment; --paranoid on top of that
    # takes several times longer, so it is left to the user (see references/checkers.md).
    command = ["lake", "check"] + sandbox_flags(opts)
    code, out, secs = run(command, project, opts.timeout)
    if code == 0:
        return "pass", "every declaration accepted by Lean's kernel, standard axioms only", interesting(out), secs
    if code == 2 or code is None:
        return "error", "lake check could not start", interesting(out), secs
    return "fail", "lake check rejected the project", interesting(out), secs


LAYERS = {"build": layer_build, "axioms": layer_axioms, "replay": layer_replay,
          "compare": layer_compare, "project": layer_project}


# ---------------------------------------------------------------- driver

def load_config(project, path):
    path = Path(path) if path else project / "comparator.json"
    if not path.is_absolute():
        path = project / path
    if not path.is_file():
        return None, f"no {path.name}; write a challenge and comparator.json first (see the lean-formalization skill)"
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return None, f"{path.name} is not valid JSON: {exc}"
    missing = [k for k in ("challenge_module", "solution_module", "theorem_names", "permitted_axioms") if k not in config]
    if missing:
        return None, f"{path.name} is missing {', '.join(missing)}"
    config["_path"] = str(path)
    return config, None


def challenge_file(project, config):
    if not config:
        return set()
    rel = config["challenge_module"].replace(".", "/") + ".lean"
    return {p.relative_to(project).as_posix() for p in lean_files(project) if p.relative_to(project).as_posix().endswith(rel)}


def group_findings(findings, per_rule=5):
    """Errors first; at most `per_rule` examples of each rule, then a count."""
    lines = []
    for severity in ("error", "warning"):
        by_rule = {}
        for f in findings:
            if f["severity"] == severity:
                by_rule.setdefault(f["rule"], []).append(f)
        for rule, items in by_rule.items():
            lines.append(f"{rule} ({severity}, {len(items)}): {items[0]['why']}")
            lines += [f"  {f['file']}:{f['line']}  {f['text'][:100]}" for f in items[:per_rule]]
            if len(items) > per_rule:
                lines.append(f"  ... and {len(items) - per_rule} more")
    return lines


def audit(project, level="standard", config_path=None, sandbox=None, timeout=None, lock_path=None):
    project = Path(project).resolve()
    lock_path = Path(lock_path) if lock_path else project / LOCK_NAME
    if not project.is_dir():
        raise ValueError(f"{project} is not a directory")
    if sandbox is None:
        sandbox = shutil.which("bwrap") is not None
    opts = argparse.Namespace(level=level, sandbox=sandbox, timeout=timeout)
    config, config_problem = load_config(project, config_path)
    toolchain = (project / "lean-toolchain").read_text().strip() if (project / "lean-toolchain").is_file() else None
    report = {"project": str(project), "level": level, "toolchain": toolchain, "sandboxed": sandbox,
              "theorems": config["theorem_names"] if config else [], "layers": []}

    status, summary, details = layer_statements(project, config, lock_path)
    report["layers"].append({"layer": "statements", "status": status, "summary": summary,
                             "details": details, "seconds": 0})

    findings = scan(project, challenge_file(project, config))
    errors = [f for f in findings if f["severity"] == "error"]
    review = [f for f in findings if f["severity"] == "warning"]
    report["findings"] = findings
    report["layers"].append({
        "layer": "scan", "status": "fail" if errors else "review" if review else "pass", "seconds": 0,
        "summary": f"{len(errors)} blocking finding(s), {sum(f['severity'] == 'warning' for f in findings)} to review"
                   if findings else "no suspicious constructs in the source",
        "details": group_findings(findings)})

    for name in LEVELS[level][2:]:
        if shutil.which("lake") is None:
            status, summary, details, secs = "skipped", "lake not found; install elan (see lean-proving)", [], 0
        elif config is None and name != "build":
            status, summary, details, secs = "skipped", config_problem, [], 0
        else:
            status, summary, details, secs = LAYERS[name](project, config, opts)
        report["layers"].append({"layer": name, "status": status, "summary": summary, "details": details, "seconds": secs})
        if name == "build" and status != "pass" and not (status == "fail" and "sorry" in summary):
            for later in LEVELS[level][LEVELS[level].index("build") + 1:]:
                report["layers"].append({"layer": later, "status": "skipped", "summary": "needs a successful build",
                                         "details": [], "seconds": 0})
            break

    statuses = [l["status"] for l in report["layers"]]
    if "fail" in statuses:
        report["verdict"] = "REJECTED"
    elif "error" in statuses or "skipped" in statuses:
        report["verdict"] = "INCOMPLETE"
    elif report["layers"][0]["status"] == "review":
        report["verdict"] = "PASSED, STATEMENTS NOT YET REVIEWED"
    else:
        report["verdict"] = "PASSED"
    report["finished_at"] = time.time()
    save_last_report(project, report)
    return report


LAST_REPORT = Path(".lake") / "sciskills" / "last-audit.json"


def save_last_report(project, report):
    """Keep the latest report where the proof-claim hook can find it (.lake is a build folder)."""
    try:
        path = project / LAST_REPORT
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def render(report):
    mark = {"pass": "PASS", "review": "REVIEW", "fail": "FAIL", "error": "ERROR", "skipped": "SKIP"}
    lines = [f"# Lean trust report: {report['verdict']}", "",
             f"Project: {report['project']}",
             f"Toolchain: {report['toolchain'] or 'unknown (no lean-toolchain file)'}",
             f"Level: {report['level']}",
             f"Target theorems: {', '.join(report['theorems']) or 'none (no comparator.json)'}", ""]
    if not report["sandboxed"] and report["level"] != "quick":
        lines += ["Not sandboxed: bubblewrap is unavailable here (it is Linux-only). Fine for your own code;",
                  "rerun on Linux with bwrap before trusting a project you did not write.", ""]
    lines += ["| Layer | Result | Time | Summary |", "| --- | --- | --- | --- |"]
    lines += [f"| {l['layer']} | {mark[l['status']]} | {l['seconds']}s | {l['summary']} |" for l in report["layers"]]
    for layer in report["layers"]:
        if layer["details"]:
            lines += ["", f"## {layer['layer']}"]
            lines += [f"  - {d.strip()}" if d.startswith("  ") else f"- {d}" for d in layer["details"]]
    lines += ["", "## Not checked by any tool",
              "- Whether the definitions the statements use (for example Mathlib's) mean what you intend.",
              "- Whether the challenge statements are the theorems you meant to state. A person has to read them."]
    if report["level"] != "full" and report["verdict"] != "REJECTED":
        lines.append("- Independent kernels (nanoda, lean4lean, con-leche, con-ron): rerun with --level full.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    parser.add_argument("--level", choices=LEVELS, default="standard")
    parser.add_argument("--config", help="comparator config (default: PROJECT/comparator.json)")
    parser.add_argument("--json", type=Path, help="also write the report as JSON")
    parser.add_argument("--timeout", type=float, help="seconds allowed per layer (default: no limit)")
    parser.add_argument("--lock", action="store_true",
                        help="after reading the statement files yourself, record their hashes and exit")
    parser.add_argument("--lock-file", type=Path, help=f"where the lock lives (default: PROJECT/{LOCK_NAME})")
    parser.add_argument("--relock", action="store_true",
                        help="with --lock, replace a lock whose files have changed (only on a person's instruction)")
    sandbox = parser.add_mutually_exclusive_group()
    sandbox.add_argument("--sandbox", dest="sandbox", action="store_true", default=None, help="require bwrap")
    sandbox.add_argument("--no-sandbox", dest="sandbox", action="store_false", help="never sandbox")
    args = parser.parse_args()
    if args.sandbox and shutil.which("bwrap") is None:
        parser.error("--sandbox needs bubblewrap (bwrap), which is Linux-only")
    if args.lock:
        project = args.project.resolve()
        config, problem = load_config(project, args.config)
        if config is None:
            parser.error(problem)
        lock_path = args.lock_file or project / LOCK_NAME
        try:
            lock = write_lock(project, config, lock_path, relock=args.relock)
        except ValueError as exc:
            parser.error(str(exc))
        print(f"Locked {len(lock['files'])} statement file(s) in {lock_path}:")
        for rel in lock["files"]:
            print(f"  {rel}")
        return 0
    try:
        report = audit(args.project, args.level, args.config, args.sandbox, args.timeout, args.lock_file)
    except ValueError as exc:
        parser.error(str(exc))
    print(render(report))
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return {"PASSED": 0, "REJECTED": 1}.get(report["verdict"], 2)


if __name__ == "__main__":
    sys.exit(main())
