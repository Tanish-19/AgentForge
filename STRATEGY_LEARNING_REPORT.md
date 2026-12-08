# Strategy learning report

**7 December 2026, Asia/Kolkata.** AgentForge now captures verified or failed executions as bounded evidence and persists strategy candidates in SQLite. The same upstream agent runs both memory and plain execution. [Baseline calibration](BASELINE_CALIBRATION_REPORT.md)

## Architecture

The independent scorer supplies a verdict to the memory adapter. The adapter maps structured task metadata and observed failure codes to reviewed procedures in the deterministic `catalog-v1` extractor. The implementation validates evidence across successful, failed and unscorable-cost paths. It uses no generative extraction call. Consequently, it retrieves and reuses a catalog procedure supported by an execution. Open-ended discovery of novel strategies remains to be evaluated.

```mermaid
flowchart LR
  A["Pinned stock agent"] --> B["Outcome and structured trace"]
  B --> C["Independent scorer"]
  C --> D["Outcome capsule and catalog extractor"]
  D --> E[("SQLite strategies, executions and evidence")]
  E --> F["Lexical ranking with family and model filters"]
  F --> G["Optional strategy hint for a later task"]
  G --> A
```

| Schema v1 table | Stored fields and enforcement |
| --- | --- |
| `metadata` | Database scope. Schema version is SQLite `user_version`. Research writes use learning tasks. Validation demonstration uses an isolated demo database. The current memory interface gates held-out tasks. |
| `strategy` | Stable strategy ID, unique recipe key, reviewed description, family, applicability, limitations, extractor version and creation time. |
| `execution` | Stable execution ID, task reference, scoped split, allowlisted or hashed source model identity, time, verified outcome, allowlisted ordered action/tool/error and request-purpose capsule, aggregate measured input/output tokens, latency and retry counts. Missing measured costs remain null. |
| `evidence` | Source or exposure relation, foreign keys and unique strategy/execution pair. A transaction handles receipt, recipe deduplication and evidence insert. Replay of an identical receipt is idempotent. A conflicting receipt or evidence role is rejected. |

Historical successes, failures, usage count and cost totals derive from evidence. A recipe with only failed source evidence is a **hypothesis**. A recipe with a verified source is a **candidate**, with no reliability guarantee. An exposure count reflects subsequent supplied hints and is separate from source evidence. The lexical baseline uses Jaccard word overlap with deterministic ties and applies at most one recipe matching the task family, operation and model, with an independent successful source fixture. Read-only inspection and export preserve provenance, and a later ranking implementation can consume the same structured evidence.

The SQLite capture accepts reviewed text and structured vocabulary. It excludes fixture contents, submitted answers, raw conversations, tool payloads, arbitrary model messages, hidden verifier reference values and provider secrets. Benchmark trial files separately retain candidates for audit against the public validation fixtures. A caller using the low-level store directly remains responsible for supplying trusted scored executions.

## Live persistence and retrieval demonstration

The previously designated first JSON validation fixture supplied a verified source. The next distinct JSON validation fixture under the same template was executed plain and with one retrieved hint. Each command ran in a separate Python process. Model, budget, scorer, seed 11 and the `calibrated` profile were shared. Qwen3 1.7B was used because it passed the local resource screen.

**Sample candidate `d4b8f8e5ae4f160c623c423a`**

> Inspect the active boolean on each item. Count only items whose active flag is exactly true. Do not count inactive items or return their identifiers.

The stored candidate is scoped to the JSON count operation. Its provenance points to source execution `3e6b3ad71c81541baa5bd509b7fd4d2d`. The persisted record contains **two verified successes, zero failures, one exposure**, and **4,743 measured tokens** across its source and exposure records.

| Run | Verified outcome | Input + output tokens | Time |
| --- | --- | ---: | ---: |
| Source, memory capture | Pass | 2,302 + 39 | 4.061 s |
| Target, plain | Fail | 2,300 + 39 | 1.342 s |
| Same target, persisted hint | Pass | 2,366 + 36 | 0.962 s |

The observed target outcome improved from incorrect to correct with the hint, with 63 more recipient tokens. The separate source cost was 2,341 tokens, making source plus hinted target 4,743 tokens. The plain run remains an additional 2,339-token comparison. The order was fixed and this is one same-task pair. It demonstrates persistence, retrieval and hint delivery. It provides no causal or generalizable performance estimate. [Full demo artifacts](benchmarks/strategy-demo-v1/) · [SQLite evidence export](benchmarks/strategy-demo-v1/memory-export.json)

## Reproduction and tests

Start the local Ollama service as in the [README](README.md), with the cached 1.7B model. From the project root use a new output path and database.

```sh
mkdir -p runs
agentforge_model=(--model qwen3:1.7b --base-url http://127.0.0.1:11455/v1 --profile calibrated --model-seed 11)
agentforge_memory=(--memory-db runs/reproduce-strategy.sqlite --demo-memory)
.venv-agentforge/bin/agentforge run benchmarks/pilot-v1 runs/repro-source "${agentforge_model[@]}" \
  "${agentforge_memory[@]}" --memory-mode learn --task-id 1ed5ba0e61221bf9b6cfd33a
.venv-agentforge/bin/agentforge run benchmarks/pilot-v1 runs/repro-plain "${agentforge_model[@]}" \
  --task-id c79826ba524f96b5dd64852a
.venv-agentforge/bin/agentforge run benchmarks/pilot-v1 runs/repro-hinted "${agentforge_model[@]}" \
  "${agentforge_memory[@]}" --memory-mode retrieve --task-id c79826ba524f96b5dd64852a
.venv-agentforge/bin/agentforge memory inspect runs/reproduce-strategy.sqlite
.venv-agentforge/bin/agentforge memory search runs/reproduce-strategy.sqlite "count active items" --family json
.venv-agentforge/bin/agentforge memory export runs/reproduce-strategy.sqlite --output runs/reproduce-strategy.json
```

Automated results were **44 passed**. Checks include catalog selection, scope and model filters, restart reads in a separate process, duplicate receipts, conflict and rollback handling, failed-only hypotheses, formatting diagnosis, stable token provenance, projection of sensitive fields out of SQLite and prompt integration. [JUnit results](benchmarks/strategy-demo-v1/pytest.xml)

Before adding reliability or cost-aware ranking, freeze a calibrated recipient, broaden the procedural strategy extraction benchmark, and collect paired strategy exposures on learning tasks. Move the confirmatory release into independent custody before final evaluation. Use the persisted source and exposure records to test posterior calibration and later ranking without treating source success as an independent causal treatment effect.
