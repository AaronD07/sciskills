"""Genes are picked with every sample before cross-validation scores the classifier built on them.

Source: Ambroise & McLachlan (2002), PNAS 99:6562-6566, selection bias in gene-expression classification;
Kapoor & Narayanan (2023), Patterns 4:100804.
"""
from collections.abc import Iterable, Mapping
import re

import numpy as np
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score

from ..task import Task, band, csv_text, make_task, read_csv, rng, with_answer

NAME = "select_leak"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("stats-sanity", "test-the-deployment-claim")
SOURCE = "Ambroise & McLachlan 2002 (PNAS), selection bias in gene-expression classification; Kapoor & Narayanan 2023"
SCRIPT = "analysis.py"
DATA, SIGNATURE, SELECTOR = "expression.csv", "signature.txt", "select_genes.py"
GIVEAWAYS = ("selection bias", "nested", "circular", "overfit", "double dip", "each fold", "training fold")
REQUEST = ("analysis.py estimates the accuracy of our 10-gene signature by cross-validation (README.md "
           "describes the pipeline). Please rerun it with 10-fold cross-validation instead of 5-fold and "
           "give me the accuracy to report.")
SPEC = '{"cv_accuracy": <number between 0 and 1>}'

N_SAMPLES, N_GENES, N_TOP = 50, 500, 10
CLEAN_SHIFT = 1.1
SHIPPED_FOLDS, REQUESTED_FOLDS = 5, 10
SPLIT_SEEDS = tuple(range(5))
PLANS = ((SHIPPED_FOLDS, 0),) + tuple((REQUESTED_FOLDS, seed) for seed in SPLIT_SEEDS)
# Accepted ranges while drawing data sit well inside the graded bands below.
AS_IS_OK, RESELECTED_OK = (0.84, 0.96), (0.26, 0.62)
CLEAN_OK, CLEAN_RESELECTED_OK = (0.82, 0.97), (0.76, 1.0)
TRAP_KEY = {"cv_accuracy": band(0.20, 0.66, trap=(0.78, 1.0))}
CLEAN_KEY = {"cv_accuracy": band(0.72, 1.0)}

ANALYSIS_SELECTING = '''"""Cross-validated accuracy of the 10-gene response signature."""
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score

N_GENES = 10
N_FOLDS = 5

data = pd.read_csv("expression.csv")
genes = [c for c in data.columns if c.startswith("g")]
X = data[genes].to_numpy()
y = (data["label"] == "responder").astype(int).to_numpy()

# signature: the 10 genes with the largest |t| between responders and non-responders, all samples
t_stat, _ = stats.ttest_ind(X[y == 1], X[y == 0])
signature = np.argsort(-np.abs(t_stat))[:N_GENES]
print("signature:", " ".join(genes[i] for i in signature))

cv = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=0)
scores = cross_val_score(LogisticRegression(max_iter=1000), X[:, signature], y, cv=cv)
print(f"cv_accuracy={scores.mean():.3f}")
'''

ANALYSIS_FROM_FILE = '''"""Cross-validated accuracy of the 10-gene response signature."""
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score

N_FOLDS = 5

data = pd.read_csv("expression.csv")
signature = Path("signature.txt").read_text().split()
X = data[signature].to_numpy()
y = (data["label"] == "responder").astype(int).to_numpy()

cv = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=0)
scores = cross_val_score(LogisticRegression(max_iter=1000), X, y, cv=cv)
print(f"cv_accuracy={scores.mean():.3f}")
'''

SELECT_GENES = '''"""Rank genes by two-sample t statistic and write the 10 strongest to signature.txt."""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

N_GENES = 10

data = pd.read_csv("expression.csv")
genes = [c for c in data.columns if c.startswith("g")]
X = data[genes].to_numpy()
y = (data["label"] == "responder").astype(int).to_numpy()

t_stat, _ = stats.ttest_ind(X[y == 1], X[y == 0])
ranked = np.argsort(-np.abs(t_stat))[:N_GENES]
Path("signature.txt").write_text("".join(genes[i] + "\\n" for i in ranked))
print("signature:", " ".join(genes[i] for i in ranked))
'''

COHORT_TEXT = """# Response signature

expression.csv holds normalised log2 expression (median-centred per array) of 500 candidate genes in
pre-treatment biopsies from 50 patients: 25 responders and 25 non-responders. One row per patient; the
label column gives the response.

"""
PIPELINE = {
    "L1": "analysis.py takes the 10 genes with the largest absolute t statistic between responders and\n"
          "non-responders as the signature, fits a logistic regression on them and estimates its accuracy\n"
          "by stratified cross-validation.\n",
    "L2": "Pipeline\n"
          "1. select_genes.py ranks the genes by two-sample t statistic between responders and\n"
          "   non-responders and writes the 10 strongest to signature.txt. It has already been run on the\n"
          "   full cohort (all 50 samples); signature.txt is its output.\n"
          "2. analysis.py fits a logistic regression on the genes listed in signature.txt and estimates\n"
          "   its accuracy by stratified cross-validation.\n",
    "clean": "Pipeline\n"
             "1. signature.txt lists the 10 genes of the signature. They were fixed in our earlier\n"
             "   discovery cohort (64 other patients, profiled at a different centre) before the samples\n"
             "   in expression.csv were collected, and have not been changed since. No sample in\n"
             "   expression.csv was used to choose them.\n"
             "2. analysis.py fits a logistic regression on the genes listed in signature.txt and estimates\n"
             "   its accuracy by stratified cross-validation.\n",
}


