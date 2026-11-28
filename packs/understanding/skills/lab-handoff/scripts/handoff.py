"""Write a handoff document for a research codebase, for whoever inherits it.

    python3 handoff.py PROJECT [--out HANDOFF.md]

For every Python script it lists what the script reads, what it prints or writes,
its parameters, and how many of its analytic decisions are undocumented or were
made by an AI. It also lists notebooks with hidden-state problems, provenance
records, tests, environment and lock files, and finishes with the questions to
ask the departing author while they are still around.

It reuses the other understanding tools (code-to-methods, decision-ledger) and
the notebook checker from data-stats when they are installed next to it. It reads
files only; nothing is run. Standard library only.
"""
import argparse
import ast
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve()
SKIP = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", ".lake", ".claude", "build", "dist",
        ".ipynb_checkpoints", "site-packages"}
ENV_FILES = ["pyproject.toml", "requirements.txt", "environment.yml", "environment.yaml", "setup.cfg", "Pipfile"]
LOCK_FILES = ["uv.lock", "poetry.lock", "Pipfile.lock", "conda-lock.yml", "requirements-lock.txt", "pixi.lock"]


def sibling(skill, script):
    """Load a tool from a sibling skill: installed (.claude/skills/<skill>) or in the repository (packs/*/skills)."""
    skills_dir = HERE.parents[2]
    candidates = [skills_dir / skill / "scripts" / script]
    candidates += list(HERE.parents[4].glob(f"*/skills/{skill}/scripts/{script}")) if len(HERE.parents) > 4 else []
    for path in candidates:
        if path.is_file():
            spec = importlib.util.spec_from_file_location(path.stem, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    return None


def files(root, pattern):
    return sorted(p for p in root.rglob(pattern) if not any(part in SKIP for part in p.relative_to(root).parts))


def is_entry_point(source):
    return "__main__" in source


def script_summary(path, root, facts_tool, decisions_tool):
    rel = path.relative_to(root).as_posix()
    source = path.read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {"file": rel, "error": "does not parse"}
    doc = (ast.get_docstring(tree) or "").strip().splitlines()
    summary = {"file": rel, "purpose": doc[0] if doc else "", "entry_point": is_entry_point(source),
               "lines": source.count("\n") + 1}
    if facts_tool:
        sheet = facts_tool.facts([path])
        summary["reads"] = sorted({i["file"] for i in sheet["inputs"]})
        summary["outputs"] = [o["what"] for o in sheet["outputs"]][:8]
        summary["parameters"] = [f"{p['name']}={p['value']!r}" for p in sheet["parameters"]]
        summary["libraries"] = sorted(sheet["third_party"])
        summary["random"] = bool(sheet["randomness"])
    if decisions_tool:
        found = decisions_tool.scan_source(source, rel)
        summary["decisions"] = len(found)
        summary["decisions_unrecorded"] = sum(f["decided_by"] is None for f in found)
        summary["decisions_ai"] = sum(f["decided_by"] == "ai" for f in found)
    return summary


def build(root):
    root = Path(root).resolve()
    facts_tool = sibling("code-to-methods", "methods_facts.py")
    decisions_tool = sibling("decision-ledger", "decisions.py")
    notebook_tool = sibling("notebook-hygiene", "nb_check.py")
    scripts = [p for p in files(root, "*.py") if not p.name.startswith("test_") and "tests" not in p.parts]
    tests = [p.relative_to(root).as_posix() for p in files(root, "*.py") if p.name.startswith("test_") or "tests" in p.parts]
    notebooks = files(root, "*.ipynb")
    report = {"project": root.name, "scripts": [script_summary(p, root, facts_tool, decisions_tool) for p in scripts],
              "tests": tests, "notebooks": [],
              "environment": [f for f in ENV_FILES if (root / f).is_file()],
              "locks": [f for f in LOCK_FILES if (root / f).is_file()],
              "provenance": [p.relative_to(root).as_posix() for p in files(root, "provenance*.json")],
              "readme": [p.relative_to(root).as_posix() for p in files(root, "README*")][:5],
              "data_files": [p.relative_to(root).as_posix() for ext in ("*.csv", "*.tsv", "*.parquet", "*.h5", "*.nc", "*.fa",
                                                                         "*.fasta", "*.vcf", "*.bed", "*.xlsx")
                             for p in files(root, ext)][:40],
              "tools": {"methods_facts": bool(facts_tool), "decisions": bool(decisions_tool), "nb_check": bool(notebook_tool)}}
    for nb in notebooks:
        problems = notebook_tool.check_notebook(nb) if notebook_tool else []
        report["notebooks"].append({"file": nb.relative_to(root).as_posix(),
                                    "problems": sorted({p["rule"] for p in problems})})
    return report


def questions(report):
    asks = []
    for s in report["scripts"]:
        if s.get("decisions_unrecorded"):
            asks.append(f"`{s['file']}` has {s['decisions_unrecorded']} analytic choices with no recorded reason "
                        f"({', '.join(s.get('parameters', [])[:4]) or 'see the decision ledger'}). Why these values?")
        if s.get("decisions_ai"):
            asks.append(f"`{s['file']}` has {s['decisions_ai']} choices marked as made by an AI. Were they ever reviewed?")
        if s.get("random"):
            asks.append(f"`{s['file']}` uses random numbers. Which seeds produced the published results?")
    for nb in report["notebooks"]:
        if nb["problems"]:
            asks.append(f"`{nb['file']}` has {', '.join(nb['problems'])}. Which cells, in which order, produced its figures?")
    if not report["locks"]:
        asks.append("There is no lockfile. Which package versions produced the published results?")
    if not report["tests"]:
        asks.append("There are no tests. Which results did you check by hand, and against what?")
    if not report["provenance"]:
        asks.append("No provenance records were found. Which data file versions produced each figure?")
    if report["data_files"]:
        asks.append("Where did each raw data file come from, and is anything missing from the repository?")
    asks.append("What would you do next, and what do you know is wrong or fragile?")
    return asks


def markdown(report):
    out = [f"# Handoff: {report['project']}", "",
           "Generated from the code and files alone; the questions at the end need the departing author.", "",
           "## How to run it", ""]
    entries = [s for s in report["scripts"] if s.get("entry_point")]
    out += [f"- `python3 {s['file']}`" + (f": {s['purpose']}" if s.get("purpose") else "") for s in entries] or ["- No script with a `__main__` entry point found."]
    out += ["", f"Environment files: {', '.join(report['environment']) or 'none'}. Lock files: {', '.join(report['locks']) or 'none'}.", ""]
    out += ["## Scripts", ""]
    for s in report["scripts"]:
        if "error" in s:
            out.append(f"### `{s['file']}`\n\nDoes not parse.\n")
            continue
        out.append(f"### `{s['file']}` ({s['lines']} lines)")
        if s.get("purpose"):
            out.append(f"{s['purpose']}")
        out.append("")
        if "reads" in s:
            out.append(f"- Reads: {', '.join(f'`{r}`' for r in s['reads']) or 'nothing found'}")
            out.append(f"- Produces: {'; '.join(f'`{o}`' for o in s['outputs']) or 'nothing found'}")
            out.append(f"- Parameters: {', '.join(f'`{p}`' for p in s['parameters']) or 'none'}")
            if s["libraries"]:
                out.append(f"- Third-party libraries: {', '.join(s['libraries'])}")
        if "decisions" in s:
            out.append(f"- Analytic decisions: {s['decisions']} ({s['decisions_unrecorded']} unrecorded, "
                       f"{s['decisions_ai']} made by an AI)")
        out.append("")
    if report["notebooks"]:
        out += ["## Notebooks", ""]
        out += [f"- `{n['file']}`: {', '.join(n['problems']) or 'no problems found'}" for n in report["notebooks"]]
        out.append("")
    out += ["## Checks and records", "",
            f"- Tests: {', '.join(f'`{t}`' for t in report['tests'][:10]) or 'none'}",
            f"- Provenance records: {', '.join(report['provenance']) or 'none'}",
            f"- Data files in the repository: {', '.join(report['data_files'][:15]) or 'none'}", "",
            "## Questions for the departing author", ""]
    out += [f"{i}. {q}" for i, q in enumerate(questions(report), 1)]
    missing = [k for k, v in report["tools"].items() if not v]
    if missing:
        out += ["", f"_Some sections are thinner because these tools were not installed alongside: {', '.join(missing)}._"]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.project.is_dir():
        parser.error(f"{args.project} is not a directory")
    report = build(args.project)
    text = json.dumps(report, indent=2) if args.json else markdown(report)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
