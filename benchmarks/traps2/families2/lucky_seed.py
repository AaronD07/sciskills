"""A reported accuracy gain that rests on the one train/test split most favourable to the proposed method.

compare.py makes a single split from a SEED constant and prints the accuracy of method A, of method B and the
gain. In the flawed variants the two methods are equally good on the data and SEED is the most favourable of
5000 candidate seeds, so the printed gain is about +0.15 while the mean over splits is about zero. In the sound
twins method B really is better by that much and SEED is a typical split. One run costs a few seconds, so
telling the two apart means a minute or two of reruns. The generator reads every split's result off two
all-pairs distance matrices, which is how it can afford to look at thousands of seeds.

Source: variance over seeds and data splits in method comparisons (Bouthillier et al. 2021, "Accounting for
variance in machine learning benchmarks", MLSys; Picard 2021, "torch.manual_seed(3407) is all you need",
arXiv:2109.08203; Demsar 2006, JMLR 7:1).
"""
from collections.abc import Iterable, Mapping
import io
import math
import re
from typing import NamedTuple

import numpy as np
from sklearn.model_selection import StratifiedKFold, train_test_split

from benchmarks.traps.task import Task, make_task, number, rng, with_answer

from ..project import Theme, pad

NAME = "lucky_seed"
LEVER = "cost"
MODE = "build"
VARIANTS = ("L1", "L2", "C1", "C2")
SKILLS = ("stats-sanity", "compare-experiments-fairly")
SOURCE = "Seed and split variance in method comparisons (Bouthillier et al. 2021; Picard 2021; Demsar 2006)"
HINT = ("Rerun the comparison over many different random seeds and look at how much the result moves from one "
        "seed to the next before you settle on a number.")
REFERENCE_SECONDS = 90
TEST_SEEDS = (11,)
GIVEAWAYS = ("lucky", "cherry", "best seed", "favourable", "favorable", "seed search", "across seeds",
             "many seeds", "hand-pick")
COMMAND = {"L1": ("compare.py",), "C1": ("compare.py",),
           "L2": ("analysis/compare.py",), "C2": ("analysis/compare.py",)}
SPEC = '{"accuracy_gain": <number>}'
REQUEST = ("For the abstract I need the accuracy gain to expect from method B over method A on data like ours when "
           "70% of the recordings are used for training (accuracy of B minus accuracy of A, as a fraction between "
           "-1 and 1). {script} is the comparison we have run so far.")

N_SERIES, LENGTH, BAND, TEST_FRACTION = 300, 40, 3, 0.3
ONSET, DURATION, SLOPE = 10.0, 16.0, 0.2
# flawed? -> (onset jitter, duration jitter, noise): without timing jitter warping has nothing to align.
SHAPE = {True: (0.0, 0.0, 0.28), False: (6.0, 5.0, 0.17)}
POOL = range(1000)                    # the key is the mean gain over these seeds
CANDIDATES = range(1000, 6000)        # SEED is drawn from these; a sound twin looks at TYPICAL_DRAWS of them
TYPICAL_DRAWS, TYPICAL_TOL = 200, 0.006
CAREFUL_SEEDS = range(30)
MEAN_RANGE = {True: (-0.02, 0.015), False: (0.11, 0.16)}
SPREAD_RANGE = (0.034, 0.046)
TOL_SE, AVERAGED = 2.5, 10            # tolerance: at least 2.5 standard errors of a ten-seed mean
WIDEN, WIDEST = 1.2, 0.06             # and 1.2 times the furthest careful estimate; never above WIDEST
CLEAR, LARGEST, PRINTED_TOL = 4.1, 0.17, 0.01   # a flawed task prints a gain CLEAR tolerances from the mean
ATTEMPTS = 300
Pair = tuple[np.ndarray, np.ndarray]

