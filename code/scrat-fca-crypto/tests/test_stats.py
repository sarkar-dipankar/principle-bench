"""Sanity tests for bootstrap, kappa, AUC, ECE."""

from __future__ import annotations

import random

from scrat_fca_crypto.eval.stats import (
    auc,
    bootstrap_ci,
    cohens_kappa,
    classification_summary,
    mcnemar_exact,
)


def test_bootstrap_mean_recovers_central_value() -> None:
    rng = random.Random(0)
    values = [rng.gauss(5.0, 1.0) for _ in range(500)]
    point, lo, hi = bootstrap_ci(values, n_resamples=500, seed=0)
    assert 4.8 < point < 5.2
    assert lo < point < hi


def test_kappa_perfect_agreement() -> None:
    a = [1, 0, 1, 1, 0, 0]
    b = [1, 0, 1, 1, 0, 0]
    assert abs(cohens_kappa(a, b) - 1.0) < 1e-9


def test_kappa_chance_agreement_near_zero() -> None:
    # Half 1s for each rater but disagreement is random — kappa should hover near 0.
    rng = random.Random(0)
    a = [rng.randint(0, 1) for _ in range(2000)]
    b = [rng.randint(0, 1) for _ in range(2000)]
    assert abs(cohens_kappa(a, b)) < 0.1


def test_auc_perfect_separation() -> None:
    scores = [0.1, 0.2, 0.3, 0.9, 0.8, 0.7]
    labels = [0, 0, 0, 1, 1, 1]
    assert abs(auc(scores, labels) - 1.0) < 1e-9


def test_auc_no_information() -> None:
    # All positives have same score as all negatives → AUC = 0.5.
    assert abs(auc([0.5] * 10, [1, 0] * 5) - 0.5) < 1e-9


def test_mcnemar_basic() -> None:
    truth = [1, 1, 1, 1, 0, 0, 0, 0]
    pred_a = [1, 1, 1, 1, 0, 0, 0, 0]  # perfect
    pred_b = [1, 1, 0, 0, 0, 0, 1, 1]  # half wrong
    b_only, a_only, p = mcnemar_exact(truth, pred_a, pred_b)
    assert a_only == 4
    assert b_only == 0
    assert 0.0 <= p <= 0.2  # very small for n=4 all on one side


def test_classification_summary_balanced() -> None:
    truth = [1, 1, 0, 0]
    pred = [1, 0, 1, 0]
    s = classification_summary(truth, pred)
    assert s["accuracy"] == 0.5
    assert s["n"] == 4
