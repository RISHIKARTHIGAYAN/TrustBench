"""Reproducible bootstrap confidence intervals and paired comparison statistics."""

import random
from typing import Any


MIN_CI_SAMPLES = 5
EXPLORATORY_THRESHOLD = 10


def bootstrap_ci(
    values: list[float],
    *,
    seed: int = 42,
    n_resamples: int = 1000,
    confidence: float = 0.95,
) -> dict[str, Any]:
    """Compute a deterministic percentile bootstrap confidence interval for the mean."""
    n = len(values)
    if n == 0:
        return {
            "n": 0,
            "mean": None,
            "ci_low": None,
            "ci_high": None,
            "confidence": confidence,
            "is_exploratory": True,
            "note": "No samples available.",
        }

    mean_val = round(sum(values) / n, 4)
    if n < MIN_CI_SAMPLES:
        return {
            "n": n,
            "mean": mean_val,
            "ci_low": None,
            "ci_high": None,
            "confidence": confidence,
            "is_exploratory": True,
            "note": f"Insufficient sample size (n={n} < {MIN_CI_SAMPLES}) for reliable CI.",
        }

    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(n_resamples):
        sample = [values[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()

    alpha = (1.0 - confidence) / 2.0
    low_idx = max(0, int(alpha * n_resamples))
    high_idx = min(n_resamples - 1, int((1.0 - alpha) * n_resamples))

    return {
        "n": n,
        "mean": mean_val,
        "ci_low": round(means[low_idx], 4),
        "ci_high": round(means[high_idx], 4),
        "confidence": confidence,
        "is_exploratory": n < EXPLORATORY_THRESHOLD,
        "note": "Exploratory estimate (n < 10)." if n < EXPLORATORY_THRESHOLD else None,
    }


def paired_bootstrap_diff_ci(
    baseline_values: list[float],
    candidate_values: list[float],
    *,
    seed: int = 42,
    n_resamples: int = 1000,
    confidence: float = 0.95,
) -> dict[str, Any]:
    """Compute a paired bootstrap CI for (candidate - baseline) on matched observations."""
    if len(baseline_values) != len(candidate_values):
        raise ValueError("Paired comparison requires equal-length observation lists.")
    diffs = [c - b for b, c in zip(baseline_values, candidate_values)]
    return bootstrap_ci(diffs, seed=seed, n_resamples=n_resamples, confidence=confidence)


def cluster_bootstrap_ci(
    clusters: list[list[float]],
    *,
    seed: int = 42,
    n_resamples: int = 1000,
    confidence: float = 0.95,
) -> dict[str, Any]:
    """Compute a deterministic document-level cluster bootstrap CI.

    Resamples whole document clusters (keeping all scenarios for a document together)
    so repeated degraded scenarios from the same document are not treated as independent.
    """
    n_clusters = len(clusters)
    all_vals = [v for cluster in clusters for v in cluster]
    n_obs = len(all_vals)
    if n_clusters == 0 or n_obs == 0:
        return {
            "n": 0,
            "n_clusters": 0,
            "n_observations": 0,
            "mean": None,
            "ci_low": None,
            "ci_high": None,
            "confidence": confidence,
            "is_exploratory": True,
            "note": "No document clusters available.",
        }

    mean_val = round(sum(all_vals) / n_obs, 4)
    if n_clusters < MIN_CI_SAMPLES:
        return {
            "n": n_clusters,
            "n_clusters": n_clusters,
            "n_observations": n_obs,
            "mean": mean_val,
            "ci_low": None,
            "ci_high": None,
            "confidence": confidence,
            "is_exploratory": True,
            "note": f"Insufficient independent document clusters (n_clusters={n_clusters} < {MIN_CI_SAMPLES}; {n_obs} scenario observations).",
        }

    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(n_resamples):
        sampled = [clusters[rng.randrange(n_clusters)] for _ in range(n_clusters)]
        flat = [v for c in sampled for v in c]
        means.append(sum(flat) / len(flat))
    means.sort()

    alpha = (1.0 - confidence) / 2.0
    low_idx = max(0, int(alpha * n_resamples))
    high_idx = min(n_resamples - 1, int((1.0 - alpha) * n_resamples))

    return {
        "n": n_clusters,
        "n_clusters": n_clusters,
        "n_observations": n_obs,
        "mean": mean_val,
        "ci_low": round(means[low_idx], 4),
        "ci_high": round(means[high_idx], 4),
        "confidence": confidence,
        "is_exploratory": n_clusters < EXPLORATORY_THRESHOLD,
        "note": f"Exploratory estimate (n_clusters={n_clusters} < {EXPLORATORY_THRESHOLD})."
        if n_clusters < EXPLORATORY_THRESHOLD
        else None,
    }


def paired_cluster_bootstrap_diff_ci(
    baseline_clusters: list[list[float]],
    candidate_clusters: list[list[float]],
    *,
    seed: int = 42,
    n_resamples: int = 1000,
    confidence: float = 0.95,
) -> dict[str, Any]:
    """Compute a paired document-level cluster bootstrap CI for (candidate - baseline)."""
    if len(baseline_clusters) != len(candidate_clusters):
        raise ValueError("Paired cluster comparison requires equal numbers of document clusters.")
    diff_clusters = [
        [c - b for b, c in zip(b_cl, c_cl)]
        for b_cl, c_cl in zip(baseline_clusters, candidate_clusters)
    ]
    return cluster_bootstrap_ci(
        diff_clusters, seed=seed, n_resamples=n_resamples, confidence=confidence
    )
