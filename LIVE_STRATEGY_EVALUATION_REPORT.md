# AgentForge V2 live strategy study

Groq's `qwen/qwen3.8-27b` satisfied the separately registered V2 capability and instrumentation criteria with **36/36 verified**, including **6/6 Python snippets**, and complete usage. The original 30/36 V1 qualification remains a recorded failure. V2 uses entirely fresh procedural development fixtures and assesses effectiveness together with efficiency. [V2 protocol](EXPERIMENTAL_PROTOCOL_V2.md) · [V2 panel registration](benchmarks/development-v2/registration.json)

## Capability panel

| Measure | Measured result |
| --- | --- |
| Verified tasks | 36/36, 6/6 in each family |
| Counted requests | 42 |
| Metered tokens | 11,100 input + 1,854 output = 12,954 |
| Tokens per verified task | 359.83 |
| Task latency | p50 0.241 s, p95 0.594 s |
| Unknown usage, truncation, provider retries | 0 each |

The original V1 and V2 runs differ in fixture instances and Python source presentation, so these results establish execution feasibility on the new panel. Rate-limit pacing outside task execution is separate from task latency. Groq returned five distinct system fingerprints in the capability panel. The registration pins the API model identifier and settings. An immutable provider weight revision was unavailable. [Capability checkpoint](runs/qwen-development-v2-eligibility/) · [Python failure analysis](PYTHON_FAILURE_ANALYSIS.md)

## Reliability and study audit

The V2 fitting pipeline checks live receipt source, checkpoint plan, scorer verdict and token accounting. It uses three matched arms with verified catalog provenance and same-task controls. Similarity-only successes count as gains, comparator-only successes count as losses, and concordance leaves the conditional Beta posterior unchanged. The estimator rejects mixed strategy/family/recipient input, deduplicates identical fixture observations, rejects conflicting observations, and retains suppression events in SQLite. The live import path rejects receipts marked scripted. The separate synthetic scope is covered by automated tests, including rank inspection, conflicting evidence and checkpoint replay. Local artifacts and provider labels remain developer-controlled until independent custody and review.

The evaluation planner freezes each policy's recipe choice and records abstention. It has no posterior update step. Primary efficacy protection uses a conservative exact upper confidence bound on comparator-only successes. The cost ratio uses a fixed observed build charge and a family-stratified paired bootstrap. Unit tests exercise unavailable cost, loss protection and controlled synthetic selection. Synthetic results do not enter the report's live metrics.

## Reproduction and inspection

```sh
.venv-agentforge/bin/python -m pytest -q
.venv-agentforge/bin/agentforge study-v2 eligibility runs/reproduce-v2-eligibility --allow-external
.venv-agentforge/bin/agentforge study-v2 fit runs/reproduce-v2-eligibility runs/reproduce-v2-fit --allow-external
.venv-agentforge/bin/agentforge study-v2 fit-results runs/reproduce-v2-eligibility runs/reproduce-v2-fit runs/reproduce-v2-fit.sqlite
.venv-agentforge/bin/agentforge study-v2 results runs/reproduce-v2-fit
.venv-agentforge/bin/agentforge reliability inspect --help
.venv-agentforge/bin/agentforge reliability rank --help
```

Use the same registers and output path with `--resume` if a run stops after an access or rate reset. Use the cohort SHA-256 and recipient identity from the completed fit receipt when inspecting the read-only reliability database. The run and inspection commands keep credentials outside outputs. All live inference is on the confirmed Groq Free plan at $0.

## Live fit panel and activation decision

All 108 arm evaluations completed and all 36 task triplets were eligible for analysis. The 123 requests had complete usage with zero provider errors, retries and length stops. The fit panel took 729 seconds between its first and last recorded responses, including pacing.

| Fit arm | Verified | Measured input / output | Tokens per success | Task plus selection p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| Plain | 36/36 | 11,100 / 1,854 | 359.83 | 0.321 / 0.855 s |
| Similarity | 36/36 | 12,276 / 1,644 | 386.67 | 0.266 / 0.642 s |
| Length-matched irrelevant | 33/36 | 11,041 / 1,699 | 386.06 | 0.270 / 0.638 s |

