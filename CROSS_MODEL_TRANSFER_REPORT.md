# Exploratory cross-model strategy transfer

The donor used the exact provider alias `qwen/qwen3.8-27b`. The sole prospectively registered recipient is `openai/gpt-oss-20b`, chosen as the smallest general-purpose supported Groq Free text model with weaker historical benchmark observations. The earlier observations used differing execution conditions and truncated campaigns. They justify the candidate as a lower-capacity proxy and do not establish a controlled strength ordering. The authenticated model listing verified availability before dispatch. Provider request and response records use exact model IDs. The protocol used the same confirmed Free organization and budget. [Model catalog](https://console.groq.com/docs/models) · [Free limits](https://console.groq.com/docs/rate-limits)

The verified donor catalog contains six answer-free procedural recipes. There is no recipient posterior or outcome-driven update. The model profile is fixed across plain recipient execution, relevant donor hint, neutral text and length-matched irrelevant hint. This panel uses 12 reserve fixtures outside the donor’s capability/fit sets and the 60-fixture primary efficiency panel. The recipient received its documented low reasoning setting on every arm. Its costs therefore compare only against other arms under that same recipient profile. Changing model weights and provider aliases is outside this experiment.

The diagnostic endpoints are paired verified gains, losses, measured tokens, successful-task efficiency, control behavior and latency. Donor acquisition is charged separately in the full end-to-end tally for relevant and irrelevant, with no assumed free transfer of model inference. A tiny paired sample can characterize behavior and uncertainty. It cannot show five-point noninferiority or independently confirmed transfer.

```sh
.venv-agentforge/bin/agentforge efficiency run transfer runs/qwen-development-v2-eligibility runs/qwen-development-v2-fit runs/reproduce-transfer --allow-external
.venv-agentforge/bin/agentforge efficiency results runs/reproduce-transfer
```

Use `--resume` with the same manifest after interruptions. Completed outputs include paired JSON, static HTML and sanitized model identity receipts. [Prospective allocation and endpoint rules](EFFICIENCY_EVALUATION_PROTOCOL.md)

## Measured pilot outcomes

All 48 scheduled physical arms across 12 paired fixtures completed. Provider request and response IDs matched `openai/gpt-oss-20b` on the measurable responses. Groq rejected 30 requests as HTTP 400 `tool_use_failed`. The existing model-action recovery recorded the rejections inside the same budgets. These were not HTTP 429 quota events, and they supplied no token usage. Four successful HTTP responses ended at the length cap. The 94 accounted responses measured 43,768 input plus 9,479 output tokens, a **53,247-token subtotal**. Only one fixture block had complete usage across all four arms.

| GPT-OSS 20B arm | Verified | Measured token subtotal | Unknown requests | Fixture reads / source in prompt | p50 / p95 seconds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plain | 9/12 | 12,822 | 13 | 8 / 2 | 1.332 / 2.766 |
| Relevant Qwen hint | 9/12 | 17,505 | 8 | 7 / 2 | 1.376 / 3.006 |
| Neutral text | 12/12 | 10,796 | 7 | 10 / 2 | 1.008 / 1.717 |
| Irrelevant Qwen hint | 11/12 | 12,124 | 2 | 9 / 2 | 0.672 / 2.667 |

Relative to plain, the relevant donor hint had three gains, three losses and six common successes. The paired success difference was 0 percentage points with a family-stratified 95% interval of **−16.67 to +16.67 points**. The mean task-plus-selection latency difference was +0.131 s, interval −0.026 to +0.288 s. Against relevant, the neutral and irrelevant controls had three and two more verified tasks respectively. Those estimates come from this small procedural panel. Provider response rejection varied across arms, so the mechanism behind any correctness changes remains unresolved. The fit supplied no recipient adaptation or posterior, and this pilot did not update donor evidence.

Full donor-strategy cost would also charge 12,954 measured acquisition tokens. The incomplete provider usage leaves end-to-end tokens per verified success and the relevant-versus-plain cost ratio undefined. The pilot supports no claim of improved correctness or efficiency from relevant donor strategy transfer. [Paired JSON](runs/efficiency-v1-transfer/analysis.json) · [Static HTML](runs/efficiency-v1-transfer/analysis.html) · [Provider model receipt](runs/efficiency-v1-transfer/model-identifiers.jsonl)
