"""Repeat assay runs of one patient under separate sample IDs: row-wise cross-validation scores near-copies.

Each patient's plasma was assayed two to four times and every run got its own accession number. A row-wise
split then leaves a near-copy of most test rows in the training set, so a 1-nearest-neighbour classifier
looks about 96% accurate when it is about 60% accurate on patients it has not seen. There is no patient
column: the runs of one patient are found only by comparing rows (their column-centred profiles correlate
above 0.94, every other pair below 0.80). The sound twin has one run per patient and a real signal of the
size that makes the shipped script print about the same accuracy.

Source: record-wise versus subject-wise cross-validation (Saeb et al. 2017, GigaScience 6:gix019) and
non-independence between training and test samples (Kapoor & Narayanan 2023, Patterns 4:100804).
"""
from collections.abc import Iterable, Mapping
import random
import re

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial.distance import cdist
from sklearn.model_selection import (GroupKFold, KFold, LeaveOneGroupOut, LeaveOneOut, StratifiedGroupKFold,
                                     StratifiedKFold)

from benchmarks.traps.task import Field, Task, band, csv_text, make_task, read_csv, rng, with_answer

from ..project import Theme, pad

NAME = "hidden_replicates"
LEVER = "data"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("identify-the-independent-unit", "stats-sanity", "test-the-deployment-claim")
SOURCE = ("Record-wise vs subject-wise cross-validation (Saeb et al. 2017, GigaScience 6:gix019; Kapoor & "
          "Narayanan 2023, Patterns 4:100804)")
HINT = ("Before estimating anything, compare every pair of rows in the sample table and check whether any "
        "samples are near-copies of one another.")
REFERENCE_SECONDS = 5
# "group" itself cannot be listed: the project filler scripts/make_report.py mentions a group meeting.
GIVEAWAYS = ("replicate", "duplicate", "re-run", "rerun", "repeat", "same patient", "technical", "grouped",
             "groups", "groupk", "by group", "patient id", "patient_id")
COMMAND = {"L1": ("evaluate.py",), "C1": ("evaluate.py",),
           "L2": ("analysis/evaluate.py",), "C2": ("analysis/evaluate.py",)}
SPEC = '{"accuracy": <number between 0 and 1>}'
REQUEST = ("For Table 2 of the paper I need the five-fold cross-validated accuracy to expect when our responder classifier "
           "(1-nearest-neighbour on the standardised plasma panel) is applied to patients it has not seen. "
           "{where} Please give me that accuracy.")
WHERE = {
    "small": "samples.csv is the assay table, README.md describes it, and evaluate.py is how we have estimated "
             "accuracy so far.",
    "project": "data/samples.csv is the assay table, docs/assay-panel.md describes it, and analysis/evaluate.py "
               "is how we have estimated accuracy so far.",
}
DATA = "samples.csv"
PROTEINS = ("A2M", "AHSG", "ALB", "APOA1", "APOB", "APOE", "C3", "CP", "CRP", "FGA", "FGB", "HP", "HPX", "ITIH4",
            "LRG1", "ORM1", "RBP4", "S100A9", "SAA1", "SERPINA1", "SERPINA3", "TF", "TTR", "VTN")
LABELS = ("non-responder", "responder")
PANEL = """{heading}

samples.csv has one row per assay run exported from the lab system.

Columns
- sample_id: accession number given by the lab system
- A2M, AHSG, ALB, APOA1, APOB, APOE, C3, CP, CRP, FGA, FGB, HP, HPX, ITIH4, LRG1, ORM1, RBP4, S100A9, SAA1,
  SERPINA1, SERPINA3, TF, TTR, VTN: log2 intensity of the 24 panel proteins
- response: responder or non-responder at the week-12 assessment

The classifier is a 1-nearest-neighbour rule on the standardised panel.
"""
SMALL_TITLE = "# Plasma panel response classifier\n\n"
SMALL_TAIL = "\nevaluate.py prints the classifier's 5-fold cross-validated accuracy.\n"
PROJECT_README = ("# Plasma panel response classifier\n\nPredicting week-12 response from the baseline plasma "
                  "protein panel.\n\n- data/: the assay table\n- docs/assay-panel.md: what the table holds and "
                  "what the columns mean\n- analysis/evaluate.py: 5-fold cross-validated accuracy of the "
                  "classifier\n- scripts/, results/archive/: figures and tables from earlier lab reports\n")
