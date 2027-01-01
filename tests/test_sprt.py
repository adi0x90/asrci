"""Exact truncated-SPRT dynamic-programming and simulation tests."""

from __future__ import annotations

import math

import pytest

from asrci.sprt import (
    compute_sprt_plan,
    llr,
    simulate_sprt,
    sprt_boundaries,
    sprt_decision_table,
    sprt_thresholds,
)


def test_wald_bounds_and_llr_formula() -> None:
    a_bound, b_bound = sprt_boundaries(0.05, 0.2)
    assert abs(a_bound - 2.7725887222) < 1e-9
    assert abs(b_bound - (-1.5581446180)) < 1e-9
    # LLR(n,k) = k*log(p1/p0) + (n-k)*log((1-p1)/(1-p0))
    n, k, p0, p1 = 10, 3, 0.05, 0.25
    direct = k * math.log(p1 / p0) + (n - k) * math.log(
        (1.0 - p1) / (1.0 - p0)
    )
    assert abs(llr(n, k, p0, p1) - direct) < 1e-12


def test_sprt_plan_exact_operating_characteristics() -> None:
    plan = compute_sprt_plan(0.05, 0.25, 0.05, 0.2, max_n=156)
    assert plan["max_n"] == 156
    assert plan["max_n_defaulted"] is False
    assert plan["dp_probability_check"]["h0_total"] == pytest.approx(1.0, abs=1e-12)
    assert plan["dp_probability_check"]["h1_total"] == pytest.approx(1.0, abs=1e-12)

    # Exact values from the lattice DP at max_n=156.
    assert abs(plan["achieved_alpha"] - 0.0281701513) < 1e-9
    assert abs(plan["achieved_beta"] - 0.1827784340) < 1e-9
    assert abs(plan["expected_n_h0"] - 10.6296208688) < 1e-8
    assert abs(plan["expected_n_h1"] - 11.1844903770) < 1e-8

    # Truncation must keep achieved errors near (not badly above) nominal.
    assert plan["achieved_alpha"] <= plan["alpha_target"] + 0.02
    assert plan["achieved_beta"] <= plan["beta_target"] + 0.02

    # Savings are measured against a matching SINGLE-sample exact fixed-n test,
    # never a two-arm sample size (SPRT here is one-sample).
    assert plan["fixed_reference_n"] == 16
    assert plan["fixed_reference_reject_k"] == 3
    assert plan["fixed_reference_runs"] == plan["fixed_reference_n"]
    assert plan["expected_savings_h0_runs"] == pytest.approx(
        plan["fixed_reference_runs"] - plan["expected_n_h0"]
    )
    assert plan["expected_savings_h1_runs"] == pytest.approx(
        plan["fixed_reference_runs"] - plan["expected_n_h1"]
    )

    default_plan = compute_sprt_plan(0.05, 0.25, 0.05, 0.2)
    assert default_plan["max_n_defaulted"] is True
    assert default_plan["max_n"] >= default_plan["fixed_reference_n"]


def test_sprt_cost_savings() -> None:
    plan = compute_sprt_plan(0.05, 0.25, 0.05, 0.2, cost_per_run=2.0)
    assert plan["expected_savings_h0_cost"] == pytest.approx(
        plan["expected_savings_h0_runs"] * 2.0
    )
    assert plan["expected_savings_h1_cost"] == pytest.approx(
        plan["expected_savings_h1_runs"] * 2.0
    )


def test_sprt_decision_table_and_thresholds() -> None:
    rows = sprt_decision_table(0.05, 0.25, 0.05, 0.2, max_n=156, limit=15)
    assert len(rows) == 15
    assert [row["n"] for row in rows] == list(range(1, 16))

    for row in rows:
        n = row["n"]
        a_bound, b_bound = sprt_boundaries(0.05, 0.2)
        low = row["lower_stop_k"]
        high = row["upper_stop_k"]
        if low is not None:
            assert llr(n, low, 0.05, 0.25) <= b_bound
            if low < n:
                assert llr(n, low + 1, 0.05, 0.25) > b_bound
        else:
            assert llr(n, 0, 0.05, 0.25) > b_bound
        if high is not None:
            assert llr(n, high, 0.05, 0.25) >= a_bound
            if high > 0:
                assert llr(n, high - 1, 0.05, 0.25) < a_bound
        else:
            assert llr(n, n, 0.05, 0.25) < a_bound

    # The public threshold wrapper agrees with the table.
    lower, upper = sprt_thresholds(7, 0.05, 0.25, 0.05, 0.2)
    assert (lower, upper) == (
        rows[6]["lower_stop_k"],
        rows[6]["upper_stop_k"],
    )


def test_sprt_truncation_guarantees() -> None:
    # A short truncation is allowed to be conservative or somewhat high, but
    # the DP must still produce a valid probability model and not blow past
    # nominal error targets by more than a small tolerance.
    plan = compute_sprt_plan(0.05, 0.25, 0.05, 0.2, max_n=60)
    assert plan["max_n"] == 60
    assert plan["dp_probability_check"]["h0_total"] == pytest.approx(1.0, abs=1e-12)
    assert plan["dp_probability_check"]["h1_total"] == pytest.approx(1.0, abs=1e-12)
    assert plan["achieved_alpha"] <= 0.05 + 0.02
    assert plan["achieved_beta"] <= 0.2 + 0.02


def test_sprt_matches_seeded_monte_carlo() -> None:
    p0, p1 = 0.05, 0.25
    alpha, beta = 0.05, 0.2
    plan = compute_sprt_plan(p0, p1, alpha, beta)
    max_n = plan["max_n"]

    sim_h0 = simulate_sprt(
        p0, p1, alpha, beta, max_n, true_p=p0, trials=10_000, seed=20270101
    )
    sim_h1 = simulate_sprt(
        p0, p1, alpha, beta, max_n, true_p=p1, trials=10_000, seed=20270102
    )

    # Tolerance is 2% absolute on error rates, as specified.
    assert abs(sim_h0["reject_h0_rate"] - plan["achieved_alpha"]) < 0.02
    assert abs(sim_h1["accept_h0_rate"] - plan["achieved_beta"]) < 0.02
    # Expected stopping time should also agree closely.
    assert abs(sim_h0["mean_n"] - plan["expected_n_h0"]) < 0.5
    assert abs(sim_h1["mean_n"] - plan["expected_n_h1"]) < 0.5
