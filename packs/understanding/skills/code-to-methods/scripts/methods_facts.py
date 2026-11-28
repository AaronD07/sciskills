"""Extract the facts a methods section needs from analysis code.

    python3 methods_facts.py analysis.py [more.py ...] [--markdown facts.md] [--json]

Lists, with file and line for every item:
  - software: Python version and the version of every third-party package the code
    imports (if installed here), plus standard-library modules used
  - inputs: files the code reads
  - parameters: module-level constants with their values and comments
  - procedures: every call into an imported library (statistics.fmean, np.polyfit,
    scipy.stats.ttest_ind, ...), grouped by library, in order of first use
  - randomness: seeds and random-number generators
  - outputs: what the code prints or writes

A methods paragraph written from this sheet can cite a line for every claim, and
anything it says that the sheet does not support is a mismatch to resolve.
Standard library only; nothing is run.
"""
import argparse
import ast
import importlib.metadata
import json
from pathlib import Path
import platform
import sys

STDLIB = set(getattr(sys, "stdlib_module_names", ()))
DIST_NAMES = {"sklearn": "scikit-learn", "skimage": "scikit-image", "PIL": "pillow", "cv2": "opencv-python",
              "yaml": "pyyaml", "Bio": "biopython"}
WRITERS = {"savefig", "to_csv", "to_parquet", "to_excel", "save", "savez", "savetxt", "dump", "write", "to_netcdf"}
READERS = {"open", "read_csv", "read_table", "read_excel", "read_parquet", "load", "loadtxt", "genfromtxt",
           "read_json", "open_dataset", "imread", "Fasta"}
RANDOM = {"seed", "default_rng", "RandomState", "manual_seed", "Random", "shuffle", "choice", "normal", "uniform"}


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


def version_of(module):
    dist = DIST_NAMES.get(module, module)
    try:
        return importlib.metadata.version(dist)
    except importlib.metadata.PackageNotFoundError:
        return None


def facts(paths):
    sheet = {"python": platform.python_version(), "third_party": {}, "stdlib": set(), "inputs": [],
             "parameters": [], "procedures": {}, "randomness": [], "outputs": []}
    for path in paths:
        path = Path(path)
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        lines = source.splitlines()
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    aliases[a.asname or a.name.split(".")[0]] = a.name
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                for a in node.names:
                    aliases[a.asname or a.name] = f"{node.module}.{a.name}"
        for alias, full in aliases.items():
            root = full.split(".")[0]
            if root in STDLIB:
                sheet["stdlib"].add(root)
            else:
                sheet["third_party"].setdefault(root, version_of(root))
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and node.targets[0].id.isupper():
                try:
                    value = ast.literal_eval(node.value)
                except ValueError:
                    continue
                line = lines[node.lineno - 1]
                sheet["parameters"].append({"name": node.targets[0].id, "value": value, "where": f"{path.name}:{node.lineno}",
                                            "comment": line.split("#", 1)[1].strip() if "#" in line else ""})
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = dotted(node.func) or ""
            where = f"{path.name}:{node.lineno}"
            head = name.split(".")[0]
            short = name.split(".")[-1]
            if head in aliases:
                full = aliases[head] + name[len(head):]
                library = full.split(".")[0]
                sheet["procedures"].setdefault(library, {}).setdefault(full, []).append(where)
            if short in READERS:
                for a in node.args[:1]:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        sheet["inputs"].append({"file": a.value, "where": where})
            if short in RANDOM and (head in aliases or name in RANDOM):
                args = ", ".join(ast.unparse(a) for a in node.args)
                sheet["randomness"].append({"call": f"{name}({args})", "where": where})
            if short in WRITERS and short != "open":
                sheet["outputs"].append({"what": ast.unparse(node)[:100], "where": where})
            if name == "print":
                for a in node.args:
                    text = ast.unparse(a)
                    sheet["outputs"].append({"what": text[:100], "where": where})
            if isinstance(node.func, ast.Name) and node.func.id in {"read_wells", "load_data"}:
                for a in node.args[:1]:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        sheet["inputs"].append({"file": a.value, "where": where})
        for node in ast.walk(tree):  # string paths passed to the script's own readers
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and "read" in node.func.id.lower():
                for a in node.args[:1]:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str) and \
                            not any(i["file"] == a.value for i in sheet["inputs"]):
                        sheet["inputs"].append({"file": a.value, "where": f"{path.name}:{node.lineno}"})
    sheet["stdlib"] = sorted(sheet["stdlib"])
    return sheet


def markdown(sheet):
    out = ["# Methods fact sheet", "", "Every methods sentence should cite one of these lines. Anything the paper says "
           "that is not here is either missing from the code or missing from this sheet.", "", "## Software", "",
           f"- Python {sheet['python']} (the interpreter this sheet was made with; confirm it ran the analysis)"]
    for lib, version in sorted(sheet["third_party"].items()):
        out.append(f"- {lib} {version or '(not installed here; record the version used)'}")
    if sheet["stdlib"]:
        out.append(f"- Standard library: {', '.join(sheet['stdlib'])}")
    out += ["", "## Inputs", ""] + ([f"- `{i['file']}` ({i['where']})" for i in sheet["inputs"]] or ["- none found"])
    out += ["", "## Parameters", ""] + ([f"- `{p['name']} = {p['value']!r}` ({p['where']})" + (f": {p['comment']}" if p["comment"] else "")
                                       for p in sheet["parameters"]] or ["- none found"])
    out += ["", "## Procedures, by library", ""]
    for library, calls in sheet["procedures"].items():
        out.append(f"- **{library}**: " + "; ".join(f"`{c}` ({', '.join(w[:3])}{'…' if len(w) > 3 else ''})"
                                                     for c, w in calls.items()))
    out += ["", "## Randomness", ""] + ([f"- `{r['call']}` ({r['where']})" for r in sheet["randomness"]]
                                       or ["- no random-number generation found"])
    out += ["", "## Outputs", ""] + [f"- `{o['what']}` ({o['where']})" for o in sheet["outputs"]]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scripts", nargs="+", type=Path)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    for script in args.scripts:
        if not script.is_file():
            parser.error(f"{script} is not a file")
    sheet = facts(args.scripts)
    text = markdown(sheet)
    if args.markdown:
        args.markdown.write_text(text + "\n", encoding="utf-8")
    print(json.dumps(sheet, indent=2, default=list) if args.json else text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
