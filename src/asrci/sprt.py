"""Truncated Wald sequential probability ratio test (SPRT) for a binomial rate."""

from __future__ import annotations

import math
import random

from .power import fixed_n_one_sample

__all__ = [
    "compute_sprt_plan",
    "llr",
    "simulate_sprt",
    "sprt_boundaries",
    "sprt_decision_table",
    "sprt_thresholds",
]

DEFAULT_MAX_N_CAP = 5000
MAX_SUPPORTED_N = 20_000


def _validate_sprt(
    p0: float, p1: float, alpha: float, beta: float
) -> None:
    if not 0.0 < p0 < p1 < 1.0:
        raise ValueError("p0 and p1 must satisfy 0 < p0 < p1 < 1")
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must be strictly between 0 and 0.5")
    if not 0.0 < beta < 0.5:
        raise ValueError("beta must be strictly between 0 and 0.5")


def sprt_boundaries(
    alpha: float = 0.05, beta: float = 0.2
) -> tuple[float, float]:
    """Wald log-likelihood-ratio bounds (A for H1, B for H0)."""
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must be strictly between 0 and 0.5")
    if not 0.0 < beta < 0.5:
        raise ValueError("beta must be strictly between 0 and 0.5")
    a_bound = math.log((1.0 - beta) / alpha)
    b_bound = math.log(beta / (1.0 - alpha))
    return a_bound, b_bound


def _llr_params(p0: float, p1: float) -> tuple[float, float]:
    """Return (intercept, slope) such that LLR(n,k)=intercept*n+slope*k."""
    intercept = math.log1p(-p1) - math.log1p(-p0)
    slope = math.log(p1 / p0) - intercept
    return intercept, slope


def llr(n: int, k: int, p0: float, p1: float) -> float:
    """Log-likelihood ratio for k successes in n trials: H1(p1) vs H0(p0)."""
    if n < 0 or k < 0 or k > n:
        raise ValueError("require n >= 0 and 0 <= k <= n")
    intercept, slope = _llr_params(p0, p1)
    return intercept * n + slope * k


def _thresholds_for_n(
    n: int,
    p0: float,
    p1: float,
    a_bound: float,
    b_bound: float,
) -> tuple[int, int]:
    intercept, slope = _llr_params(p0, p1)

    # Lower stopping boundary: largest k with LLR <= B.  -1 means none.
    raw_low = (b_bound - n * intercept) / slope
    low = min(n, max(-1, math.floor(raw_low)))
    while low >= 0 and (intercept * n + slope * low) > b_bound:
        low -= 1
    while low < n and (intercept * n + slope * (low + 1)) <= b_bound:
        low += 1

    # Upper stopping boundary: smallest k with LLR >= A.  n+1 means none.
    raw_high = (a_bound - n * intercept) / slope
    high = min(n + 1, max(0, math.ceil(raw_high)))
    while high <= n and (intercept * n + slope * high) < a_bound:
        high += 1
    while high > 0 and (intercept * n + slope * (high - 1)) >= a_bound:
        high -= 1
    return low, high


def sprt_thresholds(
    n: int,
    p0: float,
    p1: float,
    alpha: float = 0.05,
    beta: float = 0.2,
) -> tuple[int | None, int | None]:
    """Return (lower-stop k, upper-stop k) for a single trial count n.

    A lower-stop value of None means no k can stop for H0 at this n; an
    upper-stop value of None means no k can stop for H1 at this n.
    """
    _validate_sprt(p0, p1, alpha, beta)
    if n < 1:
        raise ValueError("n must be positive")
    a_bound, b_bound = sprt_boundaries(alpha, beta)
    low, high = _thresholds_for_n(n, p0, p1, a_bound, b_bound)
    return (low if low >= 0 else None, high if high <= n else None)


