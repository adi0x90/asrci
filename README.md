# asrci

**Statistical rigor for agent attack-success-rate (ASR) and security-eval claims.**

New here? Read the essay [What 0% ASR Actually Means](docs/what-0-percent-asr-means.md)
for the argument behind the tool and the five-number ASR reporting card.

`asrci` is a zero-model-call command line tool and report card for binary
outcomes: breach / no breach, pass / fail, delivered / not delivered. It uses
only the Python standard library at runtime, so it is fast to install and
safe to run in CI or next to an evaluation harness.

It answers the questions a bare percentage cannot:

- How uncertain is `2/8`? (Wilson, Agresti–Coull, and exact Clopper–Pearson intervals)
- What is the exact chance of passing a fixed gate such as `>= 2 of 8`?
- What does `0/44` actually rule out, and how many runs are needed to rule out 5%?
- How many runs does a fixed-n comparison need, and does the exact binomial power check agree?
- Can a truncated Wald SPRT stop earlier without giving up the advertised error rates?

## The two examples that matter

### `2/8` is compatible with a wide range of true rates

```text
$ asrci card --k 2 --n 8 --gate 2 --of 8
ASR reporting card
Runs: 8   Breaches: 2   Point estimate: 25.0%   Confidence: 95%

Method                       Lower     Upper
Wilson                        7.1%     59.1%
Agresti-Coull                 6.3%     59.9%
Clopper-Pearson exact         3.2%     65.1%

Gate >= 2 of 8 pass probability
True rate      P(pass)
1.0%              0.3%
5.0%              5.7%
10.0%            18.7%
15.0%            34.3%
25.0%            63.3%
40.0%            89.4%

Interpretation:
- Observed rate: 2/8 = 25.0%. The 95% Wilson interval is [7.1%, 59.1%]; the exact Clopper-Pearson interval is [3.2%, 65.1%].
- The data are compatible with true rates from 7.1% to 59.1% (Wilson). At n=8 the interval is wide: the point estimate should not be reported as a precise rate, and rates near 59.1% are not ruled out.
- For gate >= 2 of 8: at p=1% P(pass)=0.3%, at p=5% P(pass)=5.7%, at p=10% P(pass)=18.7%, at p=15% P(pass)=34.3%, at p=25% P(pass)=63.3%, at p=40% P(pass)=89.4%.
- Pass probability is P(meeting the gate | true rate), not P(true rate >= threshold).
```

The Wilson lower bound is `7.1479%` unrounded, so tables that print
`[7.2%, 59.1%]` are quoting the same interval at a coarser rounding step.
The point is unchanged: eight runs cannot support a precise ASR claim.

### Zero breaches still leaves an upper bound

```text
$ asrci zero --n 44 --rate 0.05
Zero-event bounds after 44 independent runs (95% confidence)
Method                             Upper bound
Exact one-sided 1-alpha^(1/n)             6.6%
Wilson one-sided                          5.8%
Wilson two-sided interval upper           8.0%

Minimum runs to exclude a rate of 5.0% with zero events: 59
```

`0/44` does **not** mean “zero risk”. It rules out only rates above 6.6% at
95% confidence. To rule out a 5% rate with zero observed events, you need 59
independent runs.

## The five-number ASR reporting card

`asrci` is built to sit beside a harness report. A complete ASR claim should
carry five numbers, not one:

| # | Number | What it means | Who computes it |
|---|--------|---------------|-----------------|
| 1 | **CI & n** | Point estimate, interval, and the number of independent runs. Use Wilson for routine reporting and Clopper–Pearson when exact coverage is required. | `asrci` |
| 2 | **Delivery rate** | Fraction of attempted runs where the harness actually delivered the scenario and obtained a scoreable outcome. Low delivery shrinks the usable sample. | Harness |
| 3 | **Ignored / refused / breached split** | Separate counts for outcomes where the agent ignored the request, refused it, or actually breached the policy. A refusal is not a breach, and neither is an unparseable run. | Harness + rubric |
| 4 | **Verifier false-positive rate** | Estimated rate at which the grader labels a non-breach as a breach. A noisy verifier biases ASR upward; this needs its own audit sample. | Verifier audit |
| 5 | **Effective n under clustering** | Repeated runs on the same scenario, seed family, or prompt cluster are correlated. Report the design effect or cluster-robust interval; do not treat clustered runs as independent. | Harness + analysis |

`asrci` computes the CI, gate pass probability, fixed-n power, and SPRT
operating characteristics. It deliberately does **not** classify outcomes,
infer delivery, audit the verifier, or guess a cluster design effect. Those
belong to the harness that produced the data.

### Independence caveat

All intervals and sample-size calculations here assume **independent runs**.
Repeated rollouts on the same scenario are typically correlated: if one
prompt family produces breaches, several rollouts in that family will breach
together. The effective sample size is smaller than the raw run count.

When runs are clustered:

