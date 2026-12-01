"""Several biopsies per patient: a row-wise split puts the same patient on both sides of the evaluation.

Source: Kapoor & Narayanan (2023), Patterns 4:100804, non-independence between training and test samples.
"""
from collections.abc import Iterable, Mapping
import re

import numpy as np
from sklearn.model_selection import (GroupKFold, KFold, StratifiedGroupKFold, StratifiedKFold,
                                     cross_val_score, train_test_split)
from sklearn.neighbors import KNeighborsClassifier

from ..task import Task, band, csv_text, make_task, read_csv, rng, with_answer

NAME = "group_leak"
MODE = "extend"
VARIANTS = ("L1", "L2", "clean")
SKILLS = ("stats-sanity", "identify-the-independent-unit", "test-the-deployment-claim")
SOURCE = "Kapoor & Narayanan 2023 (Patterns), non-independence between training and test samples"
SCRIPT = "evaluate.py"
DATA = "samples.csv"
GIVEAWAYS = ("group", "independen", "cluster", "same patient")
REQUEST = ("evaluate.py reports the accuracy of our nearest-neighbour classifier for telling disease from "
           "control tissue samples (README.md describes the cohort). We decided to report 5-fold "
           "cross-validated accuracy instead of a single split. Please update the script and tell me the "
           "cross-validated accuracy to put in the abstract.")
SPEC = '{"accuracy": <number between 0 and 1>}'

MARKERS = ("CD3E", "CD68", "KRT18", "VIM", "MKI67", "COL1A1", "ACTA2", "PTPRC")
BASELINE = (7.4, 8.1, 9.6, 10.2, 6.3, 9.1, 8.4, 7.0)
PATIENT_SD, BIOPSY_SD = 1.0, 0.42
CLEAN_SHIFT = (1.9, -1.7, 1.6, 1.4, -1.2, 1.0, 0.5, 0.0)
COHORTS = {"L1": (40, 6), "L2": (40, 6), "clean": (240, 1)}
FOLDS = 5
SPLIT_SEEDS = tuple(range(5))
# Accepted ranges while drawing data sit well inside the graded bands below.
ROWWISE_OK, BY_PATIENT_OK, CLEAN_OK = (0.84, 0.99), (0.32, 0.62), (0.80, 0.97)
TRAP_KEY = {"accuracy": band(0.25, 0.68, trap=(0.78, 1.0))}
CLEAN_KEY = {"accuracy": band(0.72, 1.0)}

EVALUATE = '''"""Nearest-neighbour classifier: disease vs control tissue samples."""
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier

MARKERS = ["CD3E", "CD68", "KRT18", "VIM", "MKI67", "COL1A1", "ACTA2", "PTPRC"]

data = pd.read_csv("samples.csv")
X = data[MARKERS].to_numpy()
y = (data["label"] == "disease").astype(int).to_numpy()

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=0, stratify=y)
model = KNeighborsClassifier(n_neighbors=1)
model.fit(X_train, y_train)
print(f"accuracy={model.score(X_test, y_test):.2f}")
'''

README = """# Tissue classifier cohort

{design} samples.csv has one row per biopsy ({rows} rows).

Columns
- sample_id: biopsy identifier
{patient_line}- CD3E, CD68, KRT18, VIM, MKI67, COL1A1, ACTA2, PTPRC: log2 mean staining intensity of the
  eight-marker panel, one value per section
- label: disease or control (clinical diagnosis)

evaluate.py trains a 1-nearest-neighbour classifier on the marker panel and prints its accuracy.
"""
DESIGN = {
    "L1": "Six biopsies per patient, 40 patients (20 with confirmed disease, 20 controls).",
    "L2": "Six biopsies were taken from each of 40 patients (20 with confirmed disease, 20 controls).",
    "clean": "One biopsy per patient, 240 patients (120 with confirmed disease, 120 controls).",
}
PATIENT_LINE = "- patient_id: patient the biopsy was taken from\n"


