"""Scan Python analysis code for common statistical mistakes.

    python3 stats_scan.py path/to/project_or_file.py [--json]

Rules:
  multiple-tests   a hypothesis test called inside a loop or comprehension, with
                   no multiple-comparison correction anywhere in the file
  fit-before-split a scaler, imputer, encoder, feature selector or PCA is fitted
                   before the train/test split in the same scope, so test data
                   leaks into training
  fit-on-test      .fit or .fit_transform called on a name that says it is test data
  ddof             np.std / np.var without ddof: NumPy defaults to the population
                   formula (ddof=0), pandas to the sample formula (ddof=1)

A finding is a place to look. Whether it is wrong depends on the study design.
Standard library only.
"""
import argparse
import ast
import json
from pathlib import Path
import sys

TESTS = {"ttest_ind", "ttest_rel", "ttest_1samp", "mannwhitneyu", "wilcoxon", "pearsonr", "spearmanr",
         "kendalltau", "chi2_contingency", "fisher_exact", "f_oneway", "kruskal", "ks_2samp", "ranksums",
         "anderson_ksamp", "binomtest", "shapiro", "normaltest", "brunnermunzel"}
CORRECTIONS = {"multipletests", "fdrcorrection", "false_discovery_control", "bonferroni", "holm",
               "fdr_bh", "benjamini_hochberg", "p_adjust"}
PREPROCESSORS = {"StandardScaler", "MinMaxScaler", "RobustScaler", "MaxAbsScaler", "Normalizer",
                 "SimpleImputer", "KNNImputer", "IterativeImputer", "OneHotEncoder", "OrdinalEncoder",
                 "LabelEncoder", "TargetEncoder", "PCA", "TruncatedSVD", "SelectKBest", "SelectPercentile",
                 "VarianceThreshold", "RFE", "PolynomialFeatures", "QuantileTransformer", "PowerTransformer"}
SPLITS = {"train_test_split", "KFold", "StratifiedKFold", "GroupKFold", "ShuffleSplit", "cross_val_score",
          "cross_validate", "cross_val_predict", "GridSearchCV", "RandomizedSearchCV", "TimeSeriesSplit"}


def call_name(node):
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return None


def walk_scope(node):
    """ast.walk that does not descend into nested functions or classes (their own scopes)."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
        return
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        for child in ast.iter_child_nodes(current):
            if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                stack.append(child)


def first_arg_name(node):
    if node.args and isinstance(node.args[0], ast.Name):
        return node.args[0].id
    return None


class Scanner(ast.NodeVisitor):
    def __init__(self, path, lines, has_correction):
        self.path, self.lines, self.findings = path, lines, []
        self.loop_depth, self.has_correction = 0, has_correction

    def add(self, node, rule, severity, message):
        line = getattr(node, "lineno", 0)
        text = self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""
        self.findings.append({"file": self.path, "line": line, "rule": rule, "severity": severity,
                              "message": message, "text": text})

    def visit_loop(self, node):
        self.loop_depth += 1
        self.generic_visit(node)
        self.loop_depth -= 1

    visit_For = visit_AsyncFor = visit_While = visit_loop
    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_loop

    def visit_Call(self, node):
        name = call_name(node)
        if name in TESTS and self.loop_depth and not self.has_correction:
            self.add(node, "multiple-tests", "warning",
                     f"{name} inside a loop with no multiple-comparison correction in this file; "
                     "with 20 tests at p < 0.05, one false positive is expected by chance")
        if name in {"fit", "fit_transform"}:
            arg = first_arg_name(node)
            if arg and "test" in arg.lower():
                self.add(node, "fit-on-test", "error", f"{name}({arg}, ...): fitting on test data leaks it into the model")
        if name in {"std", "var"} and (dotted(node.func) or "").split(".")[0] in {"np", "numpy"}:
            if not any(k.arg == "ddof" for k in node.keywords):
                self.add(node, "ddof", "info",
                         f"np.{name} without ddof uses the population formula (ddof=0); pandas uses ddof=1. "
                         "State which one the analysis needs")
        self.generic_visit(node)

    def check_scope(self, body):
        """Preprocessing fitted before a split, in source order within one scope."""
        fits, splits = [], []
        for stmt in body:
            for node in walk_scope(stmt):
                if not isinstance(node, ast.Call):
                    continue
                name = call_name(node)
                if name in {"fit", "fit_transform"} and isinstance(node.func, ast.Attribute):
                    target = node.func.value
                    built = call_name(target) if isinstance(target, ast.Call) else None
                    owner = built or (target.id if isinstance(target, ast.Name) else None)
                    fits.append((node.lineno, node, owner))
                elif name in SPLITS:
                    splits.append(node.lineno)
        if not splits:
            return
        first_split = min(splits)
        constructed = self.preprocessor_names(body)
        for line, node, owner in fits:
            if line < first_split and owner and (owner in PREPROCESSORS or owner in constructed):
                self.add(node, "fit-before-split", "warning",
                         f"{owner} is fitted before the train/test split on line {first_split}; "
                         "fit preprocessing on the training data only, ideally inside a Pipeline")

    @staticmethod
    def preprocessor_names(body):
        names = set()
        for stmt in body:
            for node in walk_scope(stmt):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and call_name(node.value) in PREPROCESSORS:
                    names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        return names

    def visit_Module(self, node):
        self.check_scope(node.body)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.check_scope(node.body)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef


def python_files(root):
    root = Path(root)
    if root.is_file():
        return [root]
    skip = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", ".lake"}
    return sorted(p for p in root.rglob("*.py") if not any(part in skip for part in p.parts))


def scan_source(rel, source):
    tree = ast.parse(source)
    has_correction = any(isinstance(n, (ast.Name, ast.Attribute, ast.Constant)) and
                         (getattr(n, "id", None) or getattr(n, "attr", None) or
                          (n.value if isinstance(getattr(n, "value", None), str) else None)) in CORRECTIONS
                         for n in ast.walk(tree))
    scanner = Scanner(rel, source.splitlines(), has_correction)
    scanner.visit(tree)
    return sorted(scanner.findings, key=lambda f: f["line"])


def scan(root):
    root = Path(root)
    findings, unparsed = [], []
    for path in python_files(root):
        rel = path.name if root.is_file() else path.relative_to(root).as_posix()
        try:
            findings += scan_source(rel, path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeError, OSError):
            unparsed.append(rel)
    return findings, unparsed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.path.exists():
        parser.error(f"{args.path} does not exist")
    findings, unparsed = scan(args.path)
    if args.json:
        print(json.dumps({"findings": findings, "unparsed": unparsed}, indent=2))
    else:
        for f in findings:
            print(f"{f['file']}:{f['line']} [{f['rule']}, {f['severity']}] {f['message']}\n    {f['text']}")
        for rel in unparsed:
            print(f"{rel}: could not parse; not scanned")
        print(f"{len(findings)} finding(s).")
    return 1 if any(f["severity"] != "info" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