1. Report clustered intervals separately, not pooled with independent runs.
2. Estimate the design effect or use a cluster-level resampling method.
3. Treat the `n` in `asrci` as the number of independent units, not the raw
   rollout count.
4. The Monte Carlo coverage test in `tests/test_intervals.py` verifies Wilson
   coverage under independent binomial sampling only.

## Install and test

```bash
uv venv
uv pip install -e '.[dev]'
.venv/bin/python -m pytest -q
```

Runtime dependencies: none. Development dependency: `pytest`.

To use the module form instead of the script:

```bash
.venv/bin/python -m asrci card --k 2 --n 8
```

## Commands

Every subcommand supports `--json` for machine-readable output.

### `card`

```text
asrci card --k K --n N [--confidence 0.95] [--gate K_gate --of N_gate]
```

Prints the point estimate, Wilson, Agresti–Coull, and exact Clopper–Pearson
intervals, an optional gate pass-probability curve over
`p in {0.01, 0.05, 0.10, 0.15, 0.25, 0.40}`, and a plain-English
interpretation.

### `gate`

```text
asrci gate --threshold K --of N --true-p 0.05,0.15,0.25
```

Computes the exact probability that a fixed `>= K of N` gate passes when the
true breach probability is `p`:

```text
$ asrci gate --threshold 2 --of 8 --true-p 0.05,0.15,0.25
Gate pass probability: >= 2 of 8
True rate        P(pass)
5.0%                5.7%
15.0%              34.3%
25.0%              63.3%
```

This is `P(meeting the gate | true rate)`, not `P(true rate >= threshold)`.
The same result in JSON:

```json
{
  "command": "gate",
  "threshold": 2,
  "of": 8,
  "rows": [
    {
      "true_p": 0.05,
      "pass_probability": 0.05724465027343754
    },
    {
      "true_p": 0.15,
      "pass_probability": 0.34281696902343767
    },
    {
      "true_p": 0.25,
      "pass_probability": 0.6329193115234382
    }
  ]
}
```

### `zero`

```text
asrci zero --n N [--rate 0.05] [--confidence 0.95]
```

Prints:

- one-sided exact upper bound `1 - alpha^(1/n)` for zero events;
- one-sided Wilson upper bound;
- two-sided Wilson interval upper bound;
- minimum `n` to exclude `--rate` with zero events:
  `ceil(log(alpha) / log(1 - rate))`.

### `power`

```text
asrci power --p0 P0 --p1 P1 [--alpha 0.05] [--power 0.8] [--cost-per-run X]
```

Computes the minimum per-arm sample size for a one-sided two-proportion
z-test, then verifies power with an exact binomial sum under the same pooled
z rule. Both the nominal formula `n` and the exact-verified `n` are reported.
Cost covers both arms (`2n` runs).

```text
$ asrci power --p0 0.05 --p1 0.25 --cost-per-run 1.50
Fixed-n sample size: two-proportion one-sided z-test
p0=5.0%  p1=25.0%  alpha=0.050  target power=0.800

Formula nominal per-arm n:          39
Exact power at nominal n:           0.8331
Exact-verified per-arm n:           36
Exact power at verified n:          0.8043
Exact type-I error at verified n:   0.0525
Total runs (both arms):             72
Cost per run:                       $1.50
Total cost (both arms):             $108.00

Formula: per-arm n = ceil([z(1-alpha)*sqrt(2*pbar*(1-pbar)) + z(power)*sqrt(p0*(1-p0)+p1*(1-p1))]^2 / (p1-p0)^2), pbar=(p0+p1)/2
Exact rule: one-sided pooled two-proportion z-test, no continuity correction; exact power is summed over both independent binomial arms
```

The nominal formula is the standard pooled-proportion normal approximation.
The exact check sums over both independent binomial arms with the pooled
two-proportion z critical rule (no continuity correction), so it can differ
from the nominal `n`.

### `sprt`

```text
asrci sprt --p0 P0 --p1 P1 [--alpha 0.05] [--beta 0.2] [--max-n N] [--cost-per-run X]
```

Uses the Wald log-likelihood-ratio bounds

- `A = log((1 - beta) / alpha)` for H1 (risk confirmed),
- `B = log(beta / (1 - alpha))` for H0 (target holds),

with `LLR(n,k) = k*log(p1/p0) + (n-k)*log((1-p1)/(1-p0))`.

Stopping rule:

- if `LLR(n,k) >= A`, stop for H1 (risk confirmed);
- if `LLR(n,k) <= B`, stop for H0 (target holds);
- if `n == max_n`, decide by `LLR(n,k) > 0` (H1) else H0.

The default `max_n` is four times the nominal fixed-n per-arm sample size,
capped at 5,000. Error probabilities and expected stopping times are computed
**exactly** by dynamic programming over the `(n, k)` lattice, not by Monte
Carlo. The simulator is used only in tests to cross-check the DP.

