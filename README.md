# AgentForge

AgentForge is a reproducible engineering project for deciding when an AI agent should reuse a strategy, answer without one, or suppress an expensive or harmful strategy. It combines an unchanged smolagents executor with typed task verification, measured token accounting, paired Bayesian inference and explicit abstention.

The exploratory results motivate the design. Plain and similarity each verified all 60 evaluation tasks. Plain used 21,590 recipient tokens versus 23,200 for similarity. The cost-aware policy abstained everywhere and incurred **2.05×** the full tokens per verified task once build and fitting were included. Relevant cross-model hints tied plain at 9/12. The transfer cost was incomplete. [Efficiency findings](EFFICIENCY_EVALUATION_REPORT.md) · [Transfer findings](CROSS_MODEL_TRANSFER_REPORT.md)

## Install and run

Use Python 3.11 or later, Git and uv. Run from the repository root. The validated environment was macOS arm64 with Python 3.13.5.

```sh
git submodule update --init smolagents
uv sync --locked --extra test
uv run --locked agentforge doctor
uv run --locked pytest -q
uv run --locked agentforge demo
```

The submodule is pinned to `d70f95ee6f03f670b05db903504b5d4c31d388c2`. The health check verifies the editable source path and clean upstream checkout. Offline demonstration and tests require no model downloads or credentials.

## Submit and inspect

```sh
uv run --locked agentforge submit examples/count-active.json --model scripted --policy utility
uv run --locked agentforge inspect json_count --policy cost-aware --scenario sparse
uv run --locked agentforge demo --scenario costly
uv run --locked agentforge dashboard runs/project-dashboard.html
```

The example verifies the answer **3**. The built-in demo fixture verifies **2**. A submission is JSON with exactly `operation` and `data`. Supported operations are `json_count`, `json_select`, `numeric_sum`, `numeric_span`, `transform_sort`, and `clean_unique`. Use `--output` with a new path to save a JSON receipt. The submission interface reports the candidate hint, provenance, evidence support, uncertainty, decision, tool calls, token coverage and typed verdict. [Example input](examples/count-active.json) · [Schemas and examples](DEMONSTRATION_GUIDE.md)

| Policy | Behavior |
| --- | --- |
| `plain` | Serve the task without a hint |
| `similarity` | Supply a reviewed recipe for the matching operation |
| `utility` | Require positive marginal posterior utility and the correctness guard |
| `cost-aware` | Apply the same guard after charging the amortized build and fitting costs |

The scripted model uses fixed restricted expressions through CodeAgent and labels its token values as synthetic. `--scenario helpful`, `costly`, `harmful` and `sparse` exercise supply, suppression and abstention. A Groq submission uses recorded evidence only when the exact model, operation, and verified local fit receipts match. Otherwise the utility policy uses the cold-start state. `--horizon` sets the user workflow's hypothetical amortization horizon and defaults to 60.

### Model configuration

| Model identifier | Scope |
| --- | --- |
| `scripted` | Offline default and deterministic demo |
| `qwen/qwen3.8-27b` | Groq Free opt-in. Wire identity verified in recorded experiments and product smoke. |
| `openai/gpt-oss-20b` | Groq Free opt-in. Wire identity verified in the transfer experiment. |
| `openai/gpt-oss-120b` | Supported Groq opt-in configuration with historical receipts. |

For optional Groq execution, store `GROQ_API_KEY` in an owner-only `.env` or in the environment. Confirm the account is on Free and set `GROQ_FREE_TIER_CONFIRMED=1`. The live command sends fixture text to Groq. The stock benchmark CLI also contains historical Ollama and provider adapters. [Provider setup and qualification](GROQ_QUALIFICATION_REPORT.md)

```sh
uv run --locked agentforge doctor --groq
uv run --locked agentforge submit examples/count-active.json \
  --model qwen/qwen3.8-27b --policy cost-aware --allow-external
```

The recorded one-task workflow smoke verified **3** using one request and **281 measured tokens**. The provider echoed the exact requested Qwen identifier. Live experiments and the smoke used the confirmed Free plan at $0. [Functional smoke](runs/product-live-demo.json)

## Architecture

