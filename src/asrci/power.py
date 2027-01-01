"""Fixed-n sample size and exact power verification for two-proportion tests."""

from __future__ import annotations

import math

from .stats import (
    binomial_cdf,
    binomial_pmf,
    gate_pass_probability,
    normal_quantile,
)

__all__ = [
    "compute_power_plan",
    "exact_two_proportion_power",
    "fixed_n_one_sample",
    "fixed_n_two_proportion",
    "smallest_rejecting_x1",
    "two_proportion_z",
]


def _validate_rates(p0: float, p1: float) -> None:
    if not 0.0 < p0 < 1.0 or not 0.0 < p1 < 1.0:
        raise ValueError("p0 and p1 must be strictly between 0 and 1")
    if p1 <= p0:
        raise ValueError("p1 must be greater than p0 (one-sided increase test)")


def _validate_design(alpha: float, power: float) -> None:
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must be strictly between 0 and 0.5")
    if not 0.0 < power < 1.0:
        raise ValueError("power must be strictly between 0 and 1")


def fixed_n_two_proportion(
    p0: float, p1: float, alpha: float = 0.05, power: float = 0.8
) -> int:
    """Minimum per-arm n for a one-sided two-proportion z-test.

    Uses the standard pooled-under-H0 formula:

      n = ceil( [ z_{1-alpha} * sqrt(2 * pbar * (1-pbar))
                  + z_{power} * sqrt(p0(1-p0) + p1(1-p1)) ]^2
                / (p1-p0)^2 )

    where pbar = (p0 + p1) / 2.  This is the nominal normal-approximation
    sample size; `compute_power_plan` also reports the exact binomial-verified
    sample size.
    """
    _validate_rates(p0, p1)
    _validate_design(alpha, power)

    z_alpha = normal_quantile(1.0 - alpha)
    z_power = normal_quantile(power)
    pbar = (p0 + p1) / 2.0
    null_term = z_alpha * math.sqrt(2.0 * pbar * (1.0 - pbar))
    alt_term = z_power * math.sqrt(
        p0 * (1.0 - p0) + p1 * (1.0 - p1)
    )
    delta = p1 - p0
    return math.ceil((null_term + alt_term) ** 2 / (delta * delta))


def fixed_n_one_sample(
    p0: float, p1: float, alpha: float = 0.05, power: float = 0.8
) -> dict:
    """Minimum single-sample n for an exact one-sample binomial test.

    Tests H0: p = p0 against H1: p = p1 (one-sided increase) on ONE stream of
    runs — the direct fixed-n counterpart to a binomial SPRT. For each n,
    chooses the smallest rejection threshold k whose exact size
    P(X >= k | p0) <= alpha, then checks exact power P(X >= k | p1).
    """
    _validate_rates(p0, p1)
    _validate_design(alpha, power)

    for n in range(1, 1_000_001):
        for k in range(n + 1):
            size = 1.0 - binomial_cdf(k - 1, n, p0)
            if size <= alpha + 1e-15:
                achieved_power = 1.0 - binomial_cdf(k - 1, n, p1)
                if achieved_power >= power:
                    return {
                        "n": n,
                        "reject_k": k,
                        "achieved_alpha": size,
                        "achieved_power": achieved_power,
                    }
                break
    raise ValueError("could not find a feasible single-sample n")


def two_proportion_z(x0: int, x1: int, n: int) -> float:
    """Pooled two-proportion z statistic for x0/n versus x1/n.

    The pooled proportion is (x0 + x1) / (2n), matching the usual null
    variance for equal arm sizes.
    """
    if n < 1:
        raise ValueError("n must be positive")
    if not (0 <= x0 <= n and 0 <= x1 <= n):
        raise ValueError("counts must be in [0, n]")
    p0_hat = x0 / n
    p1_hat = x1 / n
    if p1_hat <= p0_hat:
        return 0.0
    pooled = (x0 + x1) / (2.0 * n)
    variance = pooled * (1.0 - pooled) * 2.0 / n
    if variance <= 0.0:
        return 0.0
    return (p1_hat - p0_hat) / math.sqrt(variance)


