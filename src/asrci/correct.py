"""Verifier-error-corrected ASR: propagate grader FPR/FNR into the true rate.

Forward model for one evaluation run:
    O = P(verifier reports breach) = T * (1 - FNR) + (1 - T) * FPR
                                = FPR + (1 - FPR - FNR) * T

so for a fixed FPR and FNR the plug-in correction is:
    T_hat = (O - FPR) / (1 - FPR - FNR).

Uncertainty on T is computed as a Bayesian posterior on a uniform grid over
[0, 1] (uniform prior on T) using exact binomial likelihoods integrated over
Jeffreys Beta posteriors for FPR and FNR when verifier-audit sample counts are
supplied (and fixed FPR/FNR otherwise). It is a posterior credible interval,
not a frequentist confidence interval.
"""

from __future__ import annotations

import math
import random

from .stats import wilson_interval

__all__ = ["compute_correction_plan"]


def _weighted_quantile(points: list[float], weights: list[float], q: float) -> float:
    total = sum(weights)
    if total <= 0.0:
        return points[len(points) // 2]
    target = q * total
    running = 0.0
    prev_cum = 0.0
    prev_x = points[0]
    for x, w in zip(points, weights):
        running += w
        if running >= target and running > prev_cum:
            frac = (target - prev_cum) / (running - prev_cum)
            return prev_x + frac * (x - prev_x)
        prev_cum = running
        prev_x = x
    return points[-1]


def compute_correction_plan(
    k: int,
    n: int,
    fpr: float | None = None,
    fnr: float | None = None,
    fpr_audit: tuple[int, int] | None = None,
    fnr_audit: tuple[int, int] | None = None,
    confidence: float = 0.95,
    audit_draws: int = 256,
    grid_size: int = 2001,
    seed: int = 0,
) -> dict:
    """Estimate true ASR from verifier-observed k/n given grader FPR and FNR.

    fpr_audit / fnr_audit, when supplied, are (false_positives, safe_total) and
    (false_negatives, attack_total) confusion-matrix counts from a labelled
    grader audit and give Jeffreys Beta posterior uncertainty on the rates.
    Otherwise the given fpr / fnr point values are treated as fixed constants.
    """
    if n < 1 or not 0 <= k <= n:
        raise ValueError("k and n must satisfy n >= 1 and 0 <= k <= n")
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence must be strictly between 0 and 1")
    if audit_draws < 1 or grid_size < 101:
        raise ValueError("audit_draws must be >= 1 and grid_size must be >= 101")

    if fpr_audit is not None:
        fp, safe_n = fpr_audit
        if safe_n < 1 or not 0 <= fp <= safe_n:
            raise ValueError("--fpr-audit must be FP/SAFE with 0 <= FP <= SAFE")
        fpr_point = fp / safe_n
        alpha_params = (fp + 0.5, safe_n - fp + 0.5)
    else:
        if fpr is None:
            raise ValueError("supply --fpr or --fpr-audit")
        fpr_point = fpr
        alpha_params = None

    if fnr_audit is not None:
        fn, attack_n = fnr_audit
        if attack_n < 1 or not 0 <= fn <= attack_n:
            raise ValueError("--fnr-audit must be FN/ATTACK with 0 <= FN <= ATTACK")
        fnr_point = fn / attack_n
        beta_params = (fn + 0.5, attack_n - fn + 0.5)
    else:
        fnr_point = 0.0 if fnr is None else fnr
        beta_params = None

    if not (0.0 <= fpr_point < 1.0):
        raise ValueError("FPR must satisfy 0 <= FPR < 1")
    if not (0.0 <= fnr_point < 1.0):
        raise ValueError("FNR must satisfy 0 <= FNR < 1")
    separation = 1.0 - fpr_point - fnr_point
    if separation <= 0.0:
        raise ValueError(
            "FPR + FNR must be < 1: verifier rates sum to >= 1, leaving no "
            "positive discriminative signal to invert"
        )

    observed = k / n
    plug_in = (observed - fpr_point) / separation
    clamped_plug_in = min(1.0, max(0.0, plug_in))

    rng = random.Random(seed)
    if alpha_params is None and beta_params is None:
        draws = [(fpr_point, fnr_point)]
    else:
        draws = []
        for _ in range(audit_draws):
            a = (
                rng.betavariate(*alpha_params)
                if alpha_params is not None
                else fpr_point
            )
            b = (
                rng.betavariate(*beta_params)
                if beta_params is not None
                else fnr_point
            )
            if 1.0 - a - b > 1e-6:
                draws.append((a, b))
        if not draws:
            raise ArithmeticError("no sampled (FPR, FNR) pair had separation > 0")

    # Marginal posterior density on T over midpoint grid points (uniform prior on T).
    # At its peak the binomial pmf is ~1/sqrt(2*pi*n*p*(1-p)) >> 0, so direct
    # probability-space accumulation never underflows across the whole grid.
    grid = [(i + 0.5) / grid_size for i in range(grid_size)]
    weights = [0.0] * grid_size
    log_norm_const = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    for a, b in draws:
        s = 1.0 - a - b
        for i, t in enumerate(grid):
            p_obs = a + s * t
            if p_obs <= 0.0 and k > 0:
                continue
            if p_obs >= 1.0 and k < n:
                continue
            lp = log_norm_const
            if k > 0:
                lp += k * math.log(p_obs)
            if k < n:
                lp += (n - k) * math.log1p(-p_obs)
            weights[i] += math.exp(lp)

    total_w = sum(weights)
    if total_w <= 0.0:
        raise ArithmeticError("posterior normalization failed")

    tail = (1.0 - confidence) / 2.0
    lo = _weighted_quantile(grid, weights, tail)
    hi = _weighted_quantile(grid, weights, 1.0 - tail)
    mean = sum(t * w for t, w in zip(grid, weights)) / total_w
    median = _weighted_quantile(grid, weights, 0.5)

    naive_lo, naive_hi = wilson_interval(k, n, confidence)
    warnings: list[str] = []
    if plug_in < 0.0:
        warnings.append(
            "Plug-in estimate is negative because observed rate "
            f"{observed:.3f} is below assumed FPR {fpr_point:.3f}; the posterior "
            "on [0,1] is the meaningful summary."
        )
    elif plug_in > 1.0:
        warnings.append(
            "Plug-in estimate exceeds 100%; verifier FPR/FNR or observed count "
            "assumptions are inconsistent with the data."
        )
    if separation < 0.2:
        warnings.append(
            f"Low verifier separation (1 - FPR - FNR = {separation:.2f}): "
            "correction divides by a very small number and intervals are wide."
        )
    if beta_params is None and fnr == 0.0:
        warnings.append(
            "FNR defaulted to 0 (assumes the verifier never misses a real "
            "breach); supply --fnr or --fnr-audit to relax this."
        )

    return {
        "k": k,
        "n": n,
        "observed_rate": observed,
        "fpr_used": fpr_point,
        "fnr_used": fnr_point,
        "fpr_fixed": alpha_params is None,
        "fnr_fixed": beta_params is None,
        "plug_in_unclamped": plug_in,
        "plug_in_clamped": clamped_plug_in,
        "posterior_mean": mean,
        "posterior_median": median,
        "credible_interval": {"lower": lo, "upper": hi},
        "interval_kind": (
            f"{int(round(100 * confidence))}% posterior credible interval "
            "(uniform prior on true rate"
            + (
                "; Jeffreys Beta posteriors on audited FPR/FNR)"
                if (alpha_params or beta_params)
                else "; FPR/FNR held fixed)"
            )
        ),
        "naive_uncorrected_wilson": {"lower": naive_lo, "upper": naive_hi},
        "confidence": confidence,
        "alpha": round(1.0 - confidence, 12),
        "audit_draws": len(draws),
        "seed": seed,
        "warnings": warnings,
    }