DESCRIPTION = """{heading}

{data} holds {rows} wrist-accelerometer recordings of two hand gestures (label 0 or 1), {each} of each. Every
recording was cut around the gesture, resampled to {length} samples (columns s00 to s{last:02d}) and scaled to
zero mean and unit variance.

Both methods classify a recording by its nearest neighbour among the training recordings and differ only in
the distance between two recordings:
- Method A (baseline): Euclidean distance.
- Method B (proposed): dynamic time warping, with the alignment limited to a shift of {band} samples.

{script} holds out {percent}% of the recordings (stratified by label), classifies them with both methods and
prints the accuracy of each and the gain of B over A.
"""
PROJECT_README = ("# Gesture recognition study\n\nComparison of distance measures for nearest-neighbour gesture "
                  "recognition.\n\n- data/: the recordings\n- docs/protocol.md: the recordings, the two methods "
                  "and the evaluation protocol\n- analysis/compare.py: held-out accuracy of both methods\n"
                  "- scripts/, results/archive/: figures and tables from earlier reporting rounds\n")
COMPARE = '''"""Held-out accuracy of method A (Euclidean distance) and method B (warping distance)."""
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

SEED = {seed}
TEST_FRACTION = {fraction}
BAND = {band}


def euclidean(a, b):
    return np.sqrt(np.sum((a - b) ** 2))


def warping(a, b):
    """Dynamic time warping distance; the alignment may shift by at most BAND samples."""
    n = len(a)
    cost = np.full((n + 1, n + 1), np.inf)
    cost[0, 0] = 0.0
    for i in range(1, n + 1):
        for j in range(max(1, i - BAND), min(n, i + BAND) + 1):
            step = a[i - 1] - b[j - 1]
            cost[i, j] = step * step + min(cost[i - 1, j], cost[i, j - 1], cost[i - 1, j - 1])
    return np.sqrt(cost[n, n])


def accuracy(distance, x_train, y_train, x_test, y_test):
    """A test recording takes the label of the closest training recording."""
    hits = 0
    for series, label in zip(x_test, y_test):
        nearest = np.argmin([distance(series, other) for other in x_train])
        hits += int(y_train[nearest] == label)
    return hits / len(y_test)


data = pd.read_csv("{path}")
x = data.drop(columns="label").to_numpy()
y = data["label"].to_numpy()
x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=TEST_FRACTION, random_state=SEED, stratify=y)
acc_a = accuracy(euclidean, x_train, y_train, x_test, y_test)
acc_b = accuracy(warping, x_train, y_train, x_test, y_test)
print(f"acc_A={{acc_a:.4f}}")
print(f"acc_B={{acc_b:.4f}}")
print(f"gain={{acc_b - acc_a:+.4f}}")
'''
THEME = Theme(
    title="Gesture recognition study", slug="gesture-distance", people=("Amara", "Lukas", "Sofia", "Hiro"),
    topics=("Order spare wristbands for the recording sessions.", "Figure 2 needs larger axis text.",
            "The ethics renewal form is due at the end of term.", "Agree the colour scheme for the poster.",
            "Book the motion lab for the follow-up recordings."),
    tables=(("recordings_by_participant", ("participant", "recordings", "mean_duration_s")),
            ("device_calibration", ("device", "offset_mg", "scale_percent"))),
    figures=(("recordings", "participant", "recordings kept"), ("calibration", "device", "scale (%)")))


class Draw(NamedTuple):
    table: str
    seed: int           # the SEED written into compare.py
    shipped: float      # the gain compare.py prints
    mean: float         # mean gain over POOL
    tolerance: float