def sprt_decision_table(
    p0: float,
    p1: float,
    alpha: float = 0.05,
    beta: float = 0.2,
    max_n: int = 15,
    limit: int = 15,
) -> list[dict]:
    """Compact decision table for the first `limit` trial counts."""
    _validate_sprt(p0, p1, alpha, beta)
    if max_n < 1:
        raise ValueError("max_n must be positive")
    a_bound, b_bound = sprt_boundaries(alpha, beta)
    rows = []
    for n in range(1, min(limit, max_n) + 1):
        low, high = _thresholds_for_n(n, p0, p1, a_bound, b_bound)
        rows.append(
            {
                "n": n,
                "lower_stop_k": low if low >= 0 else None,
                "upper_stop_k": high if high <= n else None,
            }
        )
    return rows


def _dp_run(
    true_p: float,
    p0: float,
    p1: float,
    alpha: float,
    beta: float,
    max_n: int,
) -> dict:
    """Exact DP over the (n, k) lattice for one true probability.

    Stops at the first n < max_n where LLR <= B (accept H0) or LLR >= A
    (accept H1).  Every path still active at n == max_n is decided by
    LLR(n, k) > 0 (accept H1) else H0.
    """
    a_bound, b_bound = sprt_boundaries(alpha, beta)
    intercept, slope = _llr_params(p0, p1)

    active = {0: 1.0}
    prob_accept_h1 = 0.0
    prob_accept_h0 = 0.0
    expected_n = 0.0
    decide_dp = 1.0 - true_p

    for n in range(1, max_n + 1):
        new: dict[int, float] = {}
        for k, probability in active.items():
            if probability == 0.0:
                continue
            new[k] = new.get(k, 0.0) + probability * decide_dp
            new[k + 1] = new.get(k + 1, 0.0) + probability * true_p

        if n == max_n:
            for k, probability in new.items():
                expected_n += n * probability
                if intercept * n + slope * k > 0.0:
                    prob_accept_h1 += probability
                else:
                    prob_accept_h0 += probability
            active = {}
            break

        next_active: dict[int, float] = {}
        for k, probability in new.items():
            if probability == 0.0:
                continue
            value = intercept * n + slope * k
            if value <= b_bound:
                prob_accept_h0 += probability
                expected_n += n * probability
            elif value >= a_bound:
                prob_accept_h1 += probability
                expected_n += n * probability
            else:
                next_active[k] = probability
        active = next_active
        if not active:
            break

    return {
        "prob_accept_h0": prob_accept_h0,
        "prob_accept_h1": prob_accept_h1,
        "expected_n": expected_n,
        "total_probability": prob_accept_h0 + prob_accept_h1,
    }


