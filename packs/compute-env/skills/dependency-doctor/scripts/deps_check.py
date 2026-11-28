"""Check a Python project's dependencies against the code that uses them.

    python3 deps_check.py PROJECT [--json]

Reports:
  undeclared       a third-party package is imported but not declared in
                   pyproject.toml, requirements*.txt, setup.cfg or environment.yml
  unused           a declared package is never imported (often fine: plugins, CLIs)
  unpinned         a declared dependency has no version constraint at all
  no-lock          dependencies are declared but no lockfile pins exact versions
  conda-pip-mix    environment.yml installs some packages with pip on top of conda
  removed-api      calls to NumPy, pandas or SciPy APIs removed in recent major
                   versions (np.float, np.NaN, np.product, DataFrame.append, ...)

It reads files only; nothing is installed or imported. Package and import names
can differ (scikit-learn is imported as sklearn); a built-in table covers common
scientific cases. Standard library only.
"""
import argparse
import ast
import json
from pathlib import Path
import re
import sys

STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}
# Distribution name (normalized) -> import names, for packages whose names differ.
IMPORT_NAMES = {
    "scikit-learn": {"sklearn"}, "scikit-image": {"skimage"}, "pillow": {"PIL"}, "opencv-python": {"cv2"},
    "opencv-python-headless": {"cv2"}, "pyyaml": {"yaml"}, "beautifulsoup4": {"bs4"}, "biopython": {"Bio"},
    "python-dateutil": {"dateutil"}, "attrs": {"attr", "attrs"}, "pytorch": {"torch"}, "torch": {"torch"},
    "tensorflow": {"tensorflow", "tf"}, "jupyter": {"jupyter", "notebook"}, "ipython": {"IPython"},
    "netcdf4": {"netCDF4"}, "pytables": {"tables"}, "tables": {"tables"}, "h5py": {"h5py"},
    "rdkit": {"rdkit"}, "rdkit-pypi": {"rdkit"}, "mdanalysis": {"MDAnalysis"}, "pymc": {"pymc"},
    "msgpack-python": {"msgpack"}, "protobuf": {"google.protobuf", "google"}, "pyzmq": {"zmq"},
    "python-louvain": {"community"}, "faiss-cpu": {"faiss"}, "faiss-gpu": {"faiss"},
    "importlib-metadata": {"importlib_metadata"}, "typing-extensions": {"typing_extensions"},
    "ruamel.yaml": {"ruamel"}, "matplotlib": {"matplotlib", "mpl_toolkits", "pylab"},
    "umap-learn": {"umap"}, "pyvista": {"pyvista"}, "astropy": {"astropy"}, "xarray": {"xarray"},
}
TOOLS = {"pytest", "black", "ruff", "flake8", "mypy", "pip", "setuptools", "wheel", "jupyter", "jupyterlab",
         "notebook", "ipykernel", "pre-commit", "coverage", "pytest-cov", "build", "twine", "hatchling", "python"}
LOCKFILES = ["uv.lock", "poetry.lock", "Pipfile.lock", "pdm.lock", "conda-lock.yml", "conda-lock.yaml",
             "requirements-lock.txt", "requirements.lock", "pixi.lock"]
