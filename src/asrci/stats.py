"""Exact and closed-form statistics for binary security-evaluation outcomes.

Everything here uses only the Python standard library.  The module provides
confidence intervals for a binomial proportion, exact gate-pass probabilities,
zero-event bounds, and the regularized incomplete beta function used by the
Clopper-Pearson interval.
"""

from __future__ import annotations

import math
import sys
from statistics import NormalDist

__all__ = [
    "agresti_coull_interval",
    "betainc",
    "betainc_inv",
    "binomial_cdf",
    "binomial_pmf",
    "clopper_pearson_interval",
    "gate_pass_probability",
    "normal_quantile",
    "required_zero_event_runs",
    "wilson_interval",
    "wilson_zero_upper_one_sided",
    "zero_event_upper_exact",
]

_FPMIN = sys.float_info.min / 1e-16
_EPS = 3e-14
_MAX_CF_ITER = 1000
_MAX_INV_ITER = 200


def normal_quantile(q: float) -> float:
    """Return the standard-normal quantile for 0 < q < 1."""
    if not 0.0 < q < 1.0:
        raise ValueError("quantile must be strictly between 0 and 1")
    return NormalDist().inv_cdf(q)


def _check_count(k: int, n: int) -> None:
    if n < 1:
        raise ValueError("n must be a positive integer")
    if k < 0 or k > n:
        raise ValueError("k must satisfy 0 <= k <= n")


def _check_confidence(confidence: float) -> None:
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence must be strictly between 0 and 1")


def wilson_interval(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Wilson score interval for k breaches in n independent runs."""
    _check_count(k, n)
    _check_confidence(confidence)
    z = normal_quantile(0.5 + confidence / 2.0)
    p_hat = k / n
    z2 = z * z
    denominator = 1.0 + z2 / n
    center = (p_hat + z2 / (2.0 * n)) / denominator
    half_width = (
        z
        * math.sqrt((p_hat * (1.0 - p_hat) + z2 / (4.0 * n)) / n)
        / denominator
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


def agresti_coull_interval(
    k: int, n: int, confidence: float = 0.95
) -> tuple[float, float]:
    """Agresti-Coull (adjusted Wald) interval for k breaches in n runs."""
    _check_count(k, n)
    _check_confidence(confidence)
    z = normal_quantile(0.5 + confidence / 2.0)
    z2 = z * z
    n_tilde = n + z2
    p_tilde = (k + z2 / 2.0) / n_tilde
    half_width = z * math.sqrt(p_tilde * (1.0 - p_tilde) / n_tilde)
    return max(0.0, p_tilde - half_width), min(1.0, p_tilde + half_width)


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FPMIN:
        d = _FPMIN
    d = 1.0 / d
    h = d

    for m in range(1, _MAX_CF_ITER + 1):
        m2 = 2 * m

        # Even step.
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        h *= d * c

        # Odd step.
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta

        if abs(delta - 1.0) < _EPS:
            return h

    raise ArithmeticError("incomplete beta continued fraction did not converge")


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b).

    Uses the symmetry relation to evaluate the continued fraction on the side
    where convergence is fast.
    """
    if a <= 0.0 or b <= 0.0:
        raise ValueError("beta parameters must be positive")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0

    log_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log1p(-x)
    )
    bt = math.exp(log_bt)

    if x < (a + 1.0) / (a + b + 2.0):
        value = bt * _betacf(a, b, x) / a
    else:
        value = 1.0 - bt * _betacf(b, a, 1.0 - x) / b
    return min(1.0, max(0.0, value))


def _beta_pdf(a: float, b: float, x: float) -> float:
    if not 0.0 < x < 1.0:
        return 0.0
    log_pdf = (
        (a - 1.0) * math.log(x)
        + (b - 1.0) * math.log1p(-x)
        + math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
    )
    if log_pdf < -745.0:
        return 0.0
    return math.exp(log_pdf)


def betainc_inv(a: float, b: float, target: float) -> float:
    """Inverse of the regularized incomplete beta function.

    Newton's method is attempted first, with a bracket-maintained bisection
    fallback so the result is robust near the endpoints.
    """
    if a <= 0.0 or b <= 0.0:
        raise ValueError("beta parameters must be positive")
    if target <= 0.0:
        return 0.0
    if target >= 1.0:
        return 1.0

    lo = 0.0
    hi = 1.0
    x = a / (a + b)

    for _ in range(_MAX_INV_ITER):
        value = betainc(a, b, x)
        diff = value - target
        if abs(diff) < 1e-14:
            return x
        if diff < 0.0:
            lo = x
        else:
            hi = x
        if hi - lo < 1e-14:
            return (lo + hi) / 2.0

        pdf = _beta_pdf(a, b, x)
        candidate = x - diff / pdf if pdf > 0.0 else (lo + hi) / 2.0
        if not lo < candidate < hi:
            candidate = (lo + hi) / 2.0
        x = candidate

    return (lo + hi) / 2.0