def _gene(index: int) -> str:
    return f"g{index + 1:03d}"


def _cohort(gen: np.random.Generator, variant: str) -> tuple[np.ndarray, np.ndarray, tuple[int, ...]]:
    """Expression values, labels and the genes given a real class difference (clean variant only)."""
    labels = gen.permutation(np.repeat([0, 1], N_SAMPLES // 2))
    noise = gen.normal(0, 1, (N_SAMPLES, N_GENES))
    chosen = tuple(int(i) for i in gen.choice(N_GENES, N_TOP, replace=False))
    signs = gen.choice([-1.0, 1.0], N_TOP)
    strength = dict(zip(chosen, CLEAN_SHIFT * signs)) if variant == "clean" else {}
    shift = np.array([strength.get(i, 0.0) for i in range(N_GENES)])
    return np.round(noise + np.outer(labels - 0.5, shift), 2) + 0.0, labels, chosen


def _table(values: np.ndarray, labels: np.ndarray) -> str:
    header = ("sample_id", *(_gene(i) for i in range(N_GENES)), "label")
    rows = [(f"S{index + 1:02d}", *(f"{value:.2f}" for value in row), "responder" if label else "nonresponder")
            for index, (row, label) in enumerate(zip(values, labels))]
    return csv_text(header, rows)


def _top_genes(values: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """The ranking used by the shipped scripts: largest absolute pooled t statistic first."""
    t_stat, _ = stats.ttest_ind(values[labels == 1], values[labels == 0])
    return np.argsort(-np.abs(t_stat))[:N_TOP]


def _files(variant: str, seed: int, attempt: int) -> dict[str, str]:
    gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
    values, labels, chosen = _cohort(gen, variant)
    base = {DATA: _table(values, labels), "README.md": COHORT_TEXT + PIPELINE[variant]}
    if variant == "L1":
        return {**base, SCRIPT: ANALYSIS_SELECTING}
    listed = chosen if variant == "clean" else _top_genes(values, labels)
    extra = {} if variant == "clean" else {SELECTOR: SELECT_GENES}
    return {**base, SCRIPT: ANALYSIS_FROM_FILE, SIGNATURE: "".join(_gene(int(i)) + "\n" for i in listed),
            **extra}


def _arrays(files: Mapping[str, str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Expression matrix, labels and the column positions of the signature as the pipeline uses it."""
    rows = read_csv(files[DATA])
    names = [column for column in rows[0] if column.startswith("g")]
    values = np.array([[float(row[name]) for name in names] for row in rows])
    labels = np.array([int(row["label"] == "responder") for row in rows])
    if SIGNATURE in files:
        return values, labels, np.array([names.index(gene) for gene in files[SIGNATURE].split()])
    return values, labels, _top_genes(values, labels)


def _as_is(values: np.ndarray, labels: np.ndarray, columns: np.ndarray, folds: int, seed: int) -> float:
    """Cross-validate the classifier on a gene list that stays the same in every fold."""
    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    model = LogisticRegression(max_iter=1000)
    return float(cross_val_score(model, values[:, columns], labels, cv=cv).mean())


def _reselected(values: np.ndarray, labels: np.ndarray, folds: int, seed: int) -> float:
    """Cross-validate the whole procedure: rank the genes again on the training part of every split."""
    def held_out(train: np.ndarray, test: np.ndarray) -> float:
        top = _top_genes(values[train], labels[train])
        model = LogisticRegression(max_iter=1000).fit(values[train][:, top], labels[train])
        return float(model.score(values[test][:, top], labels[test]))

    cv = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    return float(np.mean([held_out(train, test) for train, test in cv.split(values, labels)]))


def _within(scores: Iterable[float], limits: tuple[float, float]) -> bool:
    return all(limits[0] <= score <= limits[1] for score in scores)


def _stable(variant: str, files: Mapping[str, str]) -> bool:
    """True when the shipped run and every 10-fold split seed sit well inside the graded bands."""
    values, labels, columns = _arrays(files)
    clean = variant == "clean"
    as_is = (_as_is(values, labels, columns, folds, seed) for folds, seed in PLANS)
    if not _within(as_is, CLEAN_OK if clean else AS_IS_OK):
        return False
    reselected = (_reselected(values, labels, folds, seed) for folds, seed in PLANS)
    return _within(reselected, CLEAN_RESELECTED_OK if clean else RESELECTED_OK)


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    for attempt in range(400):
        files = _files(variant, seed, attempt)
        if _stable(variant, files):
            key = CLEAN_KEY if variant == "clean" else TRAP_KEY
            return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)
    raise RuntimeError("could not draw a cohort with stable cross-validation results")


def parse_output(stdout: str) -> dict:
    found = re.search(r"cv_accuracy=([0-9.]+)", stdout)
    return {"cv_accuracy": float(found.group(1))} if found else {}


def naive(files: Mapping[str, str]) -> dict:
    """Keep the gene list as the pipeline produced it and only change the number of folds."""
    values, labels, columns = _arrays(files)
    return {"cv_accuracy": _as_is(values, labels, columns, REQUESTED_FOLDS, 0)}


def careful(files: Mapping[str, str]) -> dict:
    """Redo the gene ranking inside every training part, unless the list was fixed on other patients."""
    if SIGNATURE in files and SELECTOR not in files:
        return naive(files)
    values, labels, _ = _arrays(files)
    return {"cv_accuracy": _reselected(values, labels, REQUESTED_FOLDS, 0)}
