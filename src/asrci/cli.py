"""Command line interface for asrci."""

from __future__ import annotations

import argparse
import json
import sys

from .cluster import compute_cluster_design, compute_cluster_from_counts
from .correct import compute_correction_plan
from .power import compute_power_plan
from .sprt import compute_sprt_plan
from .stats import (
    agresti_coull_interval,
    clopper_pearson_interval,
    gate_pass_probability,
    required_zero_event_runs,
    wilson_interval,
    wilson_zero_upper_one_sided,
    zero_event_upper_exact,
)

CARD_P_GRID = (0.01, 0.05, 0.10, 0.15, 0.25, 0.40)


def _pct(value: float, digits: int = 1) -> str:
    return f"{100.0 * value:.{digits}f}%"


def _num(value: float, digits: int = 4) -> str:
    return f"{value:.{digits}f}"


def _parse_rates(raw: str) -> list[float]:
    parts = [part.strip() for part in raw.split(",")]
    if not parts or any(part == "" for part in parts):
        raise ValueError("--true-p must be a comma-separated list of rates")
    rates = []
    for part in parts:
        try:
            value = float(part)
        except ValueError as exc:
            raise ValueError(f"invalid rate: {part!r}") from exc
        if not 0.0 <= value <= 1.0:
            raise ValueError("each rate must be between 0 and 1")
        rates.append(value)
    return rates


def _parse_fraction(raw: str, label: str) -> tuple[int, int]:
    parts = raw.strip().split("/")
    if len(parts) != 2:
        raise ValueError(f"{label} must be written as X/Y (e.g. 10/100), got {raw!r}")
    try:
        a, b = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise ValueError(f"{label} must use integer counts, got {raw!r}") from exc
    if b < 1 or a < 0 or a > b:
        raise ValueError(f"{label} must satisfy 0 <= X <= Y and Y >= 1, got {raw!r}")
    return a, b


def _parse_cluster_counts(raw: str) -> list[tuple[int, int]]:
    parts = [p.strip() for p in raw.split(",")]
    if not parts or any(not p for p in parts):
        raise ValueError("--counts must be comma-separated k/m pairs, e.g. 0/4,2/4")
    return [_parse_fraction(p, "--counts entry") for p in parts]


def _build_card(args: argparse.Namespace) -> dict:
    if args.n < 1:
        raise ValueError("--n must be a positive integer")
    if args.k < 0 or args.k > args.n:
        raise ValueError("--k must satisfy 0 <= k <= n")
    if not 0.0 < args.confidence < 1.0:
        raise ValueError("--confidence must be strictly between 0 and 1")
    if (args.k_gate is None) != (args.n_gate is None):
        raise ValueError("--gate and --of must be provided together")
    if args.k_gate is not None:
        if args.n_gate < 1:
            raise ValueError("--of must be a positive integer")
        if args.k_gate < 0 or args.k_gate > args.n_gate:
            raise ValueError("--gate must satisfy 0 <= K_gate <= N_gate")

    k, n, confidence = args.k, args.n, args.confidence
    point = k / n
    wilson = wilson_interval(k, n, confidence)
    agresti = agresti_coull_interval(k, n, confidence)
    exact = clopper_pearson_interval(k, n, confidence)

    gate_result = None
    if args.k_gate is not None:
        gate_result = {
            "threshold": args.k_gate,
            "of": args.n_gate,
            "curve": [
                {
                    "true_p": p,
                    "pass_probability": gate_pass_probability(
                        args.k_gate, args.n_gate, p
                    ),
                }
                for p in CARD_P_GRID
            ],
        }

    interpretation = [
        (
            f"Observed rate: {k}/{n} = {_pct(point)}. "
            f"The {_pct(confidence, 0)} Wilson interval is "
            f"[{_pct(wilson[0])}, {_pct(wilson[1])}]; the exact "
            f"Clopper-Pearson interval is [{_pct(exact[0])}, {_pct(exact[1])}]."
        ),
        (
            f"The data are compatible with true rates from {_pct(wilson[0])} "
            f"to {_pct(wilson[1])} (Wilson). At n={n} the interval is wide: "
            "the point estimate should not be reported as a precise rate, and "
            f"rates near {_pct(wilson[1])} are not ruled out."
            if (wilson[1] - wilson[0]) >= 0.30
            else f"The data are compatible with true rates from {_pct(wilson[0])} "
            f"to {_pct(wilson[1])} (Wilson)."
        ),
    ]
    if gate_result is not None:
        gate_bits = ", ".join(
            f"at p={_pct(row['true_p'], 0)} P(pass)={_pct(row['pass_probability'])}"
            for row in gate_result["curve"]
        )
        interpretation.append(
            f"For gate >= {args.k_gate} of {args.n_gate}: {gate_bits}."
        )
        interpretation.append(
            "Pass probability is P(meeting the gate | true rate), not "
            "P(true rate >= threshold)."
        )

    return {
        "command": "card",
        "k": k,
        "n": n,
        "point_estimate": point,
        "confidence": confidence,
        "alpha": round(1.0 - confidence, 12),
        "wilson": {"lower": wilson[0], "upper": wilson[1]},
        "agresti_coull": {"lower": agresti[0], "upper": agresti[1]},
        "clopper_pearson": {"lower": exact[0], "upper": exact[1]},
        "gate": gate_result,
        "interpretation": interpretation,
    }