These arm figures are fit-period inference only. The 39,614 fit tokens and 12,954 capability tokens total **52,568 measured build and fitting tokens**. The candidate catalog uses deterministic local extraction and lexical retrieval, so their additional model-token charges were zero. Replaying catalog extraction against the saved capability outcomes took 0.022 ms median over 30 local measurements. Recorded mean lexical selection time was 0.014 ms for each hint arm. The two hint arms averaged 117 and 117.69 bytes, with maximum pairwise difference 22 bytes. Input-token differences reflect complete agent trajectories, including their different numbers of calls. The occupied prompt and task costs are already in the ledger.

| Paired fit contrast | Gains / losses from first arm | Verified difference, 95% paired bootstrap | Inference-only tokens per success ratio, 95% paired bootstrap | Mean latency difference, 95% paired bootstrap |
| --- | ---: | --- | --- | --- |
| Plain versus similarity | 0 / 0 | 0 pp [0, 0] | 0.9306 [0.9306, 0.9306] | +0.016 s [−0.029, +0.060] |
| Irrelevant versus similarity | 0 / 3 | −8.33 pp [−13.89, −2.78] | 0.9984 [0.9866, 1.0091] | +0.001 s [−0.051, +0.052] |

All three irrelevant-only losses were transformation tasks. The constant family-specific token differences and identical success flags in the first contrast yield a degenerate resampling interval on this panel. The exact one-sided 97.5% upper bound on plain's paired loss probability versus similarity is **9.74%**, despite observing no losses. The fit estimates are conditional on these development templates and the provider conditions. The three transformation disagreements establish observed negative transfer for the irrelevant hints in this panel. They do not establish that similarity improves on plain. [Fit checkpoint](runs/qwen-development-v2-fit/) · [Paired analysis and posterior counts](runs/qwen-development-v2-fit/fit-results.json)

Each of the six strategy/family strata has six eligible triplets across three seeds. Every similarity-versus-plain stratum has zero discordances, so its conditional gain posterior remains Beta(1,1), with 95% interval [0.025, 0.975]. Transformation has three similarity gains against irrelevant and zero losses, still below the four-discordance threshold. The live reliability database contains 36 paired rows and zero suppression events. None of the six strata activated either weighted policy. The evaluation command enforced that result before opening a provider client. The separate 90-task five-arm evaluation and cross-model transfer study therefore have no live results.

The conservative V2 activation rule protects against adopting hints on weak evidence. It cannot activate a hint based solely on equally successful runs with different costs. A future registered efficiency-only design could use a risk bound on paired losses and a separate measured cost criterion when successes are highly concordant. Independent custody and evaluator review remain pending.

## Verification

The automated suite passed **106 tests** with zero failures and skips. It covers Python source visibility, V1/V2 gate isolation, fresh panel generation, deterministic matching and ordering, posterior deduplication, scripted/live isolation, interrupted-arm recovery, inspection commands, frozen policy inference, and paired analysis. [JUnit receipt](benchmarks/development-v2/pytest.xml)

## V3 challenge follow-up

The original V2 fit decision stands. The V3 benchmark registered 150 distinct procedural development fixtures in four panels. Qwen verified 4 of 12 development tasks, with two successful families. Three requests ended at the completion limit and one HTTP 429 lacked usage. The existing run recorded 35,153 measured tokens across 39 requests and one unavailable request. V3 needed at least three successful families and complete usage before learning. The progression check stopped before learning, fit, or weighted evaluation, so there are no V3 live strategy effects to combine with the V2 analysis. [Challenge report](CHALLENGE_BENCHMARK_REPORT.md) · [V3 protocol](EXPERIMENTAL_PROTOCOL_V3.md)

The V2 negative-transfer review identified three transformation failures where the irrelevant arm supplied a Python stride recipe. Each failed arm skipped the fixture reader and returned the same incorrect list. All corresponding plain and relevant arms read the fixture and verified. The observed behavior provides evidence of a fixture-grounding failure under irrelevant exposure. The trace leaves the internal cause unresolved. [Negative transfer audit](NEGATIVE_TRANSFER_ANALYSIS.md)
