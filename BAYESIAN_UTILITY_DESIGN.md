# Bayesian paired utility design

For a complete matched trial, define `U = (S_hint − S_plain) − λ log(C_hint / C_plain)`. An accuracy gain contributes one unit, a loss subtracts one, and equal accuracy contributes zero on that term. The log ratio compares proportional costs symmetrically. At the registered default λ=0.25, a doubled cost deducts 0.1733 units. A tie at half the cost adds 0.1733 units. The fit includes both-success and both-fail pairs, with a separate correctness bound before use.

A per-task log-ratio average targets relative cost on a typical fixture. It is not the ratio of aggregate tokens per success. Use the latter for the actual study endpoint, including failed executions and fixed build/fit charges. The utility unit is a policy preference, not a currency. A model call with missing or zero usage, or unknown required overhead, cannot form a finite cost comparison. A preference for cheaper failures alone cannot establish useful performance. Absolute success and tokens per verified task remain visible, with the latter undefined at zero successes.

## Posterior and scope

The normal–inverse-gamma working model uses prior mean \(m_0\), strength \(κ_0=2\), shape \(α_0=3\) and scale \(β_0=0.04\). For n eligible observations with mean \(\bar u\), its posterior parameters are

```text
κ = κ₀ + n
m = (κ₀m₀ + n ū) / κ
α = α₀ + n/2
β = β₀ + ½ Σ(uᵢ − ū)² + κ₀n(ū − m₀)²/(2κ)
μ | u ~ Student-t(df=2α, location=m, scale=sqrt(β/(ακ)))
```

The prior center is half the average of supported sibling stratum sample means from the identical recipient, excluding the target stratum. Same-family siblings are preferred, with a recipient-level fallback. The zero-centered sensitivity removes empirical pooling. There is no cross-recipient pooling because model/tokenizer and task behavior can differ. This is a transparent empirical partial-pooling approximation, and intervals condition on the estimated center. Utility combines a discrete correctness term and a potentially heavy-tailed log-cost term. The Gaussian observation likelihood is a working mean model, and the Student-t posterior expresses parameter uncertainty. It is not a claim that the observation distribution is unimodal, fully independent or well estimated at n=6. Confirmatory use would require calibration, robustness and clustering review.

## Promotion, abstention and suppression

The original Beta(1,1) posterior over the winner among discordant pairs remains the correctness-harm view. It receives no continuous utility observations. Utility promotion requires six eligible pairs across three dataset seeds, posterior probability of positive utility at least 0.90, and a one-sided exact 95% upper bound below 5% for plain-only successes across all completed pairs. This last safeguard rejects inexpensive hints with unacceptable accuracy losses. The 0.90 threshold corresponds to a decision rule that treats a false promotion as nine times as costly as missing a promotion under the stylized binary loss. A six-pair fit can estimate direction but cannot on its own certify a 5% risk limit.

The five-point margin caps the exploratory trade-off at one additional failed task per 20. The loss-only bound credits no offsetting gains, so it is stricter than applying the margin to net success difference. The threshold is a design preference for this procedural validation distribution. A production risk model would require a separate justification and more representative data.

A supported role is suppressed if posterior probability of negative utility reaches 0.95 or the original paired harm signal triggers against both comparators. Otherwise it abstains until the promotion conditions are satisfied. Suppression is reversible by recomputing against eligible appended evidence, and the frozen policy receipt contains the estimate and decision without deleting any source rows. Full-cost mode uses the amortized known overhead, marginal mode uses measured execution including added context, retries and unsuccessful work. Deterministic catalog extraction and lexical routing have a CPU cost and zero additional model tokens.

```mermaid
flowchart LR
    A[Matched recorded outcomes and measured tokens] --> U[Continuous paired utility]
    A --> B[Directional accuracy posterior and loss bound]
    C[Known shared build and retrieval cost] --> U
    U --> P[Student-t uncertainty and same-recipient pooling]
    B --> D[Promote, abstain or suppress]
    P --> D
    D --> F[Frozen serving decision and separate holdback]
```

## Exploratory V2 fit

All six same-recipient strata supplied six eligible pairs across three seeds. No fit task appears in the evaluation. The observed unconditional accuracy loss counts were zero and the 95% upper bounds were 39.3% in each six-pair stratum. Neither utility policy promoted a recipe. All marginal means were negative with intervals spanning zero. After amortizing the historical build and fit across 60 uses, every full-cost upper credible endpoint was negative, and every full-cost stratum entered economic suppression. This is a decision for the registered small study horizon, not a permanent judgment about the recipe.

| Recipe | Marginal mean | Marginal 95% interval | Fully charged mean | Full-cost 95% interval |
| --- | ---: | --- | ---: | --- |
| Cleaning uniqueness | −0.0196 | [−0.0826, 0.0434] | −0.3099 | [−0.3929, −0.2270] |
| CSV filtered sum | −0.0198 | [−0.0828, 0.0433] | −0.3062 | [−0.3882, −0.2242] |
| JSON count | −0.0234 | [−0.0865, 0.0397] | −0.3090 | [−0.3918, −0.2263] |
| Numeric span | −0.0169 | [−0.0799, 0.0460] | −0.3182 | [−0.4035, −0.2330] |
| Python stride | −0.0153 | [−0.0782, 0.0477] | −0.2775 | [−0.3525, −0.2026] |
| Transformation sort | −0.0098 | [−0.0727, 0.0531] | −0.2017 | [−0.2653, −0.1381] |

The sensitivity analyses at λ=0, 0.10 and 0.50, and the zero-centered fit, are recorded next to the primary policy. They do not alter the frozen evaluation. [Frozen exploratory fit output](runs/efficiency-v1-fit.json) · [Source](src/agentforge/utility.py)

The full automated suite passed 128 tests. The focused numerical checks cover unit-scale Student-t quantiles, reversible suppression, duplicate observations, zero and missing costs, conflicts, cold start, no cross-recipient pooling and a correctness veto despite positive utility. [JUnit receipt](benchmarks/efficiency-v1/pytest.xml)

```sh
.venv-agentforge/bin/python -m pytest -q tests/test_paired_utility.py
.venv-agentforge/bin/agentforge efficiency fit runs/qwen-development-v2-eligibility runs/qwen-development-v2-fit
```