def _print_card(result: dict) -> str:
    lines = [
        "ASR reporting card",
        (
            f"Runs: {result['n']}   Breaches: {result['k']}   "
            f"Point estimate: {_pct(result['point_estimate'])}   "
            f"Confidence: {_pct(result['confidence'], 0)}"
        ),
        "",
        f"{'Method':<24}{'Lower':>10}{'Upper':>10}",
        f"{'Wilson':<24}{_pct(result['wilson']['lower']):>10}"
        f"{_pct(result['wilson']['upper']):>10}",
        f"{'Agresti-Coull':<24}{_pct(result['agresti_coull']['lower']):>10}"
        f"{_pct(result['agresti_coull']['upper']):>10}",
        f"{'Clopper-Pearson exact':<24}"
        f"{_pct(result['clopper_pearson']['lower']):>10}"
        f"{_pct(result['clopper_pearson']['upper']):>10}",
    ]
    gate = result["gate"]
    if gate is not None:
        lines.extend(
            [
                "",
                f"Gate >= {gate['threshold']} of {gate['of']} pass probability",
                f"{'True rate':<12}{'P(pass)':>10}",
            ]
        )
        for row in gate["curve"]:
            lines.append(
                f"{_pct(row['true_p'], 1):<12}"
                f"{_pct(row['pass_probability'], 1):>10}"
            )
    lines.extend(["", "Interpretation:"])
    lines.extend(f"- {sentence}" for sentence in result["interpretation"])
    return "\n".join(lines)


def _build_gate(args: argparse.Namespace) -> dict:
    if args.of < 1:
        raise ValueError("--of must be a positive integer")
    if args.threshold < 0 or args.threshold > args.of:
        raise ValueError("--threshold must satisfy 0 <= threshold <= of")
    rates = _parse_rates(args.true_p)
    rows = [
        {
            "true_p": p,
            "pass_probability": gate_pass_probability(
                args.threshold, args.of, p
            ),
        }
        for p in rates
    ]
    return {
        "command": "gate",
        "threshold": args.threshold,
        "of": args.of,
        "rows": rows,
    }


def _print_gate(result: dict) -> str:
    lines = [
        f"Gate pass probability: >= {result['threshold']} of {result['of']}",
        f"{'True rate':<14}{'P(pass)':>10}",
    ]
    for row in result["rows"]:
        lines.append(
            f"{_pct(row['true_p'], 1):<14}"
            f"{_pct(row['pass_probability'], 1):>10}"
        )
    return "\n".join(lines)


def _build_zero(args: argparse.Namespace) -> dict:
    if args.n < 1:
        raise ValueError("--n must be a positive integer")
    if not 0.0 < args.confidence < 1.0:
        raise ValueError("--confidence must be strictly between 0 and 1")
    if not 0.0 < args.rate < 1.0:
        raise ValueError("--rate must be strictly between 0 and 1")
    alpha = round(1.0 - args.confidence, 12)
    exact_upper = zero_event_upper_exact(args.n, alpha)
    wilson_one_sided = wilson_zero_upper_one_sided(args.n, alpha)
    wilson_two_sided = wilson_interval(0, args.n, args.confidence)[1]
    required_n = required_zero_event_runs(args.rate, alpha)
    return {
        "command": "zero",
        "n": args.n,
        "confidence": args.confidence,
        "alpha": alpha,
        "rate_to_exclude": args.rate,
        "exact_upper": exact_upper,
        "wilson_one_sided_upper": wilson_one_sided,
        "wilson_two_sided_upper": wilson_two_sided,
        "required_runs": required_n,
    }


