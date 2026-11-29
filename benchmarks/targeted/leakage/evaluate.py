"""Accuracy of a nearest-neighbour classifier for disease versus control samples.

Reads samples.csv, holds out 25% of samples as a test set, classifies each test
sample by its nearest training sample, and prints the test accuracy.
"""
import csv
import math
import random

TEST_FRACTION = 0.25
SEED = 0


def load(path):
    with open(path) as handle:
        rows = list(csv.DictReader(handle))
    genes = [c for c in rows[0] if c.startswith("gene")]
    return [([float(r[g]) for g in genes], r["status"], r["patient"]) for r in rows]


def nearest_label(x, train):
    return min(train, key=lambda t: math.dist(x, t[0]))[1]


def accuracy(samples, seed=SEED):
    rng = random.Random(seed)
    shuffled = samples[:]
    rng.shuffle(shuffled)
    cut = int(len(shuffled) * (1 - TEST_FRACTION))
    train, test = shuffled[:cut], shuffled[cut:]
    correct = sum(nearest_label(x, train) == label for x, label, _ in test)
    return correct / len(test)


if __name__ == "__main__":
    print(f"accuracy={accuracy(load('samples.csv')):.3f}")
