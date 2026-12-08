# AgentForge benchmark foundation report

**Measured on 7 December 2026, Asia/Kolkata.** Arm64 macOS 27.2.1, Anaconda CPython 3.13.5, Ollama 0.40.21, and the user-reported MacBook Air M3 with 8 GB unified memory. The nested smolagents checkout remains clean at `d70f95ee6f03f670b05db903504b5d4c31d388c2`.

## Implemented

| Path | Responsibility |
| --- | --- |
| [src/agentforge/tasks.py](src/agentforge/tasks.py) and [dataset.py](src/agentforge/dataset.py) | Six procedural families, disjoint split templates, deterministic seeds and IDs, seal verification and no-overwrite generation. |
| [src/agentforge/verifiers.py](src/agentforge/verifiers.py) | Independent deterministic scoring for all 18 templates. The agent receives only the instruction and a tool scoped to its fixture. |
| [src/agentforge/runner.py](src/agentforge/runner.py) and [budget.py](src/agentforge/budget.py) | Stock smolagents agent, provider and tool accounting, deadline/request limits, token provenance and structural traces. |
| [src/agentforge/results.py](src/agentforge/results.py) and [cli.py](src/agentforge/cli.py) | Typed score outcomes, primary efficiency metric, family and seed summaries, Rich progress and run artifacts. |
| [benchmarks/pilot-v1](benchmarks/pilot-v1/) | 72 learning, 72 validation and 72 held-out tasks, with manifest SHA-256 `79b8382c7446d0788568f6dd619acf1ecbe1389b1119867066c230deba8b3f4d`. Seed IDs are `101`, `203` and `307`. |
| [tests](tests/) and [benchmarks/evidence](benchmarks/evidence/) | Unit and scripted integration tests, JUnit output, and three live stock runs with per-task records. |
| [Architecture](AGENTFORGE_ARCHITECTURE.md), [roadmap](IMPLEMENTATION_ROADMAP.md) and [protocol](BENCHMARK_PROTOCOL.md) | Benchmark-first scope, later Bayesian strategy selection and cross-model transfer experiments. |

The dependency-locked environment passed `uv pip check` with 42 installed packages. There was no change to the system Python, upstream package source or the existing audit documents other than the requested architecture and roadmap updates.

## Automated verification

| Check | Result |
| --- | --- |
| Unit and CLI checks | 26 passed. Coverage includes all scoring templates, reproducible manifests, corruption rejection, holdout gate, budget and metrics. |
| Scripted integration | 4 passed. Upstream agent and OpenAI SDK ran against mocked responses. Covered provider inputs, final-answer scoring, fallback metering and rejection of a token overrun. |
| Combined pytest | 30 passed. [JUnit output](benchmarks/evidence/pytest.xml) |
| Dataset reproducibility | The frozen release passed seal and shard checks. Separate generations with common seeds were byte-identical in tests. |
| Stock reference | Clean commit and editable source verified during each CLI run. |

## Live Ollama validation smoke

The three runs reused the same six validation fixtures from dataset seed 101, one fixture per family. All used temperature zero, explicit thinking disabled, 4,096 context, at most four action steps, five model requests, five dispatched tools, 256 completion tokens per request, an 8,192-token task budget with estimated admission, and a 35-second cooperative deadline.

| Model and model seed | Verified | Measured input / output | Total tokens | Tokens per success | p50 / p95 trial time | Model / tool calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3 0.6B, 11 | 0/6 | 13,202 / 340 | 13,542 | Undefined | 0.73 / 4.65 s | 12 / 12 |
| Qwen3 0.6B, 23 | 0/6 | 13,206 / 357 | 13,563 | Undefined | 0.65 / 0.91 s | 12 / 12 |
| Qwen3 1.7B, 11 | 1/6 | 15,824 / 389 | 16,213 | 16,213 | 1.74 / 5.14 s | 14 / 16 |

