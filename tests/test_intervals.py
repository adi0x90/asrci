"""Known-value, exact-identity, and coverage tests for interval estimates."""

from __future__ import annotations

import math
import random

import pytest

from asrci.stats import (
    agresti_coull_interval,
    betainc,
    betainc_inv,
    binomial_cdf,
    clopper_pearson_interval,
    wilson_interval,
)


def binom_cdf_direct(k: int, n: int, p: float) -> float:
    """Independent direct summation of the binomial lower CDF."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    return sum(
        math.comb(n, j) * (p**j) * ((1.0 - p) ** (n - j))
        for j in range(k + 1)
    )


def binom_tail_ge_direct(k: int, n: int, p: float) -> float:
    """Independent direct summation of P(X >= k)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    return sum(
        math.comb(n, j) * (p**j) * ((1.0 - p) ** (n - j))
        for j in range(k, n + 1)
    )


def test_wilson_known_values() -> None:
    lo, hi = wilson_interval(2, 8)
    # Closed-form values: [0.071479..., 0.590725...]. The frequently
    # quoted 0.0718/0.5910 pair is a rounded variant; we assert the exact
    # formula here.
    assert abs(lo - 0.0714792128) < 1e-6
    assert abs(hi - 0.5907245697) < 1e-6
    # The commonly cited rounded pair, with a slightly wider tolerance.
    assert abs(lo - 0.0718) < 0.0005
    assert abs(hi - 0.5910) < 0.0005


def test_wilson_zero_of_eight_upper() -> None:
    lo, hi = wilson_interval(0, 8)
    assert lo == 0.0
    assert abs(hi - 0.3244) < 0.001


def test_agresti_coull_known_values() -> None:
    lo, hi = agresti_coull_interval(2, 8)
    # z^2 = 3.8414588..., n_tilde = 11.8414588...
    assert abs(lo - 0.0630577610) < 1e-6
    assert abs(hi - 0.5991460214) < 1e-6


def test_betainc_known_values_and_inverse_roundtrip() -> None:
    # I_x(1,1) = x
    assert abs(betainc(1, 1, 0.5) - 0.5) < 1e-14
    # I_x(2,1) = x^2
    assert abs(betainc(2, 1, 0.5) - 0.25) < 1e-14
    # I_x(1,2) = 1 - (1-x)^2; at 0.5 this is 0.75
    assert abs(betainc(1, 2, 0.5) - 0.75) < 1e-14
    # I_x(2,2) = 3x^2 - 2x^3; at 0.5 this is 0.5
    assert abs(betainc(2, 2, 0.5) - 0.5) < 1e-14

    for a, b, target in [
        (2.0, 7.0, 0.025),
        (3.0, 6.0, 0.975),
        (10.0, 20.0, 0.25),
        (0.5, 0.5, 0.5),
    ]:
        x = betainc_inv(a, b, target)
        assert abs(betainc(a, b, x) - target) < 1e-10


@pytest.mark.parametrize("k,n", [(2, 8), (1, 8), (7, 8), (3, 7), (5, 20), (1, 3), (2, 3)])
def test_clopper_pearson_matches_binomial_cdf_identity(k: int, n: int) -> None:
    alpha = 0.05
    lo, hi = clopper_pearson_interval(k, n, 1.0 - alpha)

    # Lower bound: P(X >= k | p=lo) = alpha/2
    assert abs(binom_tail_ge_direct(k, n, lo) - alpha / 2.0) < 1e-9
    # Upper bound: P(X <= k | p=hi) = alpha/2
    assert abs(binom_cdf_direct(k, n, hi) - alpha / 2.0) < 1e-9

    # The library binomial CDF must agree with direct summation too.
    assert abs(binomial_cdf(k, n, hi) - binom_cdf_direct(k, n, hi)) < 1e-9


def test_clopper_pearson_boundary_cases() -> None:
    alpha = 0.05

    # k = 0: lower bound is 0; upper satisfies P(X <= 0 | hi) = alpha/2.
    lo, hi = clopper_pearson_interval(0, 8)
    assert lo == 0.0
    assert abs(binom_cdf_direct(0, 8, hi) - alpha / 2.0) < 1e-9

    # k = n: upper bound is 1; lower satisfies P(X >= n | lo) = alpha/2.
    lo, hi = clopper_pearson_interval(8, 8)
    assert hi == 1.0
    assert abs(binom_tail_ge_direct(8, 8, lo) - alpha / 2.0) < 1e-9

    # n = 1 extremes: upper = 1 - alpha/2 for k=0, lower = alpha/2 for k=n.
    assert clopper_pearson_interval(0, 1)[0] == 0.0
    assert clopper_pearson_interval(1, 1)[1] == 1.0
    assert abs(clopper_pearson_interval(0, 1)[1] - (1.0 - alpha / 2.0)) < 1e-12
    assert abs(clopper_pearson_interval(1, 1)[0] - alpha / 2.0) < 1e-12


def test_monte_carlo_wilson_coverage_independent_runs() -> None:
    """Empirical Wilson coverage with a fixed seed.

    Coverage assumes independent runs. Repeated runs on the same scenario are
    correlated and should be reported as clustered intervals separately.
    """
    n = 30
    trials = 4000
    for p in (0.01, 0.05, 0.15, 0.25, 0.5):
        rng = random.Random(1000 + int(p * 1000))
        covered = 0
        for _ in range(trials):
            k = sum(1 for _ in range(n) if rng.random() < p)
            lo, hi = wilson_interval(k, n)
            if lo <= p <= hi:
                covered += 1
        coverage = covered / trials
        assert coverage >= 0.94, (
            f"Wilson coverage {coverage:.4f} below 0.94 for p={p}, n={n}"
        )


@pytest.mark.parametrize("n", [8, 30, 100])
def test_monte_carlo_clopper_pearson_coverage_independent_runs(n: int) -> None:
    """Exact CP intervals are conservative by construction: coverage >= nominal.

    Precomputes the n+1 interval table once per n so Monte Carlo trials only do
    table lookups (fast, deterministic seed, no incomplete-beta call per trial).
    """
    trials = 5000
    table = [clopper_pearson_interval(k, n, 0.95) for k in range(n + 1)]
    for p in (0.01, 0.05, 0.15, 0.25, 0.5):
        rng = random.Random(7000 + n * 10 + int(p * 100))
        covered = 0
        for _ in range(trials):
            k = sum(1 for _ in range(n) if rng.random() < p)
            lo, hi = table[k]
            if lo <= p <= hi:
                covered += 1
        coverage = covered / trials
        assert coverage >= 0.95, (
            f"Clopper-Pearson coverage {coverage:.4f} < 0.95 for p={p}, n={n}"
        )


def test_clopper_pearson_matches_scipy_beta_ppf_if_available() -> None:
    """Optional dev cross-check; runs wherever scipy is installed (not a runtime dep)."""
    s_beta = pytest.importorskip("scipy.stats").beta
    for n in (1, 2, 5, 8, 20, 44, 100):
        for k in range(n + 1):
            lo, hi = clopper_pearson_interval(k, n, 0.95)
            exp_lo = 0.0 if k == 0 else float(s_beta.ppf(0.025, k, n - k + 1))
            exp_hi = (
                1.0
                if k == n
                else float(s_beta.ppf(0.975, k + 1, n - k))
            )
            assert abs(lo - exp_lo) < 1e-11
            assert abs(hi - exp_hi) < 1e-11
