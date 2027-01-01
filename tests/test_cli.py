"""CLI integration tests for human and JSON output."""

from __future__ import annotations

import json

from asrci.cli import main


def test_card_json_and_human_output(capsys) -> None:
    assert main(["card", "--k", "2", "--n", "8", "--gate", "2", "--of", "8", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["command"] == "card"
    assert abs(data["wilson"]["lower"] - 0.0714792128) < 1e-6
    assert len(data["gate"]["curve"]) == 6
    assert abs(data["gate"]["curve"][1]["pass_probability"] - 0.0572) < 1e-4

    assert main(["card", "--k", "2", "--n", "8", "--gate", "2", "--of", "8"]) == 0
    text = capsys.readouterr().out
    assert "ASR reporting card" in text
    assert "Wilson" in text
    assert "7.1%" in text
    assert "59.1%" in text
    assert "Pass probability is P(meeting the gate | true rate)" in text


def test_gate_json_output(capsys) -> None:
    assert main(["gate", "--threshold", "2", "--of", "8", "--true-p", "0.05,0.15,0.25", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    values = [row["pass_probability"] for row in data["rows"]]
    assert abs(values[0] - 0.0572446503) < 1e-9
    assert abs(values[1] - 0.3428169690) < 1e-9
    assert abs(values[2] - 0.6329193115) < 1e-9


def test_zero_json_output(capsys) -> None:
    assert main(["zero", "--n", "44", "--rate", "0.05", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert abs(data["exact_upper"] - 0.0658187711) < 1e-9
    assert data["required_runs"] == 59


def test_power_json_output(capsys) -> None:
    assert main(["power", "--p0", "0.05", "--p1", "0.25", "--cost-per-run", "1.25", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["nominal_formula_n_per_arm"] == 39
    assert data["exact_verified_n_per_arm"] == 36
    assert data["total_runs_both_arms"] == 72
    assert abs(data["total_cost"] - 90.0) < 1e-9


def test_sprt_json_and_human_output(capsys) -> None:
    assert main(["sprt", "--p0", "0.05", "--p1", "0.25", "--cost-per-run", "2", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["command"] == "sprt"
    assert data["achieved_alpha"] <= 0.07
    assert data["achieved_beta"] <= 0.22
    assert len(data["decision_table"]) == 15
    assert data["expected_savings_h0_cost"] is not None

    assert main(["sprt", "--p0", "0.05", "--p1", "0.25"]) == 0
    text = capsys.readouterr().out
    assert "Truncated Wald SPRT" in text
    assert "alpha achieved" in text
    assert "Decision boundaries" in text


def test_cli_rejects_bad_inputs(capsys) -> None:
    assert main(["card", "--k", "9", "--n", "8"]) == 2
    err = capsys.readouterr().err
    assert "0 <= k <= n" in err

    assert main(["gate", "--threshold", "9", "--of", "8", "--true-p", "0.1"]) == 2
    assert "threshold" in capsys.readouterr().err
