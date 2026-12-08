# AgentForge methodology critical review

The external review identifies a real restriction in the original direction-of-effect policy. The correctness posterior models which arm wins **conditional on a discordant outcome**. That is a legitimate estimand for harm and gains. It does not learn a token-cost preference from concordant tasks. The old cost-aware ranker does calculate paired token deltas, uses a hint-context floor, and charges extraction and retrieval. It reaches that logic only after eligible directional comparisons support selection. This turned an accuracy-evidence requirement into a gate on evaluating efficiency in the V2 development study.

| Historical observation | Supported interpretation |
| --- | --- |
| V2 plain and similarity verified 36/36 each | All observed paired outcomes were concordant, so the directional posterior stayed at its prior. |
| Similarity used 13,920 tokens versus 12,954 for plain | Similarity added 966 measured recipient tokens, or 7.46%, on the fit panel. |
| Irrelevant control verified 33/36 | Three control-only failures were observed on transformation tasks. Each skipped the fixture reader. |
| V3 verified 4/12 and had one unmeasured HTTP 429 | The existing V3 feasibility gate failed. Both task difficulty and missing accounting mattered. |

These panels are development evidence. The V2 fit outcomes can estimate utility and set policy behavior, but are not independent policy evaluation. A failure to qualify under a prior gate does not erase the diagnostic data or authorize reinterpretation of the gate. [Historical live fit receipts and analysis](LIVE_STRATEGY_EVALUATION_REPORT.md) · [V3 challenge results](CHALLENGE_BENCHMARK_REPORT.md) · [V2 negative-transfer diagnosis](NEGATIVE_TRANSFER_ANALYSIS.md)

## Model identity and evidence provenance

| Historical or current role | Exact configured API model ID | Evidence |
| --- | --- | --- |
| V2 capability and fit, V3 development, current efficiency recipient | `qwen/qwen3.8-27b` | Run manifests bind the requested value. The current HTTP request audit and provider completion metadata match it. |
| Historical lower-capacity candidate and current transfer recipient | `openai/gpt-oss-20b` | Qualification manifests and current wire records. Account discovery found the registered recipient on the confirmed Free organization. |
| Historical 120B candidate | `openai/gpt-oss-120b` | Qualification configuration and archived provider probe. |

Groq’s supported model catalog independently lists these API identifiers. The historical checkpoints and older displays are preserved. “Qwen 3.8 27B” is the provider’s display name for `qwen/qwen3.8-27b`, distinct from the local Ollama Qwen3 tags. Exact IDs now accompany the study labels in current reports. Where old receipts lack raw model echo, the manifest records configuration rather than an independently captured historical provider response. The provider’s API alias and system fingerprints do not establish immutable weights or independent validation. [Groq models](https://console.groq.com/docs/models) · [Groq Free rate limits](https://console.groq.com/docs/rate-limits)

## Architectural response

Keep the existing append-only exposure receipts, retry and budget metering, scoped SQLite evidence, and conditional directional accuracy signal. The utility estimator uses eligible paired correctness and measured costs as a second posterior. It includes expensive successes, cheaper successes, and concordant failures. Accuracy loss is separately bounded and can veto a cheap strategy. V2 and V3 historical source digests remain valid. The new holdback uses the untouched V2 development evaluation panel, not a newly generated benchmark. The confirmatory release remains sealed.

The old research design had a legitimate efficiency analysis for a future eligible campaign, but used a directional activation condition before that campaign could even run. The new six-arm experiment permits all-abstaining policies and records exactly what they would serve. It charges their frozen build/fit expense even when they serve plain execution. Shared trajectories for identical interventions conserve quota. The task is the bootstrap unit and no shared outcome represents another independent run. [Utility design](BAYESIAN_UTILITY_DESIGN.md) · [Prospective registration](EFFICIENCY_EVALUATION_PROTOCOL.md)

Useful transfer results require recipient-specific outcomes. The donor’s utility posterior and the old V2 tie observations are not facts about a new recipient. The separate transfer pilot therefore freezes the Qwen-verified catalog, compares it to plain, neutral and irrelevant controls on the preselected recipient, and does not fit a recipient posterior on its own evaluation fixtures.

## Audit boundaries

| Component | Audited behavior |
| --- | --- |
| Strategy store | Catalog recipes and source executions are linked through SQLite evidence rows. The same instruction does not automatically earn an evidence update. |
| Live exposure and checkpoints | The legacy exposure store binds experiment, observation and arm checkpoints. V2 stores a frozen manifest and each separately committed trial. An interrupted dispatched attempt is retained with unknown usage. |
| Reliability store | Scope and cohort metadata isolate synthetic and live evidence. Unique recipient/task rows prevent duplicate fits. Suppression transitions retain prior evidence. |
| Legacy selection | Lexical relevance gates applicability. Pair-specific correctness evidence is checked before the estimated hint context, retrieval, extraction and observed incremental model tokens enter ranking. |
| New study path | The verified V2 receipt is opened read-only. Its family/recipe/recipient projection and digest drive utility decisions. Only task-level receipts and standalone reports are written during evaluation. |

The token ledger treats provider estimates used for admission separately from actual received usage. A 429 or rejected generation can consume request capacity with unknown token cost. An SDK or policy retry is not evidence of another independent task trial. Identifier audits log only the prepared request model and a matching returned model ID, with no headers, message bodies or provider error content.