All 38 model calls supplied provider token counts. Total learning cost was zero for these stock runs, so combined and evaluation totals are equal. Provider retries and AgentForge corrective retries were zero. The 1.7B trace records two upstream error-followup action steps. All 17 failed trials received `incorrect_answer`. Examples included prose around a correct scalar and outputs that preserved the original order of a list. The successful 1.7B case was the JSON count. Across the two 0.6B seeds all six task IDs failed twice, with 27,105 measured tokens combined.

Single-run descriptive 95% Wilson intervals were 0–39.0% for each 0.6B run and 3.0–56.4% for the 1.7B run. The two seeds reuse the same task IDs, so no pooled binomial interval was computed. The nearest-rank p95 in a six-task run is its maximum. The first run of each model includes cold loading, while the second 0.6B run was warm. These results establish live wiring and objectively scored behavior on a tiny validation slice. Held-out scores, statistical model differences and effectiveness of learning remain unmeasured. [NIST proportion intervals](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)

Evidence by run is available for [0.6B seed 11](benchmarks/evidence/ollama-validation-11/), [0.6B seed 23](benchmarks/evidence/ollama-validation-23/), [combined 0.6B](benchmarks/evidence/ollama-06b-combined.json) and [1.7B seed 11](benchmarks/evidence/ollama-17b-validation-11/). The [README](README.md) contains the setup, exact reproduction commands and pinned model digests.

## Storage inspection

The Data volume had **15.8 GiB available** before the model pull and **14.5 GiB available** after the 1.7B probe, using `df -Pk` and binary units. The prior [audit](BASELINE_TEST_REPORT.md) had recorded a model download failing with insufficient space. The available space had already recovered before this phase. Its earlier change cannot be attributed from the current snapshot.

| Storage consumer | Approximate allocated size before the 1.7B pull |
| --- | ---: |
| Home Library | 58 GiB |
| Docker Desktop `Docker.raw`, included under Home Library | 37 GiB allocated, 228 GiB apparent sparse size |
| Android SDK/storage under Home Library | 9.9 GiB |
| Home Library Application Support and Caches | 5.7 GiB and 5.3 GiB |
| Projects tree, including AgentForge | 18 GiB |
| Downloads | 7.6 GiB |
| AgentForge audit artifacts/cache and audit test venv | 2.6 GiB and 1.0 GiB |

These directory measurements overlap. With read access to Docker's local socket, Docker reported 20 images using 17.64 GB, 21 local volumes using 19.04 GB, 26 containers using 175.2 MB, and 128 build-cache records using 12.9 GB. These logical totals can share backing bytes and do not sum to the sparse image allocation. No Docker state was changed. The default `~/.ollama` directory used about 16 KiB and had no model manifests. The workspace cache held Qwen3 0.6B at the start and now holds both models. Ollama reported 522,653,767 bytes for the Q4_K_M 0.6B tag and 1,359,293,444 bytes for the Q4_K_M 1.7B tag. The 1.7B download succeeded in this phase. Ollama reported loaded model sizes of about 0.77 and 1.35 GiB at the 4,096-token context. Those backend figures do not measure peak host memory or swap. The temporary server was stopped and no user files, models, Docker volumes or existing projects were deleted. [Ollama runtime observations](benchmarks/evidence/ollama-runtime-observations.json)

## Open items and next phase

- The two local profiles show a floor effect on these strict tasks. Calibrate a more capable recipient and a bounded answer contract on validation only. Confirm the final baseline leaves room to measure both gains and negative transfer. Preserve all recorded pilot results and its frozen holdout.
- Budget admission uses an input estimate, per-call output limits and provider reconciliation. Test a model-specific tokenizer or upper bound and timeouts before relying on strict hard caps. Validate live external API accounting separately. Peak RSS, swap and thermal behavior still need a sustained pilot.
- The local held-out snapshot is integrity-checked and publicly reproducible. Register a larger, independently held final evaluation release before training policies or conducting comparative tests. Lock arm configurations with adequate template replication.
- After that gate, implement typed strategy extraction, SQLite exposures and similarity/random controls. Add Beta reliability, cost-aware ranking and donor transfer only after the same outcome and cost contracts pass across those controls.