def smallest_rejecting_x1(
    x0: int, n: int, z_critical: float
) -> int:
    """Smallest x1 in [x0+1, n] whose z statistic rejects H0.

    Returns n + 1 when no value of x1 rejects.  The z statistic is monotone
    increasing in x1 for x1 > x0, so a binary search is exact.
    """
    if x0 >= n:
        return n + 1
    lo = x0 + 1
    hi = n
    if two_proportion_z(x0, n, n) < z_critical:
        return n + 1
    while lo < hi:
        mid = (lo + hi) // 2
        if two_proportion_z(x0, mid, n) >= z_critical:
            hi = mid
        else:
            lo = mid + 1
    return lo


def exact_two_proportion_power(
    p0: float, p1: float, n: int, alpha: float = 0.05
) -> float:
    """Exact power of the pooled two-proportion z-rule (no continuity correction).

    Sums over both independent binomial arms:

      power = sum_x0 Bin(x0; n, p0) * P(Bin(n, p1) >= k_min(x0))

    where k_min(x0) is the first x1 whose pooled z statistic reaches the
    one-sided critical value z_{1-alpha}.  The same function with p1 == p0
    gives the exact type-I error rate of the rule at that n.
    """
    if n < 1:
        raise ValueError("n must be positive")
    if not (0.0 < p0 < 1.0 and 0.0 < p1 < 1.0):
        raise ValueError("p0 and p1 must be strictly between 0 and 1")
    if not 0.0 < alpha < 0.5:
        raise ValueError("alpha must be strictly between 0 and 0.5")

    z_critical = normal_quantile(1.0 - alpha)
    total = 0.0
    for x0 in range(n + 1):
        px0 = binomial_pmf(x0, n, p0)
        if px0 == 0.0:
            continue
        threshold = smallest_rejecting_x1(x0, n, z_critical)
        if threshold <= n:
            total += px0 * gate_pass_probability(threshold, n, p1)
    return min(1.0, max(0.0, total))


def _verify_exact_n(
    p0: float, p1: float, nominal_n: int, alpha: float, target_power: float
) -> tuple[int, float]:
    """Find the minimum n whose exact binomial power reaches target_power."""
    n = nominal_n
    power_at_n = exact_two_proportion_power(p0, p1, n, alpha)
    if power_at_n < target_power:
        max_search = max(1000, nominal_n * 20)
        while power_at_n < target_power:
            n += 1
            if n > max_search:
                raise RuntimeError(
                    "could not reach target power within the search limit"
                )
            power_at_n = exact_two_proportion_power(p0, p1, n, alpha)
    else:
        while n > 1:
            previous_power = exact_two_proportion_power(p0, p1, n - 1, alpha)
            if previous_power < target_power:
                break
            n -= 1
            power_at_n = previous_power
    return n, power_at_n


def compute_power_plan(
    p0: float,
    p1: float,
    alpha: float = 0.05,
    power: float = 0.8,
    cost_per_run: float | None = None,
) -> dict:
    """Build a complete fixed-n design result for CLI and tests."""
    _validate_rates(p0, p1)
    _validate_design(alpha, power)
    if cost_per_run is not None and cost_per_run < 0.0:
        raise ValueError("cost_per_run must be non-negative")

    nominal_n = fixed_n_two_proportion(p0, p1, alpha, power)
    exact_power_at_nominal = exact_two_proportion_power(
        p0, p1, nominal_n, alpha
    )
    exact_n, exact_power = _verify_exact_n(
        p0, p1, nominal_n, alpha, power
    )
    exact_type_i = exact_two_proportion_power(p0, p0, exact_n, alpha)
    total_runs = 2 * exact_n
    total_cost = (
        total_runs * cost_per_run if cost_per_run is not None else None
    )

    return {
        "p0": p0,
        "p1": p1,
        "alpha": alpha,
        "target_power": power,
        "nominal_formula_n_per_arm": nominal_n,
        "exact_power_at_nominal_n": exact_power_at_nominal,
        "exact_verified_n_per_arm": exact_n,
        "exact_power_at_verified_n": exact_power,
        "exact_type_i_at_verified_n": exact_type_i,
        "total_runs_both_arms": total_runs,
        "cost_per_run": cost_per_run,
        "total_cost": total_cost,
        "formula": (
            "per-arm n = ceil([z(1-alpha)*sqrt(2*pbar*(1-pbar)) + "
            "z(power)*sqrt(p0*(1-p0)+p1*(1-p1))]^2 / (p1-p0)^2), "
            "pbar=(p0+p1)/2"
        ),
        "exact_rule": (
            "one-sided pooled two-proportion z-test, no continuity correction; "
            "exact power is summed over both independent binomial arms"
        ),
    }
