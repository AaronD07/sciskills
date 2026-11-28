"""Record what a result was computed from, and check it later.

    python3 provenance.py record --data data/raw.csv data/plates/ --out results/provenance.json \
        --packages numpy pandas --seed 42 --command "python analysis.py --fit linear"
    python3 provenance.py verify results/provenance.json

`record` writes, next to the results:
  - the SHA-256 hash and size of every input data file (folders are hashed file by file)
  - the git commit, and whether the working tree had uncommitted changes
  - the Python version, platform, and the versions of the packages you name
  - the seed and the command that produced the results, if you give them

`verify` recomputes the hashes and reports data files that changed, went
missing or were added, and whether the code or environment differ from the
record. Standard library only.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

SKIP = {".git", "__pycache__", ".ipynb_checkpoints", ".DS_Store"}


def sha256(path, chunk=1 << 20):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()


def data_files(paths, base):
    files = {}
    for raw in paths:
        path = Path(raw)
        if not path.exists():
            raise ValueError(f"{raw} does not exist")
        candidates = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
        for p in candidates:
            if any(part in SKIP for part in p.parts):
                continue
            files[os.path.relpath(p.resolve(), base)] = p
    return files


def git_state(base):
    def git(*args):
        done = subprocess.run(["git", *args], cwd=base, capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else None
    commit = git("rev-parse", "HEAD")
    if commit is None:
        return {"commit": None, "dirty": None, "note": "not a git repository, or git unavailable"}
    status = git("status", "--porcelain")
    return {"commit": commit, "dirty": bool(status), "changed_files": status.splitlines()[:50] if status else []}


def package_versions(names):
    versions = {}
    for name in names:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def record(data, out, packages=(), seed=None, command=None, note=None):
    out = Path(out)
    base = out.parent.resolve()
    files = data_files(data, base)
    entry = {
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "paths_relative_to": "the folder containing this file",
        "data": {rel: {"sha256": sha256(p), "bytes": p.stat().st_size} for rel, p in sorted(files.items())},
        "code": git_state(Path.cwd()),
        "environment": {"python": platform.python_version(), "implementation": platform.python_implementation(),
                        "platform": platform.platform(), "packages": package_versions(packages)},
        "seed": seed, "command": command, "note": note,
        "inputs": [os.path.relpath(Path(p).resolve(), base) for p in data],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(entry, indent=2) + "\n", encoding="utf-8")
    return entry


def verify(record_path):
    record_path = Path(record_path)
    saved = json.loads(record_path.read_text(encoding="utf-8"))
    base = record_path.parent.resolve()
    now = {}
    for rel in saved.get("inputs", []):
        target = base / rel
        if target.exists():
            now.update({k: v for k, v in data_files([target], base).items()})
    report = {"changed": [], "missing": [], "added": [], "unchanged": 0}
    for rel, info in saved["data"].items():
        path = base / rel
        if not path.is_file():
            report["missing"].append(rel)
        elif sha256(path) != info["sha256"]:
            report["changed"].append(rel)
        else:
            report["unchanged"] += 1
    report["added"] = sorted(set(now) - set(saved["data"]))
    code_now = git_state(Path.cwd())
    report["code"] = {"recorded": saved["code"].get("commit"), "now": code_now.get("commit"),
                      "recorded_dirty": saved["code"].get("dirty"), "now_dirty": code_now.get("dirty")}
    recorded_env = saved["environment"]
    names = list(recorded_env.get("packages", {}))
    report["environment"] = {
        "python": {"recorded": recorded_env.get("python"), "now": platform.python_version()},
        "packages": {n: {"recorded": recorded_env["packages"][n], "now": v}
                     for n, v in package_versions(names).items() if v != recorded_env["packages"][n]},
    }
    report["data_ok"] = not (report["changed"] or report["missing"] or report["added"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command_name", required=True)
    r = sub.add_parser("record", help="write a provenance record")
    r.add_argument("--data", nargs="+", required=True, help="input data files or folders")
    r.add_argument("--out", required=True, help="where to write the record, next to the results")
    r.add_argument("--packages", nargs="*", default=[], help="packages whose versions to record")
    r.add_argument("--seed")
    r.add_argument("--command", help="the command that produced the results")
    r.add_argument("--note")
    v = sub.add_parser("verify", help="check a record against the current files")
    v.add_argument("record")
    v.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.command_name == "record":
            entry = record(args.data, args.out, args.packages, args.seed, args.command, args.note)
            dirty = " (with uncommitted changes)" if entry["code"].get("dirty") else ""
            print(f"Recorded {len(entry['data'])} data file(s) and commit {entry['code'].get('commit') or 'none'}{dirty} in {args.out}")
            if entry["code"].get("dirty"):
                print("Warning: the code had uncommitted changes, so the commit alone does not reproduce it.")
            return 0
        report = verify(args.record)
    except (ValueError, OSError, json.JSONDecodeError, KeyError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Data: {report['unchanged']} unchanged, {len(report['changed'])} changed, "
              f"{len(report['missing'])} missing, {len(report['added'])} added")
        for key in ("changed", "missing", "added"):
            for rel in report[key]:
                print(f"  {key}: {rel}")
        code = report["code"]
        if code["recorded"] != code["now"]:
            print(f"Code: recorded at {code['recorded']}, now at {code['now']}")
        if code["recorded_dirty"]:
            print("Code: the recorded run had uncommitted changes")
        env = report["environment"]
        if env["python"]["recorded"] != env["python"]["now"]:
            print(f"Python: recorded {env['python']['recorded']}, now {env['python']['now']}")
        for name, versions in env["packages"].items():
            print(f"Package {name}: recorded {versions['recorded']}, now {versions['now']}")
    return 0 if report["data_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