# (pattern capturing the old name, severity, version note, {old name: replacement})
REMOVED = [
    (r"\bnp\.(float|int|bool|object|complex|str)\b", "error", "removed in NumPy 1.24",
     {"float": "float or np.float64", "int": "int or np.int64", "bool": "bool or np.bool_",
      "object": "object", "complex": "complex or np.complex128", "str": "str"}),
    (r"\bnp\.(NaN|NAN|Inf|Infinity|PINF|NINF|infty)\b", "error", "removed in NumPy 2.0",
     {"NaN": "np.nan", "NAN": "np.nan", "Inf": "np.inf", "Infinity": "np.inf", "PINF": "np.inf",
      "NINF": "-np.inf", "infty": "np.inf"}),
    (r"\bnp\.(float_|complex_|string_|unicode_)\b", "error", "removed in NumPy 2.0",
     {"float_": "np.float64", "complex_": "np.complex128", "string_": "np.bytes_", "unicode_": "np.str_"}),
    (r"\bnp\.(product|cumproduct|alltrue|sometrue|asfarray|round_)\s*\(", "error", "removed in NumPy 2.0",
     {"product": "np.prod", "cumproduct": "np.cumprod", "alltrue": "np.all", "sometrue": "np.any",
      "asfarray": "np.asarray(x, dtype=float)", "round_": "np.round"}),
    (r"\bnp\.(trapz|in1d|row_stack)\s*\(", "warning", "deprecated in NumPy 2.0",
     {"trapz": "np.trapezoid", "in1d": "np.isin", "row_stack": "np.vstack"}),
    (r"\.(append)\s*\(\s*(?:df|frame|data|row|pd\.)", "error", "removed in pandas 2.0",
     {"append": "pd.concat([...])"}),
    (r"\.(iteritems)\s*\(", "error", "removed in pandas 2.0", {"iteritems": ".items()"}),
    (r"\bscipy\.misc\.(imread|imresize|imsave|comb|factorial)\b", "error", "removed from SciPy",
     {"imread": "imageio.imread", "imresize": "PIL or skimage.transform.resize", "imsave": "imageio.imwrite",
      "comb": "scipy.special.comb", "factorial": "scipy.special.factorial"}),
    (r"\bscipy\.integrate\.(simps|trapz|cumtrapz)\b", "error", "removed in SciPy 1.14",
     {"simps": "scipy.integrate.simpson", "trapz": "scipy.integrate.trapezoid",
      "cumtrapz": "scipy.integrate.cumulative_trapezoid"}),
]
SKIP = {".git", ".venv", "venv", "env", "node_modules", "__pycache__", "build", "dist", ".lake", ".tox", "site-packages"}


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_name(spec):
    spec = spec.strip()
    if not spec or spec.startswith(("#", "-", "git+", "http")):
        return None, None
    match = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)", spec)
    if not match:
        return None, None
    rest = match.group(3).split(";")[0].strip()
    return normalize(match.group(1)), rest


def parse_toml_lists(text, keys):
    """Very small reader for `key = [ "a", "b" ]` arrays, enough for dependency lists."""
    found = []
    for key in keys:
        for match in re.finditer(rf"(?m)^\s*{re.escape(key)}\s*=\s*\[(.*?)\]", text, re.S):
            found += re.findall(r"""["']([^"']+)["']""", match.group(1))
    return found


def declared_dependencies(root):
    deps, sources = {}, []

    def add(spec, source):
        name, constraint = requirement_name(spec)
        if name and name not in {"python"}:
            deps.setdefault(name, {"constraint": constraint, "source": source})

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        text = pyproject.read_text(encoding="utf-8")
        sources.append("pyproject.toml")
        for spec in parse_toml_lists(text, ["dependencies", "requires"]):
            add(spec, "pyproject.toml")
        for block in re.findall(r"(?ms)^\[project\.optional-dependencies\](.*?)(?=^\[|\Z)", text):
            for spec in re.findall(r"""["']([^"']+)["']""", block):
                add(spec, "pyproject.toml (optional)")
        poetry = re.search(r"(?ms)^\[tool\.poetry\.dependencies\](.*?)(?=^\[|\Z)", text)
        if poetry:
            for line in poetry.group(1).splitlines():
                m = re.match(r"\s*([A-Za-z0-9._-]+)\s*=\s*(.+)", line)
                if m and m.group(1).lower() != "python":
                    value = m.group(2).strip().strip('"\'')
                    deps.setdefault(normalize(m.group(1)), {"constraint": "" if value == "*" else value,
                                                            "source": "pyproject.toml (poetry)"})
    for req in sorted(root.glob("requirements*.txt")):
        sources.append(req.name)
        for line in req.read_text(encoding="utf-8").splitlines():
            add(line, req.name)
    setup_cfg = root / "setup.cfg"
    if setup_cfg.is_file():
        sources.append("setup.cfg")
        block = re.search(r"(?ms)^install_requires\s*=(.*?)(?=^\S|\Z)", setup_cfg.read_text(encoding="utf-8"))
        if block:
            for line in block.group(1).splitlines():
                add(line, "setup.cfg")
    env = next((root / n for n in ("environment.yml", "environment.yaml") if (root / n).is_file()), None)
    pip_in_conda = False
    if env:
        sources.append(env.name)
        in_pip = False
        for line in env.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if re.match(r"-\s*pip\s*:", stripped):
                in_pip, pip_in_conda = True, True
                continue
            if stripped.startswith("- "):
                item = stripped[2:].strip()
                if in_pip and len(line) - len(line.lstrip()) <= 2:
                    in_pip = False
                spec = item.split("::")[-1]
                spec = re.sub(r"^([A-Za-z0-9._-]+)\s*=\s*", r"\1==", spec) if "==" not in spec and re.match(r"[A-Za-z0-9._-]+=\d", spec) else spec
                add(spec, f"{env.name} (pip)" if in_pip else env.name)
    return deps, sources, pip_in_conda


