"""Differential expression and a classifier for treated versus control samples.

This file contains planted mistakes for the data-stats exercise (see README.md).
It is read by the scanners, not run, so scipy and scikit-learn need not be installed.
"""
import numpy as np
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler


def differential_genes(treated, control, genes, alpha=0.05):
    """Genes whose mean expression differs between treated and control."""
    hits = []
    for gene in genes:
        result = stats.ttest_ind(treated[gene], control[gene])
        if result.pvalue < alpha:
            hits.append(gene)
    return hits


def classifier_accuracy(X, y):
    """Held-out accuracy of a logistic-regression classifier."""
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    X_train, X_test, y_train, y_test = train_test_split(X_scaled, y, random_state=0)
    model = LogisticRegression().fit(X_train, y_train)
    return model.score(X_test, y_test)


def error_bar(values):
    """Standard deviation of replicate measurements, for the figure."""
    return np.std(values)