def clopper_pearson_interval(
    k: int, n: int, confidence: float = 0.95
) -> tuple[float, float]:
    """Clopper-Pearson exact confidence interval.

    For 0 < k < n:
      sum_{j=k}^{n} C(n,j) lo^j (1-lo)^(n-j) = alpha/2
      sum_{j=0}^{k} C(n,j) hi^j (1-hi)^(n-j) = alpha/2
    Boundary cases return lo=0 when k=0 and hi=1 when k=n.
    """
    _check_count(k, n)
    _check_confidence(confidence)
    alpha = 1.0 - confidence
    lo = 0.0 if k == 0 else betainc_inv(k, n - k + 1, alpha / 2.0)
    hi = 1.0 if k == n else betainc_inv(k + 1, n - k, 1.0 - alpha / 2.0)
    return lo, hi


def binomial_pmf(k: int, n: int, p: float) -> float:
    """Exact binomial probability mass P(X = k)."""
    if n < 0:
        raise ValueError("n must be non-negative")
    if k < 0 or k > n:
        return 0.0
    if p < 0.0 or p > 1.0:
        raise ValueError("p must be in [0, 1]")
    if p == 0.0:
        return 1.0 if k == 0 else 0.0
    if p == 1.0:
        return 1.0 if k == n else 0.0
    log_pmf = (
        math.lgamma(n + 1)
        - math.lgamma(k + 1)
        - math.lgamma(n - k + 1)
        + k * math.log(p)
        + (n - k) * math.log1p(-p)
    )
    return math.exp(log_pmf)


def binomial_cdf(k: int, n: int, p: float) -> float:
    """Lower cumulative probability P(X <= k) for X ~ Binomial(n, p)."""
    if n < 0:
        raise ValueError("n must be non-negative")
    if p < 0.0 or p > 1.0:
        raise ValueError("p must be in [0, 1]")
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p == 0.0:
        return 1.0
    if p == 1.0:
        return 0.0
    # Identity: P(X <= k) = I_{1-p}(n - k, k + 1).
    return betainc(n - k, k + 1, 1.0 - p)


def gate_pass_probability(threshold: int, n: int, p: float) -> float:
    """Exact probability of a >= threshold out of n gate.

    P(X >= threshold), where X ~ Binomial(n, p), evaluated directly through the
    regularized incomplete beta function to avoid cancellation near 1.
    """
    if n < 1:
        raise ValueError("n must be a positive integer")
    if threshold < 0 or threshold > n:
        raise ValueError("threshold must satisfy 0 <= threshold <= n")
    if p < 0.0 or p > 1.0:
        raise ValueError("p must be in [0, 1]")
    if threshold == 0:
        return 1.0
    if p == 0.0:
        return 0.0
    if p == 1.0:
        return 1.0
    # Identity: P(X >= threshold) = I_p(threshold, n - threshold + 1).
    return betainc(threshold, n - threshold + 1, p)


def zero_event_upper_exact(n: int, alpha: float = 0.05) -> float:
    """One-sided exact upper bound after zero events in n runs.

    Solves (1 - p)^n = alpha for p.
    """
    if n < 1:
        raise ValueError("n must be a positive integer")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be strictly between 0 and 1")
    return 1.0 - alpha ** (1.0 / n)


def wilson_zero_upper_one_sided(n: int, alpha: float = 0.05) -> float:
    """One-sided Wilson upper bound after zero events in n runs."""
    if n < 1:
        raise ValueError("n must be a positive integer")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be strictly between 0 and 1")
    z = normal_quantile(1.0 - alpha)
    z2 = z * z
    denominator = 1.0 + z2 / n
    center = (z2 / (2.0 * n)) / denominator
    half_width = z * math.sqrt(z2 / (4.0 * n * n)) / denominator
    return min(1.0, center + half_width)


def required_zero_event_runs(rate: float, alpha: float = 0.05) -> int:
    """Minimum runs needed to exclude `rate` with zero observed events."""
    if not 0.0 < rate < 1.0:
        raise ValueError("rate must be strictly between 0 and 1")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be strictly between 0 and 1")
    return math.ceil(math.log(alpha) / math.log1p(-rate))
