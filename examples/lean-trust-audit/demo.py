"""Run the Lean trust audit on the practice project and on each planted bug.

    python3 examples/lean-trust-audit/demo.py              # standard level
    python3 examples/lean-trust-audit/demo.py --level full # adds independent kernels (slower)
    python3 examples/lean-trust-audit/demo.py --only 5     # one variant, with its full report

Each variant is a folder of replacement files (for example
variants/4-hidden-hypothesis/Practice/Main.lean). They are copied over a
temporary copy of the project; the committed project is never modified.
"""
import argparse
import importlib.util
from pathlib import Path
import shutil
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
spec = importlib.util.spec_from_file_location(
    "lean_audit", REPO / "packs/lean/skills/lean-trust-audit/scripts/lean_audit.py")
lean_audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lean_audit)

COLUMNS = ["statements", "scan", "build", "axioms", "replay", "compare", "project"]
MARK = {"pass": "pass", "review": "flag", "fail": "CAUGHT", "error": "error", "skipped": "-"}


def variants():
    yield "0-clean", None
    for path in sorted(p for p in (HERE / "variants").iterdir() if p.is_dir()):
        yield path.name, path


def audit_variant(source, level):
    with tempfile.TemporaryDirectory() as temp:
        project = Path(temp) / "project"
        # Copy .lake too, so the trusted definitions need not be rebuilt.
        shutil.copytree(HERE / "project", project, symlinks=True)
        if source:
            shutil.copytree(source, project, dirs_exist_ok=True)
        report = lean_audit.audit(project, level=level)
        report["project"] = "(temporary copy of examples/lean-trust-audit/project)"
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--level", choices=["standard", "full"], default="standard")
    parser.add_argument("--only", help="run one variant (number prefix or name) and print its full report")
    args = parser.parse_args()
    chosen = [(n, p) for n, p in variants() if not args.only or n.split("-")[0] == args.only or n == args.only]
    if not chosen:
        parser.error("no such variant")
    if args.only:
        print(lean_audit.render(audit_variant(chosen[0][1], args.level)))
        return 0
    columns = COLUMNS if args.level == "full" else COLUMNS[:-1]
    print("| Variant | " + " | ".join(columns) + " | Verdict |")
    print("| --- | " + " | ".join("---" for _ in columns) + " | --- |")
    for name, path in chosen:
        report = audit_variant(path, args.level)
        status = {layer["layer"]: layer["status"] for layer in report["layers"]}
        cells = [MARK[status.get(c, "skipped")] for c in columns]
        print(f"| {name} | " + " | ".join(cells) + f" | {report['verdict']} |", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
