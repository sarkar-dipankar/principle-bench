"""Statistical utilities for PRINCIPLE-BENCH evaluation.

Bootstrap 95% confidence intervals, McNemar's exact test (paired),
Cohen's kappa, ROC + AUC, and Brier score. No scikit-learn dependence
for the bootstrap/kappa primitives so they are deterministic and tiny.
"""

from __future__ import annotations

import math
import random
from typing import Callable, Dict, List, Sequence, Tuple


def _resample_indices(n: int, rng: random.Random) -> List[int]:
    return [rng.randrange(n) for _ in range(n)]


def bootstrap_ci(
    values: Sequence[float],
    statistic: Callable[[Sequence[float]], float] = lambda xs: sum(xs) / len(xs),
    n_resamples: int = 10000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Tuple[float, float, float]:
    """Return (point_estimate, lo, hi) percentile bootstrap CI."""
    if not values:
        return 0.0, 0.0, 0.0
    rng = random.Random(seed)
    point = statistic(list(values))
    samples: List[float] = []
    n = len(values)
    for _ in range(n_resamples):
        idx = _resample_indices(n, rng)
        resampled = [values[i] for i in idx]
        samples.append(statistic(resampled))
    samples.sort()
    lo_idx = int((alpha / 2) * n_resamples)
    hi_idx = int((1 - alpha / 2) * n_resamples) - 1
    return point, samples[lo_idx], samples[hi_idx]


def bootstrap_paired_diff(
    a: Sequence[float],
    b: Sequence[float],
    statistic: Callable[[Sequence[float]], float] = lambda xs: sum(xs) / len(xs),
    n_resamples: int = 10000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Tuple[float, float, float, float]:
    """Bootstrap CI for the paired difference statistic(a) - statistic(b).

    Returns ``(point, lo, hi, fraction_diff_above_zero)``.
    """
    if len(a) != len(b):
        raise ValueError("paired sequences must have equal length")
    if not a:
        return 0.0, 0.0, 0.0, 0.5
    rng = random.Random(seed)
    n = len(a)
    point = statistic(list(a)) - statistic(list(b))
    diffs: List[float] = []
    for _ in range(n_resamples):
        idx = _resample_indices(n, rng)
        ra = [a[i] for i in idx]
        rb = [b[i] for i in idx]
        diffs.append(statistic(ra) - statistic(rb))
    diffs.sort()
    lo = diffs[int((alpha / 2) * n_resamples)]
    hi = diffs[int((1 - alpha / 2) * n_resamples) - 1]
    above = sum(1 for d in diffs if d > 0) / n_resamples
    return point, lo, hi, above


def mcnemar_exact(
    truth: Sequence[int],
    pred_a: Sequence[int],
    pred_b: Sequence[int],
) -> Tuple[int, int, float]:
    """Exact McNemar test on paired binary predictions.

    Compares ``pred_a`` and ``pred_b`` against ``truth``. Returns
    ``(b_only_correct, a_only_correct, two_sided_p)`` where the counts are
    the discordant pairs. The two-sided p-value uses the exact binomial
    against ``Binomial(n = b_only + a_only, p = 0.5)``.
    """
    if not (len(truth) == len(pred_a) == len(pred_b)):
        raise ValueError("length mismatch")
    a_only = 0  # a correct, b wrong
    b_only = 0  # b correct, a wrong
    for t, pa, pb in zip(truth, pred_a, pred_b):
        ca = pa == t
        cb = pb == t
        if ca and not cb:
            a_only += 1
        elif cb and not ca:
            b_only += 1
    n = a_only + b_only
    if n == 0:
        return b_only, a_only, 1.0
    # Two-sided exact binomial p-value.
    k = min(a_only, b_only)
    p_tail = sum(_binomial_pmf(i, n, 0.5) for i in range(0, k + 1))
    return b_only, a_only, min(1.0, 2.0 * p_tail)


def _log_binom(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def _binomial_pmf(k: int, n: int, p: float) -> float:
    if p == 0.5:
        return math.exp(_log_binom(n, k) - n * math.log(2))
    return math.exp(_log_binom(n, k) + k * math.log(p) + (n - k) * math.log(1 - p))


def cohens_kappa(a: Sequence[int], b: Sequence[int]) -> float:
    """Cohen's kappa for two binary rater sequences."""
    if len(a) != len(b):
        raise ValueError("length mismatch")
    if not a:
        return 0.0
    n = len(a)
    agree = sum(1 for x, y in zip(a, b) if x == y) / n
    p_a1 = sum(a) / n
    p_b1 = sum(b) / n
    p_e = p_a1 * p_b1 + (1 - p_a1) * (1 - p_b1)
    if p_e == 1.0:
        return 1.0
    return (agree - p_e) / (1.0 - p_e)


def roc_curve(
    scores: Sequence[float],
    labels: Sequence[int],
) -> List[Tuple[float, float, float]]:
    """Return list of ``(threshold, fpr, tpr)`` points."""
    pairs = sorted(zip(scores, labels), key=lambda x: -x[0])
    p = sum(1 for _, y in pairs if y == 1)
    n = sum(1 for _, y in pairs if y == 0)
    if p == 0 or n == 0:
        return []
    tp = 0
    fp = 0
    points: List[Tuple[float, float, float]] = [(math.inf, 0.0, 0.0)]
    prev_score: float = math.inf
    for s, y in pairs:
        if s != prev_score:
            points.append((s, fp / n, tp / p))
            prev_score = s
        if y == 1:
            tp += 1
        else:
            fp += 1
    points.append((-math.inf, fp / n, tp / p))
    return points


def auc(scores: Sequence[float], labels: Sequence[int]) -> float:
    """ROC AUC by ranking-based Mann–Whitney U."""
    pos = [s for s, y in zip(scores, labels) if y == 1]
    neg = [s for s, y in zip(scores, labels) if y == 0]
    if not pos or not neg:
        return 0.5
    total = 0.0
    for p in pos:
        for n in neg:
            if p > n:
                total += 1.0
            elif p == n:
                total += 0.5
    return total / (len(pos) * len(neg))


def brier_score(probs: Sequence[float], labels: Sequence[int]) -> float:
    if len(probs) != len(labels):
        raise ValueError("length mismatch")
    if not probs:
        return 0.0
    return sum((p - y) ** 2 for p, y in zip(probs, labels)) / len(probs)


def classification_summary(
    truth: Sequence[int], pred: Sequence[int]
) -> Dict[str, float]:
    """Accuracy / precision / recall / F1 for binary labels."""
    if len(truth) != len(pred):
        raise ValueError("length mismatch")
    n = len(truth)
    if n == 0:
        return {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0, "n": 0}
    tp = sum(1 for t, p in zip(truth, pred) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(truth, pred) if t == 0 and p == 1)
    fn = sum(1 for t, p in zip(truth, pred) if t == 1 and p == 0)
    tn = sum(1 for t, p in zip(truth, pred) if t == 0 and p == 0)
    accuracy = (tp + tn) / n
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
    return {
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "n": n,
    }


__all__ = [
    "bootstrap_ci",
    "bootstrap_paired_diff",
    "mcnemar_exact",
    "cohens_kappa",
    "roc_curve",
    "auc",
    "brier_score",
    "classification_summary",
]