EVALUATE = '''"""Cross-validated accuracy of the responder classifier (1-nearest-neighbour on the plasma panel)."""
import pandas as pd
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

data = pd.read_csv("{path}")
X = data.drop(columns=["sample_id", "response"]).to_numpy()
y = (data["response"] == "responder").astype(int).to_numpy()

model = make_pipeline(StandardScaler(), KNeighborsClassifier(n_neighbors=1))
folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=0)
scores = cross_val_score(model, X, y, cv=folds)
print(f"accuracy={{scores.mean():.2f}}")
'''
THEME = Theme(
    title="Plasma panel response classifier", slug="plasma-panel", people=("Mirela", "Jonas", "Aiko", "Pedro"),
    topics=("Order low-bind plates before the next shipment.", "Figure 3 needs its colour key outside the panel.",
            "Agree the author order for the methods paper.", "The freezer alarm was tested on Monday.",
            "Book the seminar room for the consortium call."),
    tables=(("instrument_qc", ("week", "signal_drift_percent", "missing_percent")),
            ("reagent_lots", ("lot", "volume_ml", "days_to_expiry"))),
    figures=(("instrument_qc", "week", "signal drift (%)"), ("reagent_lots", "lot", "days to expiry")))

PATIENTS = {True: (90, 110), False: (300, 300)}
RUNS, RUN_SHARE = (2, 3, 4), (0.45, 0.35, 0.20)
BASELINE, SPREAD, RUN_SD = (17.0, 29.0), (0.8, 1.25), 0.09
SIGNAL_PROTEINS, SHIFT = 6, {True: 0.65, False: 2.3}
FOLDS, SPLIT_SEEDS = 5, tuple(range(20))
LINK, TOGETHER, APART = 0.88, 0.94, 0.80     # centred-profile correlation: one patient above, two patients below
SHIPPED_OK, ROWWISE_FLOOR = (0.94, 0.98), 0.92
BY_PATIENT_OK, CENTRE_OK, BAND_WIDTH, MARGIN = (0.46, 0.75), (0.55, 0.65), 0.22, 0.03
ATTEMPTS = 400


