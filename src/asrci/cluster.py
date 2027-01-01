"""Clustering adjustments for security-eval runs.

Runs sharing a scenario/template are correlated, so N rollouts do not carry
the information of N independent trials. This module provides:

1. From observed per-cluster counts (k_i / m_i):
   - one-way random-effects ANOVA estimate of the intraclass correlation (ICC),
     truncated to [0, 1] as is standard for variance components;
   - the design effect DE = 1 + (m0 - 1) * ICC and effective sample size
     n_eff = N / DE, where m0 is the adjusted mean cluster size;
   - a cluster-robust CR1 Wald interval on the pooled breach rate, alongside
     the naive independent-run Wilson interval for comparison.

2. From a design specification (total runs, runs per cluster, assumed ICC):
   - DE, n_eff, and how many runs/clusters are needed to reach a target n_eff.
"""

from __future__ import annotations

import math

from .stats import normal_quantile, wilson_interval

__all__ = ["compute_cluster_from_counts", "compute_cluster_design"]


def _z_for_confidence(confidence: float) -> float:
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence must be strictly between 0 and 1")
    alpha = round(1.0 - confidence, 12)
    return normal_quantile(1.0 - alpha / 2.0)


def compute_cluster_from_counts(
    clusters: list[tuple[int, int]], confidence: float = 0.95
) -> dict:
    """Compute ICC, design effect, n_eff, and a CR1 cluster-robust interval.

    clusters is a non-empty list of (breaches, runs_in_cluster) pairs with
    0 <= breaches <= runs. Requires at least 2 clusters for a sandwich SE and
    total runs > cluster count for ANOVA within-cluster variance.
    """
    if len(clusters) < 2:
        raise ValueError("cluster analysis requires at least 2 clusters")
    for k, m in clusters:
        if m < 1 or not 0 <= k <= m:
            raise ValueError("each cluster must satisfy m >= 1 and 0 <= k <= m")
    n_total = sum(m for _, m in clusters)
    k_total = sum(k for k, _ in clusters)
    df_w = n_total - len(clusters)
    if df_w < 1:
        raise ValueError(
            "need more total runs than clusters (each cluster needs >1 run "
            "on average) to estimate within-cluster variance"
        )

    z = _z_for_confidence(confidence)
    p_hat = k_total / n_total
    g = len(clusters)
    p_i = [k / m for k, m in clusters]

    # CR1 cluster-robust sandwich variance for a single proportion.
    scores = [k - m * p_hat for (k, m) in clusters]
    var_cr = (g / (g - 1.0)) * sum(s * s for s in scores) / (n_total * n_total)
    se_cr = math.sqrt(max(0.0, var_cr))
    cr_lo = max(0.0, p_hat - z * se_cr)
    cr_hi = min(1.0, p_hat + z * se_cr)

    # One-way random-effects ANOVA on cluster proportions (Bernoulli within-cluster SS).
    ybar = sum(p_i) / g
    ss_b = sum(m * (pi - ybar) ** 2 for (_, m), pi in zip(clusters, p_i))
    ss_w = sum(m * pi * (1.0 - pi) for (_, m), pi in zip(clusters, p_i))
    ms_b = ss_b / (g - 1.0)
    ms_w = ss_w / df_w
    m0 = (n_total - sum(m * m for _, m in clusters) / n_total) / (g - 1.0)
    denom = ms_b + (m0 - 1.0) * ms_w
    icc_raw = (ms_b - ms_w) / denom if denom > 0 else 0.0
    icc = min(1.0, max(0.0, icc_raw))

    de = 1.0 + (m0 - 1.0) * icc
    n_eff = n_total / de
    naive_lo, naive_hi = wilson_interval(k_total, n_total, confidence)

    warnings: list[str] = []
    if icc_raw < 0.0:
        warnings.append(
            f"Raw ANOVA ICC estimate is negative ({icc_raw:.3f}); truncated to 0. "
            "Negative ICC can arise by chance with few clusters or uniform task "
            "difficulty — it is not proof that runs are independent."
        )
    if g < 20:
        warnings.append(
            f"Only {g} clusters: cluster-robust normal intervals and ICC estimates "
            "are approximate with few clusters (report cluster counts transparently)."
        )

    return {
        "mode": "counts",
        "clusters": g,
        "total_runs": n_total,
        "total_breaches": k_total,
        "mean_runs_per_cluster": n_total / g,
        "point_estimate": p_hat,
        "icc_raw": icc_raw,
        "icc": icc,
        "m0": m0,
        "design_effect": de,
        "effective_n": n_eff,
        "confidence": confidence,
        "alpha": round(1.0 - confidence, 12),
        "naive_wilson": {"lower": naive_lo, "upper": naive_hi},
        "cluster_robust_cr1": {
            "lower": cr_lo,
            "upper": cr_hi,
            "standard_error": se_cr,
        },
        "warnings": warnings,
    }


def compute_cluster_design(
    runs: int,
    per_cluster: int,
    icc: float,
    target_effective_n: int | None = None,
) -> dict:
    """Compute DE and effective n for a planned or completed clustered design."""
    if runs < 1 or per_cluster < 1:
        raise ValueError("runs and per_cluster must be positive integers")
    if not 0.0 <= icc <= 1.0:
        raise ValueError("--icc must satisfy 0 <= icc <= 1")
    de = 1.0 + (per_cluster - 1.0) * icc
    n_eff = runs / de
    result: dict = {
        "mode": "design",
        "total_runs": runs,
        "runs_per_cluster": per_cluster,
        "clusters": math.ceil(runs / per_cluster),
        "icc": icc,
        "design_effect": de,
        "effective_n": n_eff,
    }
    if target_effective_n is not None:
        if target_effective_n < 1:
            raise ValueError("--target-effective-n must be a positive integer")
        required_runs = math.ceil(target_effective_n * de)
        result["target_effective_n"] = target_effective_n
        result["required_total_runs"] = required_runs
        result["required_clusters"] = math.ceil(required_runs / per_cluster)
    return result
