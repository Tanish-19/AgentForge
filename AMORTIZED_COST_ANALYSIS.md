# Amortized cost and break-even analysis

At the observed workload, plain execution matched the abstaining cost-aware policy's **21,590 recipient tokens and 60/60 verified tasks**, with zero policy setup tokens. The cost-aware policy had **52,568 setup tokens and zero recurring savings against plain**. There is no finite break-even against plain under these measured conditions. Against similarity, its lower recurring inference bill could recover the extra setup after **1,477 tasks**, conditional on repeating the measured averages and equal correctness. The observed campaign had 60 tasks.

## Recorded setup and recurring charges

| Component | Recorded amount | Accounting |
| --- | ---: | --- |
| Verified capability and strategy-pool construction | 12,954 model tokens | One-time charge to similarity, irrelevant and both utility policies |
| Matched V2 fitting | 39,614 model tokens | Additional one-time charge to both utility policies |
| Extraction and routing | 0 additional model tokens | Deterministic catalog extraction and lexical routing, with local compute |
| Extraction replay | 0.022 ms median | Local replay over 30 repetitions, outside inference timing |
| Recorded local selection | About 0.012 ms mean | Per routed task in the 60-task experiment |
| Recipient inference | Per-arm table below | Entire measured trajectory including hint context, retries if measured, and unsuccessful work |

The setup charges follow the efficiency registration. Physical evaluation itself consumed **89,051 tokens** over 240 model-facing executions, including measurements shared by logically identical routes. The following totals answer a different question. Each column projects a single policy serving all 60 tasks, with its own declared setup cost.

| Policy | Setup tokens | Recurring tokens on 60 tasks | Mean recurring tokens per task | Verified | Full tokens per verified task |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain | 0 | 21,590 | 359.83 | 60 | 359.83 |
| Similarity | 12,954 | 23,200 | 386.67 | 60 | 602.57 |
| Neutral | 0 | 23,465 | 391.08 | 60 | 391.08 |
| Irrelevant | 12,954 | 20,796 | 346.60 | 54 | 625.00 |
| Bayesian utility | 52,568 | 21,590 | 359.83 | 60 | 1,235.97 |
| Cost-aware utility | 52,568 | 21,590 | 359.83 | 60 | 1,235.97 |

[Recorded paired analysis](runs/efficiency-v1-evaluation/analysis.json) · [Registered charges](EFFICIENCY_EVALUATION_PROTOCOL.md)

## Conditional projections

For incremental setup cost \(F\) and recurring savings per attempt \(s\), the smallest integer volume covering setup is \(\lceil F/s\rceil\) when both are positive. If \(F>0\) and \(s\le0\), no finite threshold exists. The arithmetic uses unrounded recorded per-task means.

| Policy versus reference | Additional setup | Measured recurring difference in tokens saved per attempt | Projected break-even volume |
| --- | ---: | ---: | --- |
| Cost-aware versus similarity | 39,614 | +26.83 | 1,477 |
| Cost-aware versus plain | 52,568 | 0.00 | No finite break-even |
| Cost-aware versus neutral | 52,568 | +31.25 | 1,683 |
| Similarity versus plain | 12,954 | −26.83 | No finite break-even |
| Similarity versus neutral | 12,954 | +4.42 | 2,933 |
| Irrelevant versus similarity | 0 | +40.07 | No incremental setup. Observed success was 54/60 versus 60/60. |

The utility and cost-aware policies shared the same plain trajectory for every task, so their measured recurrences and projections coincide. The 1,477-task projection assumes that acquisition charges occur once, all future costs have the measured mix, and the two policies stay equally accurate. It excludes model drift, refitting, changing prompt mix, wall time and billing conversion. The efficacy guard and cost endpoint were measured on the 60 tasks only. Their observed full-cost ratio was **2.05×** versus similarity, so the registered end-to-end efficiency hypothesis was unsupported.

The irrelevant arm spent fewer tokens per attempted task alongside six additional failures. This is a different service level. The transfer pilot has **30 unmeasured requests**. Its data cannot establish a complete recurring cost or break-even point. [Transfer report](CROSS_MODEL_TRANSFER_REPORT.md)

```sh
uv run --locked agentforge costs
```