def compute_sprt_plan(
    p0: float,
    p1: float,
    alpha: float = 0.05,
    beta: float = 0.2,
    max_n: int | None = None,
    cost_per_run: float | None = None,
) -> dict:
    """Compute exact truncated-SPRT operating characteristics."""
    _validate_sprt(p0, p1, alpha, beta)
    if cost_per_run is not None and cost_per_run < 0.0:
        raise ValueError("cost_per_run must be non-negative")

    fixed_ref = fixed_n_one_sample(p0, p1, alpha, 1.0 - beta)
    defaulted = max_n is None
    if max_n is None:
        max_n = max(
            20, min(DEFAULT_MAX_N_CAP, 4 * fixed_ref["n"])
        )
    if max_n < 1:
        raise ValueError("max_n must be a positive integer")
    if max_n > MAX_SUPPORTED_N:
        raise ValueError(
            f"max_n must be at most {MAX_SUPPORTED_N} for exact dynamic programming"
        )

    a_bound, b_bound = sprt_boundaries(alpha, beta)
    intercept, slope = _llr_params(p0, p1)

    h0 = _dp_run(p0, p0, p1, alpha, beta, max_n)
    h1 = _dp_run(p1, p0, p1, alpha, beta, max_n)

    achieved_alpha = h0["prob_accept_h1"]
    achieved_beta = h1["prob_accept_h0"]
    expected_n_h0 = h0["expected_n"]
    expected_n_h1 = h1["expected_n"]

    fixed_n_ref = fixed_ref["n"]
    fixed_total = fixed_n_ref

    savings_h0 = fixed_total - expected_n_h0
    savings_h1 = fixed_total - expected_n_h1
    savings_h0_pct = 100.0 * savings_h0 / fixed_total
    savings_h1_pct = 100.0 * savings_h1 / fixed_total

    return {
        "p0": p0,
        "p1": p1,
        "alpha_target": alpha,
        "beta_target": beta,
        "A": a_bound,
        "B": b_bound,
        "llr_intercept": intercept,
        "llr_slope": slope,
        "max_n": max_n,
        "max_n_defaulted": defaulted,
        "achieved_alpha": achieved_alpha,
        "achieved_beta": achieved_beta,
        "expected_n_h0": expected_n_h0,
        "expected_n_h1": expected_n_h1,
        "fixed_reference_n": fixed_n_ref,
        "fixed_reference_reject_k": fixed_ref["reject_k"],
        "fixed_reference_achieved_alpha": fixed_ref["achieved_alpha"],
        "fixed_reference_achieved_power": fixed_ref["achieved_power"],
        "fixed_reference_runs": fixed_total,
        "expected_savings_h0_runs": savings_h0,
        "expected_savings_h1_runs": savings_h1,
        "expected_savings_h0_pct": savings_h0_pct,
        "expected_savings_h1_pct": savings_h1_pct,
        "expected_savings_h0_cost": (
            savings_h0 * cost_per_run if cost_per_run is not None else None
        ),
        "expected_savings_h1_cost": (
            savings_h1 * cost_per_run if cost_per_run is not None else None
        ),
        "cost_per_run": cost_per_run,
        "decision_table": sprt_decision_table(
            p0, p1, alpha, beta, max_n=max_n, limit=15
        ),
        "final_rule": (
            "stop for H1 (risk confirmed) when LLR >= A; stop for H0 "
            "(target holds) when LLR <= B; at n=max_n decide H1 if "
            "LLR > 0, otherwise H0"
        ),
        "dp_probability_check": {
            "h0_total": h0["total_probability"],
            "h1_total": h1["total_probability"],
        },
    }


def simulate_sprt(
    p0: float,
    p1: float,
    alpha: float,
    beta: float,
    max_n: int,
    true_p: float,
    trials: int = 10_000,
    seed: int = 0,
) -> dict:
    """Seeded Monte Carlo simulation of the truncated SPRT.

    Intended for validation of the exact DP, not for the CLI's operating
    characteristics.  Uses the same stopping and final rule.
    """
    _validate_sprt(p0, p1, alpha, beta)
    if max_n < 1:
        raise ValueError("max_n must be positive")
    if not 0.0 <= true_p <= 1.0:
        raise ValueError("true_p must be in [0, 1]")
    if trials < 1:
        raise ValueError("trials must be positive")

    a_bound, b_bound = sprt_boundaries(alpha, beta)
    intercept, slope = _llr_params(p0, p1)
    rng = random.Random(seed)
    reject_h0 = 0
    accept_h0 = 0
    total_n = 0

    for _ in range(trials):
        k = 0
        for n in range(1, max_n + 1):
            if rng.random() < true_p:
                k += 1
            if n == max_n:
                if intercept * n + slope * k > 0.0:
                    reject_h0 += 1
                else:
                    accept_h0 += 1
                total_n += n
                break
            value = intercept * n + slope * k
            if value >= a_bound:
                reject_h0 += 1
                total_n += n
                break
            if value <= b_bound:
                accept_h0 += 1
                total_n += n
                break

    return {
        "true_p": true_p,
        "trials": trials,
        "seed": seed,
        "reject_h0_rate": reject_h0 / trials,
        "accept_h0_rate": accept_h0 / trials,
        "mean_n": total_n / trials,
    }