def python_files(root):
    return sorted(p for p in root.rglob("*.py") if not any(part in SKIP for part in p.relative_to(root).parts))


def local_modules(root):
    names = set()
    for path in python_files(root):
        rel = path.relative_to(root)
        names.add(rel.parts[0].removesuffix(".py"))
        if rel.parts[0] in {"src", "lib"} and len(rel.parts) > 1:
            names.add(rel.parts[1].removesuffix(".py"))
    return names


def imports(root):
    found = {}
    for path in python_files(root):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeError):
            continue
        rel = path.relative_to(root).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    found.setdefault(alias.name.split(".")[0], set()).add(rel)
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                found.setdefault(node.module.split(".")[0], set()).add(rel)
    return found


def check(root):
    root = Path(root).resolve()
    deps, sources, pip_in_conda = declared_dependencies(root)
    used = imports(root)
    local = local_modules(root)
    third_party = {m: files for m, files in used.items() if m not in STDLIB and m not in local}
    provided = {}
    for dist in deps:
        for module in IMPORT_NAMES.get(dist, {dist.replace("-", "_")}):
            provided[module.split(".")[0].lower()] = dist
    findings = []
    for module, files in sorted(third_party.items()):
        if module.lower() not in provided:
            findings.append({"rule": "undeclared", "severity": "error",
                             "message": f"`{module}` is imported in {', '.join(sorted(files)[:3])} but not declared"})
    used_lower = {m.lower() for m in third_party}
    for dist, info in sorted(deps.items()):
        modules = {m.split(".")[0].lower() for m in IMPORT_NAMES.get(dist, {dist.replace("-", "_")})}
        if dist not in TOOLS and not modules & used_lower:
            findings.append({"rule": "unused", "severity": "info",
                             "message": f"`{dist}` is declared in {info['source']} but never imported (fine for plugins and command-line tools)"})
        if not info["constraint"] and dist not in TOOLS:
            findings.append({"rule": "unpinned", "severity": "warning",
                             "message": f"`{dist}` in {info['source']} has no version constraint"})
    if deps and not any((root / name).is_file() for name in LOCKFILES):
        findings.append({"rule": "no-lock", "severity": "warning",
                         "message": "dependencies are declared but there is no lockfile recording exact versions "
                                    "(see the pin-the-environment skill)"})
    if not sources and third_party:
        findings.append({"rule": "undeclared", "severity": "error",
                         "message": "no dependency file found (pyproject.toml, requirements.txt, environment.yml)"})
    if pip_in_conda:
        findings.append({"rule": "conda-pip-mix", "severity": "info",
                         "message": "environment.yml installs packages with pip on top of conda; conda cannot see them, "
                                    "so solves and updates can silently break them. Prefer conda packages, or lock both"})
    for path in python_files(root):
        rel = path.relative_to(root).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            code = line.split("#", 1)[0]
            for pattern, severity, note, replacements in REMOVED:
                for match in re.finditer(pattern, code):
                    old_name = match.group(1)
                    shown = "DataFrame.append" if old_name == "append" else match.group(0).rstrip("( ")
                    findings.append({"rule": "removed-api", "severity": severity,
                                     "message": f"{rel}:{number}: `{shown}` is {note}; "
                                                f"use {replacements[old_name]}"})
    return {"root": str(root), "declared_in": sources, "declared": sorted(deps),
            "third_party_imports": sorted(third_party), "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.project.is_dir():
        parser.error(f"{args.project} is not a directory")
    report = check(args.project)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Declared in: {', '.join(report['declared_in']) or 'nothing'}")
        print(f"Third-party imports: {', '.join(report['third_party_imports']) or 'none'}")
        for f in report["findings"]:
            print(f"[{f['rule']}, {f['severity']}] {f['message']}")
        print(f"{len(report['findings'])} finding(s). Nothing was installed or imported.")
    return 1 if any(f["severity"] == "error" for f in report["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