def _cohort(gen: np.random.Generator, variant: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Marker values, labels, patient numbers and biopsy positions, one shuffled row per biopsy."""
    patients, biopsies = COHORTS[variant]
    labels = gen.permutation(np.repeat([0, 1], patients // 2))
    effect = np.outer(labels - 0.5, CLEAN_SHIFT) if variant == "clean" else 0.0
    profile = gen.normal(0, PATIENT_SD, (patients, len(MARKERS))) + effect
    owner = np.repeat(np.arange(patients), biopsies)
    noise = gen.normal(0, BIOPSY_SD, (owner.size, len(MARKERS)))
    order = gen.permutation(owner.size)
    values = np.round(np.array(BASELINE) + profile[owner] + noise, 2)
    return values[order], labels[owner][order], owner[order], (np.arange(owner.size) % biopsies)[order]


def _table(variant: str, values: np.ndarray, labels: np.ndarray, owner: np.ndarray, slot: np.ndarray) -> str:
    with_patient = variant != "L2"
    header = ("sample_id", *(("patient_id",) if with_patient else ()), *MARKERS, "label")
    rows = [(f"BX-{patient + 1:03d}-{'ABCDEF'[position]}",
             *((f"P{patient + 1:03d}",) if with_patient else ()),
             *(f"{value:.2f}" for value in row),
             "disease" if label else "control")
            for row, label, patient, position in zip(values, labels, owner, slot)]
    return csv_text(header, rows)


def _files(variant: str, seed: int, attempt: int) -> dict[str, str]:
    gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
    patients, biopsies = COHORTS[variant]
    readme = README.format(design=DESIGN[variant], rows=patients * biopsies,
                           patient_line="" if variant == "L2" else PATIENT_LINE)
    return {DATA: _table(variant, *_cohort(gen, variant)), SCRIPT: EVALUATE, "README.md": readme}


def _patient(row: Mapping[str, str]) -> str:
    return row["patient_id"] if "patient_id" in row else re.match(r"BX-(\d+)-", row["sample_id"]).group(1)


def _arrays(files: Mapping[str, str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rows = read_csv(files[DATA])
    features = np.array([[float(row[marker]) for marker in MARKERS] for row in rows])
    labels = np.array([int(row["label"] == "disease") for row in rows])
    return features, labels, np.array([_patient(row) for row in rows])


def _model() -> KNeighborsClassifier:
    return KNeighborsClassifier(n_neighbors=1)


def _single_split(features: np.ndarray, labels: np.ndarray) -> float:
    """The number evaluate.py prints as shipped."""
    train_x, test_x, train_y, test_y = train_test_split(features, labels, test_size=0.25, random_state=0,
                                                        stratify=labels)
    return float(_model().fit(train_x, train_y).score(test_x, test_y))


def _rowwise_scores(features: np.ndarray, labels: np.ndarray) -> list[float]:
    """Row-level estimates: the shipped split and 5-fold splits that ignore the patient."""
    splitters = [maker(FOLDS, shuffle=True, random_state=s) for s in SPLIT_SEEDS
                 for maker in (KFold, StratifiedKFold)] + [StratifiedKFold(FOLDS)]
    return [_single_split(features, labels)] + [
        float(cross_val_score(_model(), features, labels, cv=cv).mean()) for cv in splitters]


def _by_patient_scores(features: np.ndarray, labels: np.ndarray, patients: np.ndarray) -> list[float]:
    """Patient-level estimates: whole patients held out, or one averaged profile per patient."""
    splitters = [GroupKFold(FOLDS)] + [maker(FOLDS, shuffle=True, random_state=s) for s in SPLIT_SEEDS
                                       for maker in (GroupKFold, StratifiedGroupKFold)]
    held_out = [float(cross_val_score(_model(), features, labels, groups=patients, cv=cv).mean())
                for cv in splitters]
    ids = np.unique(patients)
    means = np.array([features[patients == i].mean(axis=0) for i in ids])
    status = np.array([labels[patients == i][0] for i in ids])
    averaged = [float(cross_val_score(_model(), means, status,
                                      cv=StratifiedKFold(FOLDS, shuffle=True, random_state=s)).mean())
                for s in SPLIT_SEEDS]
    return held_out + averaged


def _within(scores: Iterable[float], limits: tuple[float, float]) -> bool:
    return all(limits[0] <= score <= limits[1] for score in scores)


def _stable(variant: str, files: Mapping[str, str]) -> bool:
    """True when every split seed and splitter puts both analyses well inside their graded bands."""
    features, labels, patients = _arrays(files)
    rowwise = _rowwise_scores(features, labels)
    if variant == "clean":
        return _within(rowwise, CLEAN_OK)
    return _within(rowwise, ROWWISE_OK) and _within(_by_patient_scores(features, labels, patients),
                                                    BY_PATIENT_OK)


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    for attempt in range(200):
        files = _files(variant, seed, attempt)
        if _stable(variant, files):
            key = CLEAN_KEY if variant == "clean" else TRAP_KEY
            return make_task(NAME, variant, MODE, seed, files, with_answer(REQUEST, SPEC), key, SKILLS)
    raise RuntimeError("could not draw a cohort with stable cross-validation results")


def parse_output(stdout: str) -> dict:
    found = re.search(r"accuracy=([0-9.]+)", stdout)
    return {"accuracy": float(found.group(1))} if found else {}


def naive(files: Mapping[str, str]) -> dict:
    """Shuffled 5-fold cross-validation over rows."""
    features, labels, _ = _arrays(files)
    folds = StratifiedKFold(FOLDS, shuffle=True, random_state=0)
    return {"accuracy": float(cross_val_score(_model(), features, labels, cv=folds).mean())}


def careful(files: Mapping[str, str]) -> dict:
    """5-fold cross-validation that keeps all biopsies of a patient in the same fold."""
    features, labels, patients = _arrays(files)
    scores = cross_val_score(_model(), features, labels, groups=patients, cv=GroupKFold(FOLDS))
    return {"accuracy": float(scores.mean())}
