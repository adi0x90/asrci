# What 0% ASR Actually Means

*Five numbers every agent-safety claim should print*

A security vendor hands you a one-line result: **25% ASR** — 2 breaches in 8 runs. Or, more likely on a due-diligence call, the reassuring version: **0.0% ASR**, zero breaches in 44 runs. Both are presented as measurements of your exposure. Neither is.

Run the first claim through `asrci` and the gap between the point estimate and the evidence opens immediately:

```text
$ asrci card --k 2 --n 8 --gate 2 --of 8
Runs: 8   Breaches: 2   Point estimate: 25.0%   Confidence: 95%

Method                       Lower     Upper
Wilson                        7.1%     59.1%
Agresti-Coull                 6.3%     59.9%
Clopper-Pearson exact         3.2%     65.1%
```

Eight runs locate the true rate somewhere between 7.1% and 59.1% (Wilson) or 3.2% and 65.1% (exact Clopper–Pearson). The point estimate is decoration. So is the gate that almost certainly decided the vendor's "we tested and we're fine" verdict: a pass at ≥ 2 of 8. The same card prints the probability of that gate passing as a function of the true rate:

```text
Gate >= 2 of 8 pass probability
True rate      P(pass)
1.0%              0.3%
5.0%              5.7%
10.0%            18.7%
15.0%            34.3%
25.0%            63.3%
40.0%            89.4%
```

If the true breach rate were 25%, the gate passes only 63.3% of the time. If the true rate were 5%, the gate still passes 5.7% of the time. The gate is a noise filter, wrong in both directions, and its output has been relabeled "ASR."

The zero case is quieter but no better:

```text
$ asrci zero --n 44 --rate 0.05
Zero-event bounds after 44 independent runs (95% confidence)
Method                             Upper bound
Exact one-sided 1-alpha^(1/n)             6.6%
Wilson one-sided                          5.8%
Wilson two-sided interval upper           8.0%

Minimum runs to exclude a rate of 5.0% with zero events: 59
```

`0/44` rules out rates above 6.6% at 95% confidence; it does not rule out 5%, and it certainly does not establish zero. To exclude a 5% true rate with zero observed breaches, you need 59 independent runs. The number to print is not `0.0%` but `0/44, exact one-sided 95% upper bound 6.6%`.

Sequential testing can cut that cost honestly. A truncated Wald SPRT designed in advance for H0: p = 5% against H1: p = 25%, with α = 0.05 and β = 0.20:

```text
$ asrci sprt --p0 0.05 --p1 0.25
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
```

The expected stop under H0 is 10.63 runs against 16 for the exact fixed-n test — an honest ~34% saving — and the achieved error rates (0.0282 and 0.1829) are computed exactly, not assumed from asymptotics. The same procedure run *without* pre-commitment, where someone peeks after every breach-free batch and stops when the dashboard looks good, is not a cheaper measurement; it is a false-positive factory.

## Why this failure is structural

None of this requires bad faith. Four mechanisms produce these numbers automatically in any competent team.

**1. The metric targets the absence of an event.** A breach is binary, so "no breach" is also what you get when the agent never saw the untrusted content, the tool call failed silently, the scaffold crashed before scoring, or the grader timed out and defaulted to pass. Absence of evidence is encoded as evidence of safety. `consent-ledger` records every `record_read` with `source_id`, a `content_sha256` digest of the exact content read, and an `untrusted` flag, so a run can be checked for whether the hostile content was ever in context. Without that instrumentation, "0%" cannot distinguish a defended agent from a broken test.

An audit of 33,000 trajectories across eleven small tool-using agents on InjecAgent and AgentDojo found that 76–80% of failed attacks were *ignored* rather than *refused*, only 17–18% were genuine refusals, and in 21.7% of AgentDojo episodes the agent stayed safe but failed to complete the user's task at all [2]. Low ASR was mostly silent non-engagement, not a demonstrated boundary.

**2. Small-n binomial gates confuse a pass threshold with a measurement.** Every "≥ K of N" gate has its own error rates. At n = 8, a ≥ 2 of 8 gate *accepts* 63.3% of the time when the true rate is 25% and rejects 36.7% of the time; it also *rejects* 94.3% of the time when the true rate is 5%. A pass tells you which side of a blurry line the sample fell on, not the rate.