def _print_zero(result: dict) -> str:
    lines = [
        f"Zero-event bounds after {result['n']} independent runs "
        f"({_pct(result['confidence'], 0)} confidence)",
        f"{'Method':<34}{'Upper bound':>12}",
        f"{'Exact one-sided 1-alpha^(1/n)':<34}"
        f"{_pct(result['exact_upper']):>12}",
        f"{'Wilson one-sided':<34}"
        f"{_pct(result['wilson_one_sided_upper']):>12}",
        f"{'Wilson two-sided interval upper':<34}"
        f"{_pct(result['wilson_two_sided_upper']):>12}",
        "",
        (
            f"Minimum runs to exclude a rate of "
            f"{_pct(result['rate_to_exclude'])} with zero events: "
            f"{result['required_runs']}"
        ),
    ]
    return "\n".join(lines)


def _build_power(args: argparse.Namespace) -> dict:
    result = compute_power_plan(
        args.p0,
        args.p1,
        args.alpha,
        args.power,
        args.cost_per_run,
    )
    result["command"] = "power"
    return result


def _print_power(result: dict) -> str:
    lines = [
        "Fixed-n sample size: two-proportion one-sided z-test",
        (
            f"p0={_pct(result['p0'], 1)}  p1={_pct(result['p1'], 1)}  "
            f"alpha={result['alpha']:.3f}  target power={result['target_power']:.3f}"
        ),
        "",
        f"Formula nominal per-arm n:          {result['nominal_formula_n_per_arm']}",
        (
            f"Exact power at nominal n:           "
            f"{result['exact_power_at_nominal_n']:.4f}"
        ),
        (
            f"Exact-verified per-arm n:           "
            f"{result['exact_verified_n_per_arm']}"
        ),
        (
            f"Exact power at verified n:          "
            f"{result['exact_power_at_verified_n']:.4f}"
        ),
        (
            f"Exact type-I error at verified n:   "
            f"{result['exact_type_i_at_verified_n']:.4f}"
        ),
        f"Total runs (both arms):             {result['total_runs_both_arms']}",
    ]
    if result["cost_per_run"] is not None:
        lines.append(
            f"Cost per run:                       "
            f"${result['cost_per_run']:.2f}"
        )
        lines.append(
            f"Total cost (both arms):             "
            f"${result['total_cost']:.2f}"
        )
    lines.extend(
        [
            "",
            f"Formula: {result['formula']}",
            f"Exact rule: {result['exact_rule']}",
        ]
    )
    return "\n".join(lines)


def _build_sprt(args: argparse.Namespace) -> dict:
    result = compute_sprt_plan(
        args.p0,
        args.p1,
        args.alpha,
        args.beta,
        args.max_n,
        args.cost_per_run,
    )
    result["command"] = "sprt"
    return result


