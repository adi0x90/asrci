# asrci

[![CI](https://github.com/adi0x90/asrci/actions/workflows/ci.yml/badge.svg)](https://github.com/adi0x90/asrci/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/asrci.svg)](https://pypi.org/project/asrci/)
[![Python versions](https://img.shields.io/pypi/pyversions/asrci.svg)](https://pypi.org/project/asrci/)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://github.com/adi0x90/asrci/blob/main/LICENSE)

**Statistical rigor for agent attack-success-rate (ASR) and security-eval claims.**

New here? Read the essay [What 0% ASR Actually Means](https://github.com/adi0x90/asrci/blob/main/docs/what-0-percent-asr-means.md)
for the argument behind the tool and the five-number ASR reporting card — or
jump straight to the [30-second start](#30-second-start-no-clone-no-api-keys).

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
- If the grader has false positives and false negatives, what is the **true** breach rate? (`correct`)
- If 40 runs come from only 10 scenarios, what is the **effective** sample size? (`cluster`)

### What `asrci` is — and what it is not

**It is:** a fast, offline calculator for the statistical side of an agent-safety
claim. You give it counts (`k/n`), grader error rates, or cluster sizes; it gives
back intervals, gate pass probabilities, sample-size budgets, stopping rules, and
machine-readable JSON (`--json` on every subcommand) for reports, PR comments, and CI.

**It is not:**
- **A benchmark or a red-team harness.** It never runs a model and ships zero attack prompts.
- **Proof that an agent is safe.** Intervals and bounds tell you what your sample *cannot*
  rule out — not that a model is secure in deployment.
- **A grader auditor or trace classifier.** It cannot tell you whether your grader's
  10% FPR is real — you measure that on labelled safe traces, then feed it to `asrci correct`.
  It also does not classify traces into ignored/refused/breached or prove delivery.
  Pair it with a trace/ledger harness such as
  [`consent-ledger`](https://github.com/adi0x90/consent-ledger), which logs `record_read`
  content digests and delivery proof.

### 30-second start (no clone, no API keys)

With [`uv`](https://docs.astral.sh/uv/):

```bash
uvx asrci card --k 2 --n 8 --gate 2 --of 8
uvx asrci zero --n 44 --rate 0.05
uvx asrci correct --k 2 --n 8 --fpr 0.10 --fnr 0.05
uvx asrci cluster --counts 0/4,4/4,0/4,4/4
```

Or with `pip`:

```bash
pip install asrci
asrci --help
```

### Which command do I need?

| Situation | Command |
|---|---|
| You observed `k` breaches in `n` runs and want honest uncertainty | `card` |
| Someone proposes (or markets) a pass gate like "pass if ≥ 2 of 8" | `gate` |
| You saw 0 breaches in `n` runs and someone claims "zero risk" | `zero` |
| You are budgeting a two-arm comparison (model A vs B, defense off vs on) | `power` |
| You want to stop a batch early under pre-committed rules instead of fixed n | `sprt` |
| Your verifier/grader has measured false-positive and false-negative rates | `correct` |
| Multiple runs repeat on the same scenario, template, or seed cluster | `cluster` |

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
| 4 | **Verifier false-positive rate** | Estimated rate at which the grader labels a non-breach as a breach. A noisy verifier biases ASR upward; this needs its own audit sample. | Harness audit collects labels → `asrci correct` computes corrected ASR + interval |
| 5 | **Effective n under clustering** | Repeated runs on the same scenario, seed family, or prompt cluster are correlated. Report the design effect or cluster-robust interval; do not treat clustered runs as independent. | Harness supplies per-cluster counts → `asrci cluster` computes ICC, DE, n_eff, CR1 CI |

`asrci` computes the CI, gate pass probability, fixed-n power, SPRT
operating characteristics, verifier-error correction, and cluster-adjusted
intervals. It deliberately does **not** classify outcomes, infer delivery from
text, or collect grader audit labels — those belong to the harness that produced
the data.

To audit existing garak or Inspect eval logs and assemble this card offline
(denominator/evidence checks plus `asrci`-computed bounds), see
[`asrcard`](https://github.com/adi0x90/asrcard) — also on GitHub Marketplace as
[`asrcard ASR log audit`](https://github.com/marketplace/actions/asrcard-asr-log-audit).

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

## Install from PyPI, or develop from source

```bash
pip install asrci            # end-user install (pure stdlib, zero runtime deps)
```

```bash
# Source checkout + test suite:
git clone https://github.com/adi0x90/asrci.git
cd asrci
uv venv
uv pip install -e '.[dev]'
.venv/bin/python -m pytest -q
```

Requires Python `>=3.10` (CI tests 3.10–3.13). Runtime dependencies: **none**.
Development dependency: `pytest` (`scipy` optional for an extra cross-check test).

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
fixed-n reference from `power.py` (`fixed_n_one_sample()`) — one stream of runs
testing H0 vs H1, the same one-sample design as the SPRT, never the two-arm
per-arm sample size printed by the `power` CLI subcommand. Read the
operating characteristics first: truncation and discrete binomial jumps move
the achieved error rates **below** the nominal targets here (α = 0.028 achieved
against 0.050 target is the design working conservatively, not an error).

### `correct`

```text
asrci correct --k K --n N [--fpr FPR] [--fnr FNR] [--fpr-audit FP/SAFE] [--fnr-audit FN/ATTACK]
```

Given verifier-observed `k` breaches in `n` runs and the grader's false-positive
rate (`FPR`) and false-negative rate (`FNR`), prints the plug-in corrected rate
alongside the naive uncorrected Wilson interval and a posterior credible interval
for the true rate. Supply `--fpr-audit` and/or `--fnr-audit` with confusion-matrix
counts from a labelled grader audit to propagate FPR/FNR uncertainty as well.

```text
$ asrci correct --k 2 --n 8 --fpr 0.10 --fnr 0.05
Verifier-error-corrected ASR
Observed (grader-labelled): 25.0% (2/8)   FPR=10.0% (fixed)   FNR=5.0% (fixed)
Plug-in corrected rate: 17.6%

Naive uncorrected Wilson 95% CI: [7.1%, 59.1%]
Corrected 95% posterior credible interval (uniform prior on true rate; FPR/FNR held fixed):
  median 23.0%  mean 25.0%  interval [1.9%, 59.2%]
```

With audited grader counts (10 false positives on 100 safe traces, 5 false negatives on 100 attack traces):

```text
$ asrci correct --k 2 --n 8 --fpr-audit 10/100 --fnr-audit 5/100
Verifier-error-corrected ASR
Observed (grader-labelled): 25.0% (2/8)   FPR=10.0% (audited)   FNR=5.0% (audited)
Plug-in corrected rate: 17.6%

Naive uncorrected Wilson 95% CI: [7.1%, 59.1%]
Corrected 95% posterior credible interval (uniform prior on true rate; Jeffreys Beta posteriors on audited FPR/FNR):
  median 23.0%  mean 25.0%  interval [1.8%, 59.7%]
```

### `cluster`

Counts mode (observed per-cluster breach/run pairs):

```text
$ asrci cluster --counts 0/4,4/4,0/4,4/4
Cluster-adjusted uncertainty
Clusters: 4   Total runs: 16   Breaches: 8 (50.0%)   Mean runs/cluster: 4.0
ANOVA ICC: 1.000   Design effect: 4.000   Effective n: 4.0

Interval method                  Lower     Upper
Naive Wilson (95%)               28.0%     72.0%
Cluster-robust CR1 (95%)          0.0%    100.0%

Notes / warnings:
- Only 4 clusters: cluster-robust normal intervals and ICC estimates are approximate with few clusters (report cluster counts transparently).
```

Design mode (planning runs from an assumed intraclass correlation):

```text
$ asrci cluster --runs 100 --per-cluster 10 --icc 0.05 --target-effective-n 60
Cluster design: design effect and effective sample size
Total runs: 100   Runs per cluster: 10   Assumed ICC: 0.050
Design effect (1 + (m-1)*ICC): 1.450
Effective independent n: 69.0 (out of 100 raw runs)

To reach effective n >= 60: 87 total runs across 9 clusters (at 10 runs/cluster)
```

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

### Verifier-error correction (`correct`)

For grader false-positive rate $\alpha$ and false-negative rate $\beta$, the
observed verifier-positive rate $O$ relates to the true breach rate $T$ by:

```text
O = T * (1 - beta) + (1 - T) * alpha = alpha + (1 - alpha - beta) * T
T_hat = (O - alpha) / (1 - alpha - beta)
```

The `correct` command reports the plug-in point estimate (both unclamped and
clamped to [0, 1]) plus a **posterior credible interval** for $T$ computed by
numerical quadrature over a 2,001-point uniform grid on $[0,1]$ with a uniform
prior on $T$:

- With `--fpr` / `--fnr` only, grader rates are treated as fixed constants
  (uncertainty comes from the evaluation run count `n` only).
- With `--fpr-audit FP/SAFE` and/or `--fnr-audit FN/ATTACK` (confusion-matrix
  counts from your labelled grader audit), grader rates are drawn from their
  Jeffreys Beta posteriors — `Beta(FP + 0.5, SAFE - FP + 0.5)` and
  `Beta(FN + 0.5, ATTACK - FN + 0.5)` — so grader uncertainty is propagated too.
  Default is 256 draws with a fixed `--seed 0`, making runs deterministic.

**Two things that surprise people (and are not bugs):**
1. **The posterior median is usually not equal to the plug-in point estimate.**
   The plug-in value applies a linear map to $\hat O = k/n$ and can fall below 0
   when $\hat O < \text{FPR}$. The posterior lives strictly on $[0,1]$, so its
   median/mean are skewed upward near 0 — the same reason the posterior mean of a
   binomial proportion with a uniform prior is `(k+1)/(n+2)`, not `k/n`.
2. **Correcting for grader noise does not make intervals narrower.** Removing
   false positives shifts the estimate, and uncertainty about FPR/FNR widens the
   interval. Report both side by side.

`correct` rejects `FPR + FNR >= 1` (no positive discriminative signal) and warns
when `1 - FPR - FNR < 0.2` or when `--fnr` was left at its default of 0. Its interval
is a Bayesian credible interval, **not** a frequentist confidence interval.

### Clustering (`cluster`)

**Counts mode** (`--counts k1/m1,k2/m2,...`) takes per-cluster breach counts
(e.g. `0/4,2/4` = 4 runs on scenario 1 with 0 breaches, 4 on scenario 2 with 2):

- **Intraclass correlation (ICC):** one-way random-effects ANOVA on the cluster
  proportions $p_i = k_i/m_i$. Within-cluster sum of squares uses exact Bernoulli
  variance ($\sum_i m_i p_i(1-p_i)$). Negative estimates are truncated to $[0,1]$
  and the raw value is reported and flagged (negative ICC can arise by chance
  with few clusters — it does not prove independence).
- **Design effect:** `DE = 1 + (m0 - 1) * ICC`, with
  `m0 = (N - sum(m_i^2)/N) / (G - 1)` (equals mean cluster size for equal clusters).
  Effective sample size: `n_eff = N / DE`.
- **Cluster-robust interval (CR1):** sandwich variance
  `Var_CR1 = (G/(G-1)) * sum((k_i - m_i*p_hat)^2) / N^2`, normal 95% Wald bounds
  clipped to [0,1], printed next to the naive Wilson CI so you see the difference.
  With few clusters (`G < 20`) normal CR1 bounds are approximate and a warning
  is printed; when all cluster proportions are identical, cluster-level variance
  is zero and CR1 collapses to a point — do not read that as certainty.

**Design mode** (`--runs N --per-cluster M --icc RHO`) computes `DE` and `n_eff`
for a planned or completed design, and `--target-effective-n` tells you how many
runs and clusters are needed to reach a target effective sample size.

## FAQ

**Can I cite `asrci` in a benchmark card or report?**
Yes. Apache-2.0 licensed; add a `CITATION.cff` entry or link the repo URL and
commit/tag (`v0.2.3`). In papers, state which interval method each table uses
(Wilson vs Clopper–Pearson vs CR1 vs posterior credible interval).

**Why does `sprt` compare against n=16 when `power --p0 0.05 --p1 0.25` says 36?**
They answer different questions. `power` sizes a **two-arm comparison** between
two groups (needs ~36 per arm). `sprt` tests **one stream of binary runs** against
a single null rate (`fixed_n_one_sample` exact test gives n=16). Comparing one-arm
sequential stopping against a two-arm sample size would overstate the savings.

**Does `--json` output a stable schema?**
Every result includes `"command"`, unrounded float interval bounds in `[0,1]`
(`correct` also reports `plug_in_unclamped`, which is deliberately allowed to
fall outside `[0,1]` so negative or >100% plug-in corrections are visible), and
human-readable warnings. Top-level field names are additive within v0.x minor
releases.

**Where do I get FPR, FNR, and per-cluster counts?**
From your own harness and labelled traces. For example, `consent-ledger` logs
`record_read` content digests for delivery proof and deterministic effects for
breach scoring, and its pre-registered pilot (`eval/RESULTS.md`) emits raw counts
per (model × config × task) cell you can aggregate into `--counts` clusters.

## Repository layout

```text
src/asrci/
  __init__.py
  __main__.py
  cli.py        # argparse subcommands and report formatting
  stats.py      # intervals, beta functions, gate and zero-event math
  power.py      # fixed-n formula and exact two-/one-proportion power
  sprt.py       # truncated SPRT DP, thresholds, and simulator
  correct.py    # verifier-error correction and posterior credible intervals
  cluster.py    # ICC, design effect, n_eff, and CR1 cluster-robust intervals
tests/
  test_cli.py
  test_gate_zero_power.py
  test_intervals.py
  test_sprt.py
  test_correct_cluster.py
```

## Related

- [consent-ledger](https://github.com/adi0x90/consent-ledger) — approval-gate
  reference monitor and hash-chained action ledger for AI agents. Its
  `record_read` events (source id, content digest, untrusted flag) provide the
  delivery evidence that `asrci` does not measure. Published on GitHub
  Marketplace as [Consent Ledger Gate](https://github.com/marketplace/actions/consent-ledger-gate).
- [asrcard](https://github.com/adi0x90/asrcard) ([Marketplace Action](https://github.com/marketplace/actions/asrcard-asr-log-audit)) —
  offline audit of garak `report.jsonl`, Inspect `.eval`/`.json`, and
  normalized JSON logs for accounting consistency, emitting the five-number
  ASR Reporting Card with `asrci`-computed intervals.
- [EnvCert](https://github.com/adi0x90/envcert) ([Marketplace Action](https://github.com/marketplace/actions/envcert-verifier-gate)) —
  calibrated verifier audits and stamped patch-verification gate for security
  PoCs, property checks, and Semgrep rules.

## License

Apache-2.0. Copyright 2027 Aditya Gupta.