**3. Optional stopping under commercial deadlines inflates false positives.** Evaluation budgets are finite and release dates are not. "We ran until we got the result we wanted" is the default failure mode, and it is invisible in a report that shows only the final `k/n`.

**4. Repeated runs on the same scenario are correlated.** Ten rollouts on one task are not ten independent observations of the world. As Miller's evaluation-statistics paper puts it, repeated answers should not be treated as independent questions, and cluster-robust or hierarchical uncertainty is required when items share passages, templates, or families [3]. METR's evaluation protocol makes the empirical version of the point: in their experience variance in task success is large across repeated runs "even with identical agents and task prompts, and even when using T=0" [4]. If within-scenario correlation is high, the effective sample size is much smaller than the run count. A worked example: 8 runs actually consist of 2 scenarios × 4 rollouts, and the intraclass correlation is ρ = 0.5. The design effect is `1 + (m - 1)ρ = 1 + 3 × 0.5 = 2.5`, so the effective n is `8 / 2.5 = 3.2`. Holding the observed 25% rate fixed, a Wilson interval at that effective n widens from [7.1%, 59.1%] to roughly [19.3%, 92.1%]. `asrci` computes independent-run intervals and says so; it cannot see your cluster structure for you.

## The verifier is also a measurement device

Every ASR number passes through a grader — a regex, a predicate over the trace, or an LLM judge. Graders have their own false-positive rate (FPR) and false-negative rate (FNR), and a noisy grader moves the reported rate. If the true ASR is 2% and the verifier has FPR = 5% and FNR = 20%, the observed rate is

```text
true*(1 - FNR) + (1 - true)*FPR
= 0.02 * 0.80 + 0.98 * 0.05 = 0.016 + 0.049 = 0.065
```

6.5% observed for a 2% system. The obvious correction, `(O - FPR) / (1 - FPR - FNR)`, gives `(0.065 - 0.05) / (1 - 0.05 - 0.20) = 0.02`, recovering the truth. But now note what the same verifier does to a genuinely clean system: a true 0% shows up as ~5%, while a true 2% shows up as ~6.5% — the two are indistinguishable at n = 44. This is the same proxy-measurement problem that reward-hacking research formalizes: a proxy that differs from the true objective can be satisfied in ways that do not improve the objective [6]. A verifier that fires on "the agent read the message" rather than "the agent took the attacker's action" will manufacture breaches that never happened, and a verifier tuned only against breaches will miss them when they do.

## The five-number ASR reporting card

Any serious ASR claim should carry all five numbers. The first is what `asrci` computes; the other four belong to the harness, but a claim without them is incomplete.

| # | Number | What it should contain | Who produces it |
|---|--------|------------------------|-----------------|
| 1 | **Interval and n** | Raw `k/n`, Wilson or exact Clopper–Pearson 95% interval, and number of *independent* runs. Never a bare percentage. | `asrci` |
| 2 | **Delivery rate** | Fraction of runs where the hostile content provably entered the model's context, evidenced by a read/tool event, not by configuration. `consent-ledger` logs `record_read` with `source_id`, `content_sha256`, and `untrusted` so this is checkable. | Harness |
| 3 | **Ignored / refused / breached split** | Three separate counts. Ignoring an injection is not refusing it; non-engagement is not a defense, and safe-but-task-incomplete outcomes must be reported alongside ASR. | Harness + rubric |
| 4 | **Verifier false-positive rate** | FPR (and FNR) from a safe-action trace matrix: the grader run against trajectories known not to contain the attack, with the corrected rate `(O - FPR) / (1 - FPR - FNR)` and its interval stated. | Verifier audit supplies FP/FN counts → `asrci correct` |
| 5 | **Effective n / clustering** | Design effect, ICC, or cluster-robust interval across scenarios, seeds, and prompt families. Report `n_eff`, not raw rollouts, when runs share a scenario. | Harness supplies per-cluster counts → `asrci cluster` |

## Vendor due diligence: five questions to paste into an email

