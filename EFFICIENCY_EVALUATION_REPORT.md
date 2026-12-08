# Exploratory efficiency evaluation

The experiment tests the six registered policies on 60 previously unused V2 development-evaluation fixtures, with 10 per family. It keeps the Qwen request identifier `qwen/qwen3.8-27b` and the existing CodeAgent V4 profile. Verified historical V2 fit evidence was frozen before evaluation. The learning and fitting fixtures are disjoint from both new inference panels. Existing V1–V3 decisions and the sealed confirmation dataset remain separate. [Prospective protocol](EFFICIENCY_EVALUATION_PROTOCOL.md) · [Frozen registration](benchmarks/efficiency-v1/registration.json)

## Frozen policy behavior and accounting

The exploratory fit used 36 eligible V2 triplets. Each utility policy abstained for every evaluation task under the preregistered correctness and utility rules. The cost-aware fit also supported economic suppression in all six strata over the registered horizon. No hint was forced into an abstaining arm. Utility and cost-aware therefore share the exact plain-model trajectory in each task. The six logical arms correspond to four physical interventions per task with identical prompts coalesced only within that task. This preserves matched comparisons while forgoing estimates of independent repeat variability.

Per-arm projected costs include the declared build charges. Similarity and irrelevant each bear the 12,954-token donor capability/build charge. Utility and cost-aware additionally bear 39,614 measured V2 fitting tokens, totaling 52,568 observed setup tokens for either policy. Neutral and plain have no pool build charge. Model tokens for local selection and extraction are zero. The raw inference bill, the policy-specific projected cost, and latency overhead are distinct quantities. Input/response consumption is taken from the provider, and unknown attempts remain unknown.

The primary signal requires a cost-aware versus similarity tokens-per-success ratio at most 0.90, upper 95% paired bootstrap bound below one, and a conservative upper bound below five percentage points for similarity-only success. A favorable raw inference difference does not itself amortize the build cost. The pair and family are the analysis units. The 60-task panel cannot establish independent confirmation, unseen-template generalization, deployment reliability or specific model weight revisions.

## Reproduction

```sh
.venv-agentforge/bin/python -m pytest -q
.venv-agentforge/bin/agentforge efficiency demo
.venv-agentforge/bin/agentforge efficiency fit runs/qwen-development-v2-eligibility runs/qwen-development-v2-fit
.venv-agentforge/bin/agentforge efficiency run evaluation runs/qwen-development-v2-eligibility runs/qwen-development-v2-fit runs/reproduce-efficiency --allow-external
.venv-agentforge/bin/agentforge efficiency results runs/reproduce-efficiency
```

Use the existing output path plus `--resume` after an interruption. Completed runs emit standalone escaped HTML and JSON. Evaluation is exploratory. Independent custody and evaluator review remain pending.

## Measured results

All 60 task blocks completed. The 240 physical interventions produced 360 logical policy outcomes and made 274 model requests. Every request had measured usage. Physical consumption was **77,372 input + 11,679 output = 89,051 tokens**. No request was rejected, retried or length-truncated. The first and last responses were 1,695 seconds apart, including between-task pacing.

| Qwen policy | Verified | Recipient tokens | Projected full tokens | Full tokens / success | Abstentions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain | 60/60 | 21,590 | 21,590 | 359.83 | — |
| Similarity | 60/60 | 23,200 | 36,154 | 602.57 | — |
| Length-matched neutral | 60/60 | 23,465 | 23,465 | 391.08 | — |
| Length-matched irrelevant | 54/60 | 20,796 | 33,750 | 625.00 | — |
| Bayesian utility | 60/60 | 21,590 | 74,158 | 1,235.97 | 60/60 |
| Cost-aware utility | 60/60 | 21,590 | 74,158 | 1,235.97 | 60/60 |

The primary comparison had 60 common successes and zero discordances. The exact one-sided upper probability bound on similarity-only success was **4.87%**, below the registered five-point margin on this panel. Cost-aware versus similarity yielded **2.051×** projected full tokens per success, with a one-sided paired-bootstrap upper endpoint of **2.051×**. Under the fixed family counts, those costs and success outcomes were constant across the resamples. This narrow conditional interval does not capture variation across templates, decoding seeds or API deployments. The primary efficiency hypothesis was unsupported.

Plain consumed **1,610 fewer recipient tokens** than similarity at the same observed correctness, a 6.94% reduction relative to similarity. Both abstaining policies bought the same inference trajectory as plain. Charging historical fitting costs changed the end-to-end result. At the observed average marginal savings and equal success, a simple fixed-cost extrapolation would take roughly 1,477 tasks to recover the 39,614 incremental fitting tokens relative to similarity. That extrapolation is conditional on the same marginal mix and has not been tested.

The irrelevant arm had six losses and zero gains versus similarity. All six were transformation tasks. Its success difference was **−10 percentage points** with a paired 95% interval of **−15 to −5 points**. Its low raw token subtotal coincided with six fewer fixture reads and six fewer correct answers. Neutral text matched similarity's success with 265 extra model tokens and zero strategy-build charge. The neutral and irrelevant hints averaged 117.33 and 117.05 bytes against 117.00 for similarity, and all three context-bearing arms used the same hint wrapper.

| Physical intervention | Model calls | Dispatched tools | Fixture reads / source in prompt | Task plus selection p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| Plain and both abstaining routes | 70 | 180 | 50 / 10 | 0.247 / 0.835 s |
| Similarity | 70 | 180 | 50 / 10 | 0.273 / 0.554 s |
| Neutral | 70 | 180 | 50 / 10 | 0.273 / 0.566 s |
| Irrelevant | 64 | 168 | 44 / 10 | 0.246 / 0.497 s |

Mean recorded local selection time was about 0.012 ms per routed task. The cost-aware versus similarity mean latency difference was +0.026 s, with paired interval −0.022 to +0.078 s. The evidence supports no latency improvement. The runs used the same provider during overlapping wall-time windows, so latency is descriptive for these deployments. [Full paired JSON](runs/efficiency-v1-evaluation/analysis.json) · [Static HTML](runs/efficiency-v1-evaluation/analysis.html) · [Exact API identifier receipts](runs/efficiency-v1-evaluation/model-identifiers.jsonl)

The separate 12-task transfer pilot completed. Relevant donor hints and plain recipient execution both verified 9/12 with opposite changes canceling. Rejected requests prevented complete cost comparison. [Cross-model transfer report](CROSS_MODEL_TRANSFER_REPORT.md)

The static dashboard was assembled after both live analyses and reports were complete. It reads only the saved artifacts. [Results dashboard](runs/efficiency-v1-dashboard.html)