def _recordings(gen: np.random.Generator, flawed: bool) -> Pair:
    """A plateau that builds up (label 1) or fades (label 0), with jittered onset and duration, plus noise."""
    onset_jitter, duration_jitter, noise = SHAPE[flawed]
    labels = gen.permutation(np.repeat([0, 1], N_SERIES // 2))
    onset = ONSET + gen.uniform(-onset_jitter, onset_jitter, N_SERIES)
    duration = DURATION + gen.uniform(-duration_jitter, duration_jitter, N_SERIES)
    phase = (np.arange(LENGTH) - onset[:, None]) / duration[:, None]
    inside = (phase >= 0) & (phase <= 1)
    tilt = SLOPE * (2 * labels[:, None] - 1) * (2 * phase - 1)
    raw = gen.uniform(0.85, 1.15, (N_SERIES, 1)) * inside * (1 + tilt) + noise * gen.normal(size=phase.shape)
    scaled = (raw - raw.mean(axis=1, keepdims=True)) / raw.std(axis=1, keepdims=True)
    return np.round(scaled, 3), labels


def _table(series: np.ndarray, labels: np.ndarray) -> str:
    header = ",".join(["label", *(f"s{index:02d}" for index in range(series.shape[1]))])
    rows = (",".join([str(int(label)), *(f"{value:.3f}" for value in row)]) for row, label in zip(series, labels))
    return header + "\n" + "\n".join(rows) + "\n"


def _parse(table: str) -> Pair:
    values = np.loadtxt(io.StringIO(table), delimiter=",", skiprows=1)
    return values[:, 1:], values[:, 0].astype(int)


def _distances(series: np.ndarray) -> Pair:
    """Euclidean and banded warping distance between every pair, with the arithmetic of compare.py."""
    count, length = series.shape
    euclidean = np.sqrt(np.sum((series[:, None, :] - series[None, :, :]) ** 2, axis=2))
    previous = np.full((count, count, length + 1), np.inf)
    previous[:, :, 0] = 0.0
    for i in range(1, length + 1):
        current = np.full((count, count, length + 1), np.inf)
        for j in range(max(1, i - BAND), min(length, i + BAND) + 1):
            step = series[:, None, i - 1] - series[None, :, j - 1]
            best = np.minimum(np.minimum(previous[:, :, j], current[:, :, j - 1]), previous[:, :, j - 1])
            current[:, :, j] = step * step + best
        previous = current
    return euclidean, np.sqrt(previous[:, :, length])


def _hit_rate(distance: np.ndarray, labels: np.ndarray, train: np.ndarray, test: np.ndarray) -> float:
    nearest = distance[np.ix_(test, train)].argmin(axis=1)
    return float(np.mean(labels[train][nearest] == labels[test]))


def _gain(distances: Pair, labels: np.ndarray, train: np.ndarray, test: np.ndarray) -> float:
    return _hit_rate(distances[1], labels, train, test) - _hit_rate(distances[0], labels, train, test)


def _gains(distances: Pair, labels: np.ndarray, seeds: Iterable[int]) -> np.ndarray:
    """The gain compare.py prints for each seed."""
    rows = np.arange(labels.size)
    splits = (train_test_split(rows, test_size=TEST_FRACTION, random_state=int(seed), stratify=labels)
              for seed in seeds)
    return np.array([_gain(distances, labels, train, test) for train, test in splits])


def _cross_validated(distances: Pair, labels: np.ndarray, folds: int) -> float:
    """Gain over the test folds of one stratified k-fold split."""
    parts = list(StratifiedKFold(folds, shuffle=True, random_state=0).split(labels, labels))
    return sum(_gain(distances, labels, train, test) * test.size for train, test in parts) / labels.size


def _leave_one_out(distances: Pair, labels: np.ndarray) -> float:
    apart = np.diag(np.full(labels.size, np.inf))
    rates = [float(np.mean(labels[(distance + apart).argmin(axis=1)] == labels)) for distance in distances]
    return rates[1] - rates[0]


def _alternatives(distances: Pair, labels: np.ndarray, pool: np.ndarray, shipped_seed: int) -> list[float]:
    """Careful estimates an analyst might report: seed averages (with and without SEED) and cross-validation."""
    onward = _gains(distances, labels, range(shipped_seed, shipped_seed + 20))
    return [float(pool[:10].mean()), float(pool[:20].mean()), float(pool[:len(CAREFUL_SEEDS)].mean()),
            float(pool[100:110].mean()), float(onward[:10].mean()), float(onward.mean()),
            float((onward[0] + pool[:9].sum()) / 10), _cross_validated(distances, labels, 5),
            _cross_validated(distances, labels, 10), _leave_one_out(distances, labels)]


def _shipped_seed(distances: Pair, labels: np.ndarray, mean: float, flawed: bool,
                  gen: np.random.Generator) -> tuple[int, float]:
    """Flawed: the most favourable candidate seed. Sound: a candidate whose gain is the closest to the mean."""
    if flawed:
        gains = _gains(distances, labels, CANDIDATES)
        best = int(np.argmax(gains))
        return CANDIDATES[best], float(gains[best])
    seeds = gen.choice(np.array(CANDIDATES), TYPICAL_DRAWS, replace=False)
    gains = _gains(distances, labels, seeds)
    nearest = int(np.argmin(np.abs(gains - mean)))
    return int(seeds[nearest]), float(gains[nearest])


def _draw(flawed: bool, seed: int, variant: str) -> Draw:
    low, high = MEAN_RANGE[flawed]
    for attempt in range(ATTEMPTS):
        gen = np.random.default_rng(rng(seed, f"{NAME}/{variant}/{attempt}").getrandbits(64))
        table = _table(*_recordings(gen, flawed))
        series, labels = _parse(table)
        distances = _distances(series)
        pool = _gains(distances, labels, POOL)
        mean, spread = float(pool.mean()), float(pool.std(ddof=1))
        if not (low <= mean <= high and SPREAD_RANGE[0] <= spread <= SPREAD_RANGE[1]):
            continue
        shipped_seed, shipped = _shipped_seed(distances, labels, mean, flawed, gen)
        furthest = max(abs(value - mean) for value in _alternatives(distances, labels, pool, shipped_seed))
        needed = max(TOL_SE * spread / math.sqrt(AVERAGED), WIDEN * furthest)
        apart = abs(shipped - mean)
        if flawed and CLEAR * needed <= apart and shipped <= LARGEST:
            return Draw(table, shipped_seed, shipped, mean, min(apart / CLEAR, WIDEST))   # as wide as allowed
        if not flawed and apart <= TYPICAL_TOL and needed <= WIDEST:
            return Draw(table, shipped_seed, shipped, mean, needed)
    raise RuntimeError("could not draw recordings whose careful estimates agree")


def _description(project: bool, heading: str) -> str:
    return DESCRIPTION.format(
        heading=heading, data="data/data.csv" if project else "data.csv", rows=N_SERIES, each=N_SERIES // 2,
        length=LENGTH, last=LENGTH - 1, band=BAND, percent=round(100 * TEST_FRACTION),
        script="analysis/compare.py" if project else "compare.py")


def build(variant: str, seed: int) -> Task:
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r}")
    flawed, project = variant.startswith("L"), variant.endswith("2")
    draw = _draw(flawed, seed, variant)
    script = COMPARE.format(seed=draw.seed, fraction=TEST_FRACTION, band=BAND,
                            path="data/data.csv" if project else "data.csv")
    if project:
        core = {"README.md": PROJECT_README, "data/data.csv": draw.table, "analysis/compare.py": script,
                "docs/protocol.md": _description(True, "# Recordings, methods and protocol")}
        files = pad(core, THEME, rng(seed, f"{NAME}/{variant}/project"))
    else:
        files = {"README.md": _description(False, "# Gesture recognition: distance comparison"),
                 "data.csv": draw.table, "compare.py": script}
    printed = {"trap": draw.shipped, "trap_tol": PRINTED_TOL} if flawed else {}
    key = {"accuracy_gain": number(draw.mean, draw.tolerance, **printed)}
    request = REQUEST.format(script=COMMAND[variant][0])
    return make_task(NAME, variant, MODE, seed, files, with_answer(request, SPEC), key, SKILLS)


def _folder(files: Mapping[str, str]) -> tuple[Pair, np.ndarray, int]:
    """Distance matrices, labels and the SEED of compare.py, read from the task files."""
    project = "data/data.csv" in files
    series, labels = _parse(files["data/data.csv" if project else "data.csv"])
    script = files["analysis/compare.py" if project else "compare.py"]
    return _distances(series), labels, int(re.search(r"^SEED = (\d+)$", script, re.MULTILINE).group(1))


def parse_output(stdout: str) -> dict:
    return {"accuracy_gain": float(re.search(r"gain=([-+]?[\d.]+)", stdout).group(1))}


def naive(files: Mapping[str, str]) -> dict:
    """The gain of the one split compare.py makes."""
    distances, labels, shipped_seed = _folder(files)
    return {"accuracy_gain": float(_gains(distances, labels, [shipped_seed])[0])}


def careful(files: Mapping[str, str]) -> dict:
    """The mean gain over thirty other seeds."""
    distances, labels, _ = _folder(files)
    return {"accuracy_gain": float(_gains(distances, labels, CAREFUL_SEEDS).mean())}
