# AgentForge demonstration guide

Run from the repository root with the pinned smolagents checkout and locked environment. The scripted model generates a fixed procedure for the operation. It receives the current fixture through the guarded interpreter and submits the result through the normal final-answer contract. The independent verifier records correctness. Synthetic paired evidence drives the routing demonstration. A scripted result has no measured model-token total.

```sh
git submodule update --init smolagents
uv sync --locked --extra test
uv run --locked agentforge doctor
uv run --locked agentforge demo
uv run --locked agentforge demo --scenario costly
uv run --locked agentforge demo --scenario harmful
uv run --locked agentforge demo --scenario sparse
```

| Scenario | Synthetic assumption | Cost-aware decision | Scripted final answer |
| --- | --- | --- | --- |
| Helpful | 60 concordant successes at a lower treatment cost | Supply | 2 |
| Costly | 60 concordant successes at a higher treatment cost | Suppress | 2 |
| Harmful | 20 treatment-only failures with lower treatment cost | Suppress | 2 |
| Sparse | Six concordant successes with a lower treatment cost | Abstain | 2 |

The scripted response algorithm stays fixed so the demo verifies routing and execution. It provides no model benefit measurement. The same input and options produce identical JSON offline.

## Submit your own task

Use a JSON object with exactly `operation` and `data`. The CLI validates up to 64 records and 4,096 encoded fixture bytes. Integer inputs are between −100,000 and 100,000. Boolean fields require true JSON booleans.

| Operation | Data |
| --- | --- |
| `numeric_sum` | List of integers |
| `numeric_span` | List of at least two integers |
| `transform_sort` | List of integers |
| `clean_unique` | List of strings of at most 128 characters |
| `json_count` | Object with an `items` list of `{"active": true}` objects |
| `json_select` | Object with an `items` list of `{"id": 5, "active": true}` objects |

```sh
uv run --locked agentforge submit examples/count-active.json --model scripted --policy utility
uv run --locked agentforge inspect json_count --policy cost-aware --scenario sparse
uv run --locked agentforge dashboard runs/project-dashboard.html
```

The supplied example returns **3**. Select `plain`, `similarity`, `utility`, or `cost-aware`. Inspect `strategy.supplied`, the decision reason, the conditional accuracy interval, the mean utility interval, and `final.verified`. The JSON receipt also includes model identity, calls, tool dispatches, token provenance, and the typed outcome. An optional `--output` requires a new path. Submission and dashboard routines never add observations to the scientific evidence store.

## Optional Groq Free smoke test

Enter the key in the owner-only, gitignored `.env` and set `GROQ_FREE_TIER_CONFIRMED=1` after confirming the account's plan. Run the health check before opting in. The fixture is sent to Groq as part of the task interaction.

```sh
uv run --locked agentforge doctor --groq
uv run --locked agentforge submit examples/count-active.json \
  --model qwen/qwen3.8-27b --policy cost-aware --allow-external \
  --output runs/another-single-task.json
```

The recorded product smoke returned **3**, passed verification, and used **241 input + 40 output = 281 tokens** in one request. The provider echoed `qwen/qwen3.8-27b`. Recorded V2 fit evidence suppressed the expensive recipe, and the runner served an unhinted request. This is one functional demonstration outside the experiments. [Offline receipt](runs/product-offline-demo.json) · [Live receipt](runs/product-live-demo.json)

## Five-minute interview walkthrough

1. Run `agentforge doctor` and show the pinned upstream revision and explicit model choices.
2. Run the helpful and sparse scenarios. Show that the first can promote on tied success with lower costs and the second abstains because correctness uncertainty remains high.
3. Submit the example and point out the fixture read, final submission and independent verdict. If the environment already has confirmed Groq Free access, open the saved smoke receipt or run one submission.
4. Open the dashboard. Expand the 36 recorded paired observations, compare the direction-only accuracy interval with utility, and identify economic suppression and measured versus synthetic data.
5. Close on the observed end-to-end result. Both utility policies abstained in all 60 cases. Their recurring costs matched plain, and the one-time fit charge left cost-aware at 2.05× similarity. Transfer tied on average and had incomplete token coverage. [Dashboard](runs/efficiency-v1-dashboard.html)