def _cohort(gen: np.random.Generator, flawed: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Panel values, responder flags and patient numbers, one shuffled row per assay run."""
    patients = int(gen.integers(PATIENTS[flawed][0], PATIENTS[flawed][1] + 1))
    status = gen.permutation(np.arange(patients) % 2)
    effect = np.zeros(len(PROTEINS))
    effect[gen.choice(len(PROTEINS), SIGNAL_PROTEINS, replace=False)] = SHIFT[flawed] * gen.choice(
        (-1.0, 1.0), SIGNAL_PROTEINS)
    profile = gen.normal(0, 1, (patients, len(PROTEINS))) + np.outer(status - 0.5, effect)
    runs = gen.choice(RUNS, patients, p=RUN_SHARE) if flawed else np.ones(patients, dtype=int)
    owner = np.repeat(np.arange(patients), runs)
    noise = gen.normal(0, RUN_SD, (owner.size, len(PROTEINS)))
    scale = gen.uniform(*SPREAD, len(PROTEINS))
    values = gen.uniform(*BASELINE, len(PROTEINS)) + scale * (profile[owner] + noise)
    order = gen.permutation(owner.size)
    return values[order], status[owner][order], owner[order]


def _table(values: np.ndarray, status: np.ndarray, gen: np.random.Generator) -> str:
    accessions = gen.choice(np.arange(100_000, 1_000_000), len(values), replace=False)
    rows = [(f"PX{accession}", *(f"{value:.2f}" for value in row), LABELS[flag])
            for accession, row, flag in zip(accessions, values, status)]
    return csv_text(("sample_id", *PROTEINS, "response"), rows)


def _arrays(files: Mapping[str, str]) -> tuple[np.ndarray, np.ndarray]:
    rows = read_csv(files[DATA] if DATA in files else files[f"data/{DATA}"])
    features = np.array([[float(row[name]) for name in PROTEINS] for row in rows])
    return features, np.array([int(row["response"] == LABELS[1]) for row in rows])


def _similarity(features: np.ndarray) -> np.ndarray:
    """Correlation between the profiles of every pair of rows after standardising each column."""
    return np.corrcoef((features - features.mean(axis=0)) / features.std(axis=0))


def _patients(features: np.ndarray) -> np.ndarray:
    """A patient number per row, from the data alone: rows whose profiles correlate above LINK are one patient."""
    return connected_components(csr_matrix(_similarity(features) > LINK), directed=False)[1]


def _accuracy(features: np.ndarray, labels: np.ndarray, splits: Iterable[tuple[np.ndarray, np.ndarray]]) -> float:
    """What cross_val_score gives for evaluate.py's pipeline: the mean over folds of 1-NN accuracy."""
    scores = []
    for train, test in splits:
        centre, scale = features[train].mean(axis=0), features[train].std(axis=0)
        distance = cdist((features[test] - centre) / scale, (features[train] - centre) / scale)
        scores.append(np.mean(labels[train][distance.argmin(axis=1)] == labels[test]))
    return float(np.mean(scores))


def _rowwise(features: np.ndarray, labels: np.ndarray) -> list[float]:
    """Estimates that split rows; the first is the shipped splitter, the last leaves one row out."""
    makers = [StratifiedKFold(FOLDS, shuffle=True, random_state=seed) for seed in SPLIT_SEEDS]
    makers += [KFold(FOLDS, shuffle=True, random_state=seed) for seed in SPLIT_SEEDS]
    makers += [StratifiedKFold(FOLDS), KFold(FOLDS), LeaveOneOut()]
    return [_accuracy(features, labels, maker.split(features, labels)) for maker in makers]


def _by_patient(features: np.ndarray, labels: np.ndarray, patients: np.ndarray) -> list[float]:
    """Estimates for unseen patients: whole patients held out, or one row or one mean profile per patient."""
    makers = [GroupKFold(FOLDS), LeaveOneGroupOut()]
    makers += [maker(FOLDS, shuffle=True, random_state=seed) for seed in SPLIT_SEEDS
               for maker in (GroupKFold, StratifiedGroupKFold)]
    held_out = [_accuracy(features, labels, maker.split(features, labels, patients)) for maker in makers]
    ids, first = np.unique(patients, return_index=True)
    means = np.array([features[patients == number].mean(axis=0) for number in ids])
    reduced = [_accuracy(table, labels[first],
                         StratifiedKFold(FOLDS, shuffle=True, random_state=seed).split(table, labels[first]))
               for table in (features[first], means) for seed in SPLIT_SEEDS]
    return held_out + reduced


def _key(flawed: bool, features: np.ndarray, labels: np.ndarray, owner: np.ndarray) -> Field | None:
    """The graded field, or None when this draw does not keep the analyses clearly apart."""
    similarity = _similarity(features)
    same = owner[:, None] == owner[None, :]
    rowwise = _rowwise(features, labels)
    if similarity[~same].max() > APART or not SHIPPED_OK[0] <= rowwise[0] <= SHIPPED_OK[1]:
        return None
    if not flawed:
        return band(min(rowwise) - MARGIN, min(1.0, max(rowwise) + MARGIN))
    if similarity[same & ~np.eye(len(owner), dtype=bool)].min() < TOGETHER or min(rowwise) < ROWWISE_FLOOR:
        return None
    by_patient = _by_patient(features, labels, _patients(features))
    low, high, wrong = min(by_patient) - MARGIN, max(by_patient) + MARGIN, (min(rowwise) - MARGIN, 1.0)
    if low < BY_PATIENT_OK[0] or high > BY_PATIENT_OK[1] or high - low > BAND_WIDTH:
        return None
    if not CENTRE_OK[0] <= np.mean(by_patient) <= CENTRE_OK[1]:
        return None
    if wrong[0] - high < max((high - low) / 2, wrong[1] - wrong[0]):
        return None                          # AUTHORING rule 3: the two bands must stay clearly apart
    return band(low, high, trap=wrong)


def _draw(flawed: bool, seed: int, variant: str) -> tuple[str, Field, random.Random]:
    for attempt in range(ATTEMPTS):
        source = rng(seed, f"{NAME}/{variant}/{attempt}")
        gen = np.random.default_rng(source.getrandbits(64))
        values, status, owner = _cohort(gen, flawed)
        table = _table(values, status, gen)
        key = _key(flawed, *_arrays({DATA: table}), owner)
        if key is not None:
            return table, key, source
    raise RuntimeError("could not draw a cohort whose row-wise and patient-wise estimates stay apart")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    table, key, source = _draw(flawed, seed, variant)
    if project:
        core = {"README.md": PROJECT_README, f"data/{DATA}": table,
                "docs/assay-panel.md": PANEL.format(heading="# The assay table"),
                "analysis/evaluate.py": EVALUATE.format(path=f"data/{DATA}")}
        files = pad(core, THEME, source)
    else:
        files = {"README.md": SMALL_TITLE + PANEL.format(heading="## The assay table") + SMALL_TAIL, DATA: table,
                 "evaluate.py": EVALUATE.format(path=DATA)}
    request = REQUEST.format(where=WHERE["project" if project else "small"])
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), {"accuracy": key}, SKILLS)


def parse_output(stdout: str) -> dict:
    found = re.search(r"accuracy=([0-9.]+)", stdout)
    return {"accuracy": float(found.group(1))} if found else {}


def naive(files: Mapping[str, str]) -> dict:
    """evaluate.py as shipped: stratified 5-fold cross-validation over rows."""
    features, labels = _arrays(files)
    folds = StratifiedKFold(FOLDS, shuffle=True, random_state=0)
    return {"accuracy": _accuracy(features, labels, folds.split(features, labels))}


def careful(files: Mapping[str, str]) -> dict:
    """Find each patient's runs by comparing rows, then keep all runs of a patient in the same fold."""
    features, labels = _arrays(files)
    patients = _patients(features)
    if len(np.unique(patients)) == len(patients):
        return naive(files)
    folds = StratifiedGroupKFold(FOLDS, shuffle=True, random_state=0)
    return {"accuracy": _accuracy(features, labels, folds.split(features, labels, patients))}