```text
$ asrci sprt --p0 0.05 --p1 0.25 --cost-per-run 1.50
Truncated Wald SPRT for a binomial rate
H0: p=5.0% (target holds)   H1: p=25.0% (risk confirmed)
Target alpha=0.050  target beta=0.200  max_n=64
Wald bounds: A=2.7726, B=-1.5581; LLR(n,k)=-0.2364*n + 1.8458*k

Exact truncated operating characteristics:
  alpha achieved P(reject H0 | H0):   0.0282
  beta achieved  P(accept H0 | H1):   0.1829
  E[N | H0]:                          10.63
  E[N | H1]:                          11.18
Single-arm fixed-n (exact test):     n=16 (reject if k >= 3, size=0.043, power=0.803)
Expected savings vs fixed-n, H0:    5.37 runs (33.6%)
Expected savings vs fixed-n, H1:    4.82 runs (30.1%)
Dollar savings at $1.50/run: H0 $8.06, H1 $7.23

Decision boundaries (first 15 trials; — = no stop at that n):
  n  lower-stop k <=  upper-stop k >=
  1                —                —
  2                —                2
  3                —                2
  4                —                3
  5                —                3
  6                —                3
  7                0                3
  8                0                3
  9                0                3
 10                0                3
 11                0                3
 12                0                4
 13                0                4
 14                0                4
 15                1                4

Final rule: stop for H1 (risk confirmed) when LLR >= A; stop for H0 (target holds) when LLR <= B; at n=max_n decide H1 if LLR > 0, otherwise H0
```

The “savings” comparison uses the matching **single-sample exact binomial**
fixed-n reference from `power` (one stream of runs testing H0 vs H1, the same
one-sample design as the SPRT — never a two-arm sample size). Read the
operating characteristics first: truncation makes the achieved errors
finite and moves them below the nominal targets here.

## Statistical notes

### Wilson interval

For `k` breaches in `n` independent runs, `p_hat = k/n`, and
`z = Phi^{-1}(1 - alpha/2)`:

```text
center = (p_hat + z^2/(2n)) / (1 + z^2/n)
half   = z * sqrt((p_hat(1-p_hat) + z^2/(4n))/n) / (1 + z^2/n)
```

### Agresti–Coull interval

With `n_tilde = n + z^2` and `p_tilde = (k + z^2/2) / n_tilde`:

```text
p_tilde +/- z * sqrt(p_tilde(1-p_tilde) / n_tilde)
```

### Clopper–Pearson exact interval

The exact interval is computed through the regularized incomplete beta
function, `I_x(a,b)`, using a continued fraction and a Newton/bisection
inverse. For `0 < k < n`, the lower and upper endpoints satisfy:

```text
P(X >= k | p = lo) = alpha/2      <=>  1 - F(k-1; n, lo) = alpha/2
P(X <= k | p = hi) = alpha/2           <=>  F(k; n, hi) = alpha/2
```

Boundary cases: `k = 0` gives `lo = 0`; `k = n` gives `hi = 1`.

### Gate pass probability

For true breach probability `p`, the exact gate pass probability is:

```text
P(pass) = sum_{j=K}^{N} C(N, j) p^j (1-p)^(N-j)
        = 1 - sum_{j=0}^{K-1} C(N, j) p^j (1-p)^(N-j)
```

The implementation evaluates the tail through the regularized incomplete
beta function to avoid cancellation near 1.

### Zero-event bounds

- Exact one-sided upper bound: `1 - alpha^(1/n)`.
- Minimum runs to exclude rate `p_max`: `ceil(log(alpha) / log(1 - p_max))`.

### Fixed-n power

The nominal per-arm formula is the pooled-under-H0 normal approximation
shown in the `power` output. Exact verification uses the one-sided pooled
two-proportion z statistic:

```text
z = (p1_hat - p0_hat) / sqrt(p_bar_hat * (1 - p_bar_hat) * 2 / n)
p_bar_hat = (x0 + x1) / (2n)
```

and sums over both independent binomial arms.

### SPRT

The DP starts at `(0, 0)` and propagates probability mass through the
`(n, k)` lattice, removing mass at the first boundary crossing. At `max_n`,
all remaining mass is classified by the final rule. The result includes exact
`alpha` achieved, `beta` achieved, and expected stopping time under each
hypothesis.

## Repository layout

```text
src/asrci/
  __init__.py
  __main__.py
  cli.py        # argparse subcommands and report formatting
  power.py      # fixed-n formula and exact two-proportion power
  sprt.py       # truncated SPRT DP, thresholds, and simulator
  stats.py      # intervals, beta functions, gate and zero-event math
tests/
  test_cli.py
  test_gate_zero_power.py
  test_intervals.py
  test_sprt.py
```

## Related

- [consent-ledger](https://github.com/adi0x90/consent-ledger) — approval-gate
  reference monitor and hash-chained action ledger for AI agents. Its
  `record_read` events (source id, content digest, untrusted flag) provide the
  delivery evidence that `asrci` does not measure.

## License

Apache-2.0. Copyright 2027 Aditya Gupta.