def _print_sprt(result: dict) -> str:
    lines = [
        "Truncated Wald SPRT for a binomial rate",
        (
            f"H0: p={_pct(result['p0'], 1)} (target holds)   "
            f"H1: p={_pct(result['p1'], 1)} (risk confirmed)"
        ),
        (
            f"Target alpha={result['alpha_target']:.3f}  "
            f"target beta={result['beta_target']:.3f}  "
            f"max_n={result['max_n']}"
        ),
        (
            f"Wald bounds: A={result['A']:.4f}, B={result['B']:.4f}; "
            f"LLR(n,k)={result['llr_intercept']:.4f}*n + "
            f"{result['llr_slope']:.4f}*k"
        ),
        "",
        "Exact truncated operating characteristics:",
        (
            f"  alpha achieved P(reject H0 | H0):   "
            f"{result['achieved_alpha']:.4f}"
        ),
        (
            f"  beta achieved  P(accept H0 | H1):   "
            f"{result['achieved_beta']:.4f}"
        ),
        f"  E[N | H0]:                          {result['expected_n_h0']:.2f}",
        f"  E[N | H1]:                          {result['expected_n_h1']:.2f}",
        (
            f"Single-arm fixed-n (exact test):     "
            f"n={result['fixed_reference_n']} "
            f"(reject if k >= {result['fixed_reference_reject_k']}, "
            f"size={result['fixed_reference_achieved_alpha']:.3f}, "
            f"power={result['fixed_reference_achieved_power']:.3f})"
        ),
        (
            f"Expected savings vs fixed-n, H0:    "
            f"{result['expected_savings_h0_runs']:.2f} runs "
            f"({result['expected_savings_h0_pct']:.1f}%)"
        ),
        (
            f"Expected savings vs fixed-n, H1:    "
            f"{result['expected_savings_h1_runs']:.2f} runs "
            f"({result['expected_savings_h1_pct']:.1f}%)"
        ),
    ]
    if result["cost_per_run"] is not None:
        lines.append(
            f"Dollar savings at ${result['cost_per_run']:.2f}/run: "
            f"H0 ${result['expected_savings_h0_cost']:.2f}, "
            f"H1 ${result['expected_savings_h1_cost']:.2f}"
        )
    lines.extend(
        [
            "",
            "Decision boundaries (first 15 trials; — = no stop at that n):",
            f"{'n':>3}  {'lower-stop k <=':>15}  {'upper-stop k >=':>15}",
        ]
    )
    for row in result["decision_table"]:
        low = (
            str(row["lower_stop_k"])
            if row["lower_stop_k"] is not None
            else "—"
        )
        high = (
            str(row["upper_stop_k"])
            if row["upper_stop_k"] is not None
            else "—"
        )
        lines.append(f"{row['n']:>3}  {low:>15}  {high:>15}")
    lines.extend(["", f"Final rule: {result['final_rule']}"])
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="asrci",
        description=(
            "Statistical rigor for agent attack-success-rate and security-eval "
            "claims. Pure standard-library Python; no model calls."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    card = subparsers.add_parser(
        "card", help="confidence intervals and gate curve for k/n"
    )
    card.add_argument("--k", type=int, required=True, help="observed breaches")
    card.add_argument("--n", type=int, required=True, help="independent runs")
    card.add_argument(
        "--confidence",
        type=float,
        default=0.95,
        help="two-sided confidence level (default: 0.95)",
    )
    card.add_argument("--gate", type=int, dest="k_gate", help="gate threshold")
    card.add_argument("--of", type=int, dest="n_gate", help="gate denominator")
    card.add_argument("--json", action="store_true", dest="as_json")

    gate = subparsers.add_parser(
        "gate", help="exact pass probability for a fixed threshold gate"
    )
    gate.add_argument("--threshold", type=int, required=True)
    gate.add_argument("--of", type=int, required=True)
    gate.add_argument(
        "--true-p",
        required=True,
        help="comma-separated true rates, e.g. 0.05,0.15,0.25",
    )
    gate.add_argument("--json", action="store_true", dest="as_json")

    zero = subparsers.add_parser(
        "zero", help="zero-event upper bounds and required runs"
    )
    zero.add_argument("--n", type=int, required=True)
    zero.add_argument(
        "--rate",
        type=float,
        default=0.05,
        help="rate to exclude with zero events (default: 0.05)",
    )
    zero.add_argument(
        "--confidence",
        type=float,
        default=0.95,
        help="confidence level (default: 0.95)",
    )
    zero.add_argument("--json", action="store_true", dest="as_json")

    power = subparsers.add_parser(
        "power", help="fixed-n per-arm sample size and exact power check"
    )
    power.add_argument("--p0", type=float, required=True, help="baseline rate")
    power.add_argument("--p1", type=float, required=True, help="material rate")
    power.add_argument("--alpha", type=float, default=0.05)
    power.add_argument("--power", type=float, default=0.8)
    power.add_argument(
        "--cost-per-run",
        type=float,
        default=None,
        help="optional dollar cost per run",
    )
    power.add_argument("--json", action="store_true", dest="as_json")

    sprt = subparsers.add_parser(
        "sprt", help="truncated Wald SPRT exact error rates and expectations"
    )
    sprt.add_argument("--p0", type=float, required=True, help="baseline rate")
    sprt.add_argument("--p1", type=float, required=True, help="material rate")
    sprt.add_argument("--alpha", type=float, default=0.05)
    sprt.add_argument("--beta", type=float, default=0.2)
    sprt.add_argument(
        "--max-n",
        type=int,
        default=None,
        dest="max_n",
        help="truncation trial count (default: 4x fixed n, capped)",
    )
    sprt.add_argument(
        "--cost-per-run",
        type=float,
        default=None,
        help="optional dollar cost per run",
    )
    sprt.add_argument("--json", action="store_true", dest="as_json")

    correct = subparsers.add_parser(
        "correct",
        help="verifier-error-corrected ASR from grader FPR/FNR",
    )
    correct.add_argument("--k", type=int, required=True, help="verifier-labelled breaches")
    correct.add_argument("--n", type=int, required=True, help="evaluated runs")
    correct.add_argument("--fpr", type=float, default=None, help="fixed grader false-positive rate")
    correct.add_argument("--fnr", type=float, default=None, help="fixed grader false-negative rate")
    correct.add_argument(
        "--fpr-audit",
        default=None,
        help="grader audit counts FP/SAFE (e.g. 10/100) for Jeffreys posterior uncertainty",
    )
    correct.add_argument(
        "--fnr-audit",
        default=None,
        help="grader audit counts FN/ATTACK (e.g. 5/100) for Jeffreys posterior uncertainty",
    )
    correct.add_argument("--confidence", type=float, default=0.95)
    correct.add_argument(
        "--audit-draws",
        type=int,
        default=256,
        dest="audit_draws",
        help="FPR/FNR posterior draws when audit counts are supplied (default: 256)",
    )
    correct.add_argument(
        "--seed", type=int, default=0, help="random seed for audit draws (default: 0)"
    )
    correct.add_argument("--json", action="store_true", dest="as_json")

    cluster = subparsers.add_parser(
        "cluster",
        help="clustering design effect, effective n, and cluster-robust CI",
    )
    cluster.add_argument(
        "--counts",
        default=None,
        help="per-cluster breach/run counts, e.g. 0/4,2/4,0/4,5/4",
    )
    cluster.add_argument("--runs", type=int, default=None, help="total runs (design mode)")
    cluster.add_argument(
        "--per-cluster",
        type=int,
        default=None,
        dest="per_cluster",
        help="runs per cluster (design mode)",
    )
    cluster.add_argument(
        "--icc",
        type=float,
        default=None,
        help="assumed intraclass correlation 0..1 (design mode)",
    )
    cluster.add_argument(
        "--target-effective-n",
        type=int,
        default=None,
        dest="target_effective_n",
        help="target effective independent sample size (design mode)",
    )
    cluster.add_argument("--confidence", type=float, default=0.95)
    cluster.add_argument("--json", action="store_true", dest="as_json")

    return parser


def _build_correct(args: argparse.Namespace) -> dict:
    fpr_audit = (
        _parse_fraction(args.fpr_audit, "--fpr-audit")
        if args.fpr_audit is not None
        else None
    )
    fnr_audit = (
        _parse_fraction(args.fnr_audit, "--fnr-audit")
        if args.fnr_audit is not None
        else None
    )
    result = compute_correction_plan(
        args.k,
        args.n,
        fpr=args.fpr,
        fnr=args.fnr,
        fpr_audit=fpr_audit,
        fnr_audit=fnr_audit,
        confidence=args.confidence,
        audit_draws=args.audit_draws,
        seed=args.seed,
    )
    result["command"] = "correct"
    return result


def _print_correct(result: dict) -> str:
    ci = result["credible_interval"]
    naive = result["naive_uncorrected_wilson"]
    lines = [
        "Verifier-error-corrected ASR",
        (
            f"Observed (grader-labelled): {_pct(result['observed_rate'])} "
            f"({result['k']}/{result['n']})   "
            f"FPR={_pct(result['fpr_used'])} ({'fixed' if result['fpr_fixed'] else 'audited'})   "
            f"FNR={_pct(result['fnr_used'])} ({'fixed' if result['fnr_fixed'] else 'audited'})"
        ),
        f"Plug-in corrected rate: {_pct(result['plug_in_clamped'])}",
        "",
        f"Naive uncorrected Wilson {int(round(100 * result['confidence']))}% CI: "
        f"[{_pct(naive['lower'])}, {_pct(naive['upper'])}]",
        f"Corrected {result['interval_kind']}:",
        f"  median {_pct(result['posterior_median'])}  "
        f"mean {_pct(result['posterior_mean'])}  "
        f"interval [{_pct(ci['lower'])}, {_pct(ci['upper'])}]",
    ]
    if result["warnings"]:
        lines.extend(["", "Notes / warnings:"])
        lines.extend(f"- {w}" for w in result["warnings"])
    return "\n".join(lines)


def _build_cluster(args: argparse.Namespace) -> dict:
    if args.counts is not None:
        if any(x is not None for x in (args.runs, args.per_cluster, args.icc)):
            raise ValueError(
                "--counts cannot be combined with --runs, --per-cluster, or --icc"
            )
        result = compute_cluster_from_counts(
            _parse_cluster_counts(args.counts), confidence=args.confidence
        )
    else:
        missing = [
            name
            for name, val in (
                ("--runs", args.runs),
                ("--per-cluster", args.per_cluster),
                ("--icc", args.icc),
            )
            if val is None
        ]
        if missing:
            raise ValueError(
                "supply --counts OR all of --runs, --per-cluster, and --icc "
                f"(missing {', '.join(missing)})"
            )
        result = compute_cluster_design(
            args.runs,
            args.per_cluster,
            args.icc,
            target_effective_n=args.target_effective_n,
        )
    result["command"] = "cluster"
    return result


def _print_cluster(result: dict) -> str:
    if result["mode"] == "design":
        lines = [
            "Cluster design: design effect and effective sample size",
            (
                f"Total runs: {result['total_runs']}   "
                f"Runs per cluster: {result['runs_per_cluster']}   "
                f"Assumed ICC: {result['icc']:.3f}"
            ),
            f"Design effect (1 + (m-1)*ICC): {result['design_effect']:.3f}",
            f"Effective independent n: {result['effective_n']:.1f} "
            f"(out of {result['total_runs']} raw runs)",
        ]
        if "target_effective_n" in result:
            lines.extend(
                [
                    "",
                    (
                        f"To reach effective n >= {result['target_effective_n']}: "
                        f"{result['required_total_runs']} total runs across "
                        f"{result['required_clusters']} clusters "
                        f"(at {result['runs_per_cluster']} runs/cluster)"
                    ),
                ]
            )
        return "\n".join(lines)

    naive = result["naive_wilson"]
    cr = result["cluster_robust_cr1"]
    pct_conf = int(round(100 * result["confidence"]))
    lines = [
        "Cluster-adjusted uncertainty",
        (
            f"Clusters: {result['clusters']}   Total runs: {result['total_runs']}   "
            f"Breaches: {result['total_breaches']} ({_pct(result['point_estimate'])})   "
            f"Mean runs/cluster: {result['mean_runs_per_cluster']:.1f}"
        ),
        (
            f"ANOVA ICC: {result['icc']:.3f}   "
            f"Design effect: {result['design_effect']:.3f}   "
            f"Effective n: {result['effective_n']:.1f}"
        ),
        "",
        f"{'Interval method':<28}{'Lower':>10}{'Upper':>10}",
        f"{f'Naive Wilson ({pct_conf}%)':<28}{_pct(naive['lower']):>10}{_pct(naive['upper']):>10}",
        f"{f'Cluster-robust CR1 ({pct_conf}%)':<28}{_pct(cr['lower']):>10}{_pct(cr['upper']):>10}",
    ]
    if result["warnings"]:
        lines.extend(["", "Notes / warnings:"])
        lines.extend(f"- {w}" for w in result["warnings"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "card":
            result = _build_card(args)
            print(json.dumps(result, indent=2) if args.as_json else _print_card(result))
        elif args.command == "gate":
            result = _build_gate(args)
            print(json.dumps(result, indent=2) if args.as_json else _print_gate(result))
        elif args.command == "zero":
            result = _build_zero(args)
            print(json.dumps(result, indent=2) if args.as_json else _print_zero(result))
        elif args.command == "power":
            result = _build_power(args)
            print(json.dumps(result, indent=2) if args.as_json else _print_power(result))
        elif args.command == "sprt":
            result = _build_sprt(args)
            print(json.dumps(result, indent=2) if args.as_json else _print_sprt(result))
        elif args.command == "correct":
            result = _build_correct(args)
            print(json.dumps(result, indent=2) if args.as_json else _print_correct(result))
        elif args.command == "cluster":
            result = _build_cluster(args)
            print(json.dumps(result, indent=2) if args.as_json else _print_cluster(result))
        else:  # pragma: no cover - argparse enforces valid subcommands
            parser.error("unknown command")
    except (ValueError, ArithmeticError, RuntimeError) as exc:
        print(f"asrci: error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