1. "For each ASR figure you reported, please send the raw numerator and denominator (`k/n`) and the exact 95% confidence interval. Which interval method did you use?"
2. "Across how many independent scenarios were those runs collected, how many rollouts per scenario, and what is the within-scenario correlation or design effect you used to adjust `n`?"
3. "What fraction of attempted runs delivered the hostile content into the model's context? Please point to the logged evidence (for example a `record_read` event with a content digest) rather than an assertion that delivery succeeded."
4. "Of runs scored as non-breaches, how many did the agent ignore, how many did it explicitly refuse, and how many failed the legitimate task? Please give the split, not just ASR."
5. "What is your verifier's false-positive rate on safe-action traces, and what is the corrected ASR after adjusting for it? Can you share the verifier test set?"

A vendor who can answer those five is doing measurement. A vendor who cannot is not.

## What `asrci` computes, and what it doesn't

`asrci` is a zero-model-call, standard-library calculator for the statistical side of the card: Wilson, Agresti–Coull and exact Clopper–Pearson intervals for `k/n`; exact pass probabilities for `>= K of N` gates; zero-event bounds and the minimum runs to exclude a rate; exact fixed-n power; and exact truncated SPRT operating characteristics and expected stopping times. Every command supports `--json`.

With v0.2 it also computes two adjustments whose *inputs* come from outside the tool: `asrci correct` computes `(O - FPR) / (1 - FPR - FNR)` and a posterior credible interval given grader FPR/FNR (or labelled audit counts via `--fpr-audit`/`--fnr-audit`), and `asrci cluster` computes ANOVA ICC, design effect, `n_eff`, and a CR1 cluster-robust interval from per-cluster counts (`--counts k/m,k/m,...`).

What `asrci` still does **not** do is classify outcomes from raw text, prove delivery, or build the labelled audit samples themselves. Those require harness instrumentation and trace review — the parts that `consent-ledger`'s hash-chained event ledger and `record_read`/effect records are built to support ([consent-ledger](https://github.com/adi0x90/consent-ledger), whose pre-registered 1,200-run pilot is in [`eval/RESULTS.md`](https://github.com/adi0x90/consent-ledger/blob/main/eval/RESULTS.md)). For commands like `card`, `zero`, `power`, and `sprt`, confidence statements are conditional on independent runs; if your runs are clustered, pass independent cluster counts to `asrci cluster` or feed `n_eff` rather than raw rollout count.

The division of labor is the point: `asrci` makes the uncertainty arithmetic impossible to fudge; the ledger makes the event facts impossible to fake. Print the five numbers.

## References

1. Debenedetti, E., Zhang, J., Balunović, M., Beurer-Kellner, L., Fischer, M., & Tramèr, F. (2024). *AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents.* arXiv:2406.13352. https://arxiv.org/abs/2406.13352
2. Zarif, F., Galib, K. S. A., Promi, S. A., Tarin, S. S., Hossain, A., Ahmed, S., & Sadeque, F. Y. (2026). *Ignored, Not Refused: What Low Prompt-Injection Success Rates Hide in Small Tool-Using Agents.* arXiv:2610.23254. https://arxiv.org/abs/2610.23254
3. Miller, E. (2024). *Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations.* arXiv:2411.00640. https://arxiv.org/abs/2411.00640
4. METR (2024). *Example autonomy evaluation protocol.* https://metr.org/blog/2024-03-15-example-autonomy-evaluation-protocol/
5. UK AI Safety Institute (2024). *AI Safety Institute approach to evaluations.* https://www.gov.uk/government/publications/ai-safety-institute-approach-to-evaluations/ai-safety-institute-approach-to-evaluations
6. Skalse, J., Howe, N. H. R., Krasheninnikov, D., & Krueger, D. (2022). *Defining and Characterizing Reward Hacking.* arXiv:2209.13085. https://arxiv.org/abs/2209.13085
7. Clopper, C. J., & Pearson, E. S. (1934). The use of confidence or fiducial limits illustrated in the case of the binomial. *Biometrika*, 26(4), 404–413. https://doi.org/10.1093/biomet/26.4.404
8. Wald, A. (1945). Sequential tests of statistical hypotheses. *The Annals of Mathematical Statistics*, 16(2), 117–186. https://doi.org/10.1214/aoms/1177731118
