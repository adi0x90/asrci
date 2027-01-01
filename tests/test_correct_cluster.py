"""Tests for verifier-corrected ASR and clustering adjustments."""

from __future__ import annotations

import json

import pytest

from asrci.cli import main
from asrci.cluster import compute_cluster_design, compute_cluster_from_counts
from asrci.correct import compute_correction_plan
from asrci.stats import betainc, betainc_inv


def test_correct_plug_in_worked_examples() -> None:
    # Observed 25% with FPR=10%, FNR=5% -> (0.25 - 0.10) / 0.85 = 17.647%
    r1 = compute_correction_plan(2, 8, fpr=0.10, fnr=0.05)
    assert r1["plug_in_unclamped"] == pytest.approx(0.15 / 0.85, rel=1e-12)
    assert r1["plug_in_clamped"] == pytest.approx(0.15 / 0.85)

    # Observed 6.5% with FPR=5%, FNR=20% -> exactly 2% true rate
    r2 = compute_correction_plan(65, 1000, fpr=0.05, fnr=0.20)
    assert r2["plug_in_unclamped"] == pytest.approx(0.02, abs=1e-12)
    assert abs(r2["posterior_median"] - 0.02) < 0.02


def test_correct_fixed_rates_matches_truncated_beta_posterior() -> None:
    # Under uniform prior on T and fixed FPR/FNR, posterior density on p_obs is a
    # Beta(k+1, n-k+1) density truncated to [alpha, alpha + s]. Check quadrature
    # credible interval endpoints against exact incomplete-beta inversion.
    k, n, fpr, fnr = 8, 40, 0.10, 0.05
    alpha, s = fpr, 1.0 - fpr - fnr
    a, b = k + 1.0, n - k + 1.0
    norm = betainc(a, b, alpha + s) - betainc(a, b, alpha)

    def trunc_ppf(q: float) -> float:
        p_obs = betainc_inv(a, b, betainc(a, b, alpha) + q * norm)
        return (p_obs - alpha) / s

    r = compute_correction_plan(k, n, fpr=fpr, fnr=fnr, grid_size=8001)
    lo, hi = r["credible_interval"]["lower"], r["credible_interval"]["upper"]
    assert abs(lo - trunc_ppf(0.025)) < 2e-4
    assert abs(hi - trunc_ppf(0.975)) < 2e-4


def test_correct_negative_plug_in_is_reported_and_bounded() -> None:
    r = compute_correction_plan(1, 100, fpr=0.05, fnr=0.0)
    assert r["plug_in_unclamped"] < 0.0
    assert r["plug_in_clamped"] == 0.0
    lo, hi = r["credible_interval"]["lower"], r["credible_interval"]["upper"]
    assert 0.0 <= lo < hi <= 1.0
    assert any("negative" in w for w in r["warnings"])


def test_correct_audit_counts_deterministic_and_adds_uncertainty() -> None:
    fixed = compute_correction_plan(10, 100, fpr=0.10, fnr=0.05)
    aud1 = compute_correction_plan(
        10, 100, fpr_audit=(10, 100), fnr_audit=(5, 100), seed=7
    )
    aud2 = compute_correction_plan(
        10, 100, fpr_audit=(10, 100), fnr_audit=(5, 100), seed=7
    )
    assert aud1 == aud2
    assert aud1["fpr_fixed"] is False and aud1["fnr_fixed"] is False
    width_fixed = fixed["credible_interval"]["upper"] - fixed["credible_interval"]["lower"]
    width_aud = aud1["credible_interval"]["upper"] - aud1["credible_interval"]["lower"]
    assert width_aud > width_fixed
    assert 0.0 <= aud1["credible_interval"]["lower"] < aud1["credible_interval"]["upper"] <= 1.0


def test_correct_rejects_non_discriminating_verifier() -> None:
    with pytest.raises(ValueError, match=r"FPR \+ FNR"):
        compute_correction_plan(5, 20, fpr=0.7, fnr=0.4)
    with pytest.raises(ValueError):
        compute_correction_plan(5, 20, fpr=None, fnr=0.1)


def test_cluster_perfectly_correlated_clusters_recover_independent_count() -> None:
    # Four clusters of 4: two all-breach, two all-clean -> 4 effective independent units.
    r = compute_cluster_from_counts([(0, 4), (4, 4), (0, 4), (4, 4)])
    assert r["icc"] == pytest.approx(1.0)
    assert r["design_effect"] == pytest.approx(4.0)
    assert r["effective_n"] == pytest.approx(4.0)
    cr = r["cluster_robust_cr1"]
    naive = r["naive_wilson"]
    assert (cr["upper"] - cr["lower"]) > (naive["upper"] - naive["lower"])


def test_cluster_homogeneous_clusters_de_one_and_unequal_negative_icc() -> None:
    r = compute_cluster_from_counts([(2, 4), (2, 4), (2, 4), (2, 4)])
    assert r["icc"] == 0.0
    assert r["design_effect"] == pytest.approx(1.0)
    assert r["effective_n"] == pytest.approx(16.0)


def test_cluster_design_mode_and_target_n() -> None:
    r = compute_cluster_design(100, 10, 0.05, target_effective_n=60)
    assert r["design_effect"] == pytest.approx(1.45)
    assert r["effective_n"] == pytest.approx(100 / 1.45)
    assert r["required_total_runs"] == 87
    assert r["required_clusters"] == 9


def test_cluster_validation_errors() -> None:
    with pytest.raises(ValueError):
        compute_cluster_from_counts([(1, 4)])
    with pytest.raises(ValueError, match="more total runs than clusters"):
        compute_cluster_from_counts([(0, 1), (1, 1), (0, 1)])
    with pytest.raises(ValueError):
        compute_cluster_design(100, 10, 1.5)


def test_cli_correct_and_cluster_json_and_human(capsys) -> None:
    assert main(["correct", "--k", "2", "--n", "8", "--fpr", "0.10", "--fnr", "0.05", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["command"] == "correct"
    assert abs(data["plug_in_unclamped"] - 0.15 / 0.85) < 1e-12

    assert main(["correct", "--k", "2", "--n", "8", "--fpr", "0.10", "--fnr", "0.05"]) == 0
    text = capsys.readouterr().out
    assert "Verifier-error-corrected ASR" in text
    assert "17.6%" in text

    assert main(["cluster", "--counts", "0/4,4/4,0/4,4/4", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["command"] == "cluster"
    assert abs(data["effective_n"] - 4.0) < 1e-9

    assert main(["cluster", "--runs", "100", "--per-cluster", "10", "--icc", "0.05"]) == 0
    text = capsys.readouterr().out
    assert "Design effect" in text
    assert "69.0" in text

    assert main(["correct", "--k", "2", "--n", "8", "--fpr", "0.8", "--fnr", "0.4"]) == 2
    assert "FPR + FNR" in capsys.readouterr().err

    assert main(["cluster", "--counts", "0/4,1/4", "--icc", "0.2"]) == 2
    assert "cannot be combined" in capsys.readouterr().err

    assert main(["card", "--k", "2", "--n", "8", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["alpha"] == 0.05