```mermaid
flowchart LR
    A[Typed submission] --> B[Reviewed recipe and recipient evidence]
    B --> C[Accuracy and utility safeguards]
    C --> D[Hint or abstention]
    D --> E[Stock smolagents CodeAgent]
    E --> F[Restricted fixture and answer tools]
    F --> G[Independent typed verifier]
    E --> H[Usage and budget ledger]
    G --> I[Submission receipt]
    H --> I
    J[(Historical paired receipts and SQLite)] --> B
    J --> K[Static reporting]
    I --> K
```

AgentForge contributes checkpointed matched experiments, deterministic strategy extraction, scoped and auditable strategy memory, strict usage eligibility, correctness-protected Bayesian utility, and static reporting. It uses Python, Typer, Rich, SQLite, uv, smolagents, the OpenAI-compatible SDK, and pytest. The runner limits calls, tokens, time and tool capabilities. Task outcome verification is independent of model-produced prose. [Architecture notes](AGENTFORGE_ARCHITECTURE.md)

### Mathematical foundations

Directional accuracy uses a Beta posterior with `Beta(1 + gains, 1 + losses)` for which arm wins among discordant pairs. Continuous utility uses

```text
U = (verified_hint − verified_plain) − λ log(total_hint_tokens / total_plain_tokens)
```

Eligible concordant outcomes contribute cost evidence. A normal–inverse-gamma working model gives a Student-t posterior on mean utility. Same-recipient siblings weakly center the prior. A separate exact bound on comparator-only successes limits correctness risk. The experimental default λ is 0.25. Costs with missing usage remain unavailable. [Priors and decision rules](BAYESIAN_UTILITY_DESIGN.md)

## Experiments and reporting

| Stage | Recorded finding |
| --- | --- |
| V1 qualification | The final V1 Qwen screen verified 30/36 and missed the original ceiling and Python coverage requirements. |
| V2 capability and fit | Capability verified 36/36. Plain and similarity tied across all 36 fit blocks, leaving the original directional activation gate unmet. |
| V3 challenge development | Verified 4/12. The family coverage and complete usage requirements failed. |
| Efficiency holdback | Sixty disjoint fixtures, six logical policies, and 274 fully measured requests. Both utility arms abstained 60/60. Full cost-aware efficiency was unsupported. |
| Cross-model transfer | Twelve disjoint fixtures. Relevant and plain tied 9/12 with three gains and three losses. Thirty rejected requests had unknown usage. |

The main evaluation used paired objective results, a matched neutral context, an irrelevant recipe control, and a task-level family-stratified bootstrap. Exact-prompt coalescing reduced physical calls and leaves repeated-draw variance unmeasured. The same V2 blocks that fitted the utility estimates were excluded from evaluation. The sealed confirmatory release remains under pending independent custody and evaluator review. [Methodology audit](METHODOLOGY_CRITICAL_REVIEW.md) · [Registered efficiency protocol](EFFICIENCY_EVALUATION_PROTOCOL.md)

```sh
uv run --locked agentforge costs
uv run --locked agentforge efficiency results runs/efficiency-v1-evaluation
uv run --locked agentforge efficiency results runs/efficiency-v1-transfer
uv run --locked agentforge efficiency fit runs/qwen-development-v2-eligibility runs/qwen-development-v2-fit
```

The archived analyses and their links require the local run receipts. A fresh checkout can run the offline workflow and generate a synthetic demonstration dashboard. The historical experiment CLI and registrations remain available for auditing. [Results dashboard](runs/efficiency-v1-dashboard.html)

## Project documentation

- [Final project report and resume description](FINAL_PROJECT_REPORT.md)
- [Engineering validation and audit](ENGINEERING_VALIDATION_REPORT.md)
- [Amortized cost and break-even projections](AMORTIZED_COST_ANALYSIS.md)
- [Demonstration guide and interview walkthrough](DEMONSTRATION_GUIDE.md)
- [Research limitations and future work](RESEARCH_LIMITATIONS.md)

## Attribution

AgentForge uses Hugging Face's smolagents at the exact pinned revision. The nested checkout preserves its original copyright and [Apache-2.0 license](smolagents/LICENSE). The [upstream README](smolagents/README.md) identifies the maintainers and upstream project. Hosted model providers and local model runtimes have their own terms.
