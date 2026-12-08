# Cost-aware strategy selection

AgentForge supports four selection modes over reviewed recipes. The weighted modes need eligible evidence for the exact strategy, family and recipient. They can return plain execution when the available data and declared costs fail to justify a hint. The command-line runner records each selected recipe and score features, along with the selection policy and read-only evidence snapshot digest.

```mermaid
flowchart LR
    Q[Public task instruction] --> R[Reviewed applicable recipes]
    R --> J[Lexical overlap and context estimate]
    E[(Read-only paired evidence)] --> B[Conditional reliability versus each comparator]
    J --> U[Rank positive utility]
    B --> U
    C[Declared overhead and measured paired cost] --> U
    U --> P[Supply one recipe or run plain]
```

## Modes and formulas

| Mode | Decision |
| --- | --- |
| `plain` | No hint |
| `similarity` | Highest positive Jaccard overlap of the public query and recipe vocabulary within the estimated context limit |
| `reliability` | Highest positive relevance times conservative paired lift |
| `cost-aware` | Highest positive reliability utility after the incremental token charge |

For each comparator, the conservative lift is `((G+L)/n) × (2×lower95−1)`, with the lower endpoint of the paired Beta interval and the observed discordance fraction. The implementation takes the smaller lift across the plain and irrelevant comparisons. An unsupported comparison triggers abstention. A negative or zero utility also triggers abstention. This plug-in lower score uses observed discordance frequency and is a prototype ranking feature. A valid uncertainty interval for marginal success difference would also account for uncertainty in discordance.

Cost-aware utility is `relevance × conservative_lift − lambda × incremental_tokens`, where

```text
incremental_tokens =
    max(estimated_hint_context, mean(treatment_tokens − plain_tokens))
    + retrieval_tokens
    + extraction_tokens / extraction_horizon
```

The measured paired token delta includes context and all observed model requests within the task receipt, including requests on failed trials that remain eligible. Taking the larger of the context estimate and observed delta uses the estimate as a floor without adding the same context cost twice. The context estimator uses UTF-8 byte length divided by three and includes the prompt prefix. It is a heuristic for this short recipe catalog. Retrieval and extraction model usage are explicit parameters. The built-in lexical search calls no model. For extraction by the deterministic catalog, use zero extraction model tokens, or supply the measured build/extraction total and amortization horizon when budgeting upstream model work. An unknown extraction total leaves the cost-aware selector without a positive candidate. Wall-clock and dollar cost are separate from this token objective.

Policy defaults use a 256-token estimated hint cap and a penalty of 0.001 utility per token. The policy is configurable and these defaults are uncalibrated engineering choices. No live weights were tuned. Equal utility breaks ties by stable strategy ID. The CLI refuses weighted evaluation on the recipient's own fitted fixtures.

## Synthetic cost experiment

Two strategies each had 12 synthetic gains against both controls. Both had relevance 0.16129, conservative lift 0.50589 and a 60-token context estimate. Plain cost 200 tokens in each fixture. The two candidates cost 220 and 1,200. With 300 extraction tokens amortized across 10 uses, seven retrieval tokens and a 0.0002 token penalty, the incremental charges were 97 and 1,037. The cheaper candidate had utility 0.06220 and was selected. The expensive candidate had utility −0.12580 and abstained. The same fixture tests absent extraction cost, excessive extraction cost, and an insufficient context budget. These are synthetic token inputs, and represent no observed savings or Groq expenditures.

## Reproduction and status

```sh
.venv-agentforge/bin/python -m pytest -q tests/test_reliability_selection.py
.venv-agentforge/bin/agentforge run --help
```

On a future eligible validation run, set `--memory-mode retrieve` with an applicable strategy database. For weighted selection specify `--selection-mode reliability` or `--selection-mode cost-aware`, `--reliability-db` and `--reliability-cohort`. Cost-aware runs additionally require `--extraction-tokens`. The `--extraction-horizon`, `--retrieval-tokens`, `--strategy-context-limit` and `--token-penalty` options control the cost policy. The existing matched live experiment follows its registered plain, similarity and irrelevant arms. Qwen failed qualification, which keeps live ranking and strategy exposure gated. The full suite passed 96 tests with zero failures and skips. [Selection implementation](src/agentforge/selection.py) · [Test receipt](benchmarks/groq-csv-json-v2/pytest.xml)
