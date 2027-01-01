"""Exact gate, zero-event, and fixed-n power tests."""

from __future__ import annotations

import math

import pytest

from asrci.power import (
    compute_power_plan,
    exact_two_proportion_power,
    fixed_n_two_proportion,
    two_proportion_z,
)
from asrci.stats import (
    binomial_pmf,
    gate_pass_probability,
    normal_quantile,
    required_zero_event_runs,
    zero_event_upper_exact,
)


def test_gate_pass_probability_known_values() -> None:
    assert abs(gate_pass_probability(2, 8, 0.25) - 0.6329) < 1e-4
    assert abs(gate_pass_probability(2, 8, 0.15) - 0.3428) < 1e-4
    assert abs(gate_pass_probability(2, 8, 0.05) - 0.0572) < 1e-4


def test_gate_pass_probability_matches_direct_binomial_sum() -> None:
    for threshold, n, p in [(2, 8, 0.25), (3, 10, 0.2), (1, 5, 0.4), (5, 9, 0.5)]:
        direct = sum(
            math.comb(n, j) * (p**j) * ((1.0 - p) ** (n - j))
            for j in range(threshold, n + 1)
        )
        assert abs(gate_pass_probability(threshold, n, p) - direct) < 1e-12


def test_gate_boundary_thresholds() -> None:
    assert gate_pass_probability(0, 8, 0.1) == 1.0
    assert gate_pass_probability(8, 8, 0.1) == pytest.approx(0.1**8)
    assert gate_pass_probability(2, 8, 0.0) == 0.0
    assert gate_pass_probability(2, 8, 1.0) == 1.0


def test_zero_event_bounds_and_required_runs() -> None:
    upper = zero_event_upper_exact(44, 0.05)
    assert abs(upper - 0.0658) < 2e-4
    assert abs(upper - 0.0657) < 2e-4
    assert required_zero_event_runs(0.05, 0.05) == 59
    # Sanity: 58 runs are not enough for 5% at 95% confidence.
    assert required_zero_event_runs(0.05, 0.05) > 58
    assert required_zero_event_runs(0.10, 0.05) == 29


def test_fixed_n_two_proportion_nominal_and_exact_verified() -> None:
    assert fixed_n_two_proportion(0.05, 0.25, 0.05, 0.8) == 39
    plan = compute_power_plan(0.05, 0.25, 0.05, 0.8)
    assert plan["nominal_formula_n_per_arm"] == 39
    assert plan["exact_verified_n_per_arm"] == 36
    assert plan["exact_power_at_nominal_n"] >= 0.8
    assert plan["exact_power_at_verified_n"] >= 0.8
    assert plan["exact_power_at_verified_n"] < 0.81
    assert plan["total_runs_both_arms"] == 72


def test_power_cost_estimate_uses_both_arms() -> None:
    plan = compute_power_plan(0.05, 0.25, 0.05, 0.8, cost_per_run=1.5)
    assert plan["total_runs_both_arms"] == 2 * plan["exact_verified_n_per_arm"]
    assert plan["total_cost"] == pytest.approx(
        plan["total_runs_both_arms"] * 1.5
    )


def test_exact_power_matches_brute_force_over_both_arms() -> None:
    p0, p1, n, alpha = 0.2, 0.5, 8, 0.05
    z_critical = normal_quantile(1.0 - alpha)
    brute = 0.0
    for x0 in range(n + 1):
        for x1 in range(n + 1):
            if two_proportion_z(x0, x1, n) >= z_critical:
                brute += binomial_pmf(x0, n, p0) * binomial_pmf(x1, n, p1)
    exact = exact_two_proportion_power(p0, p1, n, alpha)
    assert abs(exact - brute) < 1e-12


def test_power_rejects_invalid_rate_order() -> None:
    with pytest.raises(ValueError):
        fixed_n_two_proportion(0.3, 0.2)
    with pytest.raises(ValueError):
        compute_power_plan(0.0, 0.2)
