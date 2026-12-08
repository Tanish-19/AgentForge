# AgentForge challenge benchmark V3

V3 is a separate procedural development suite with four disjoint panels and 150 fixtures. It retains Groq's `qwen/qwen3.8-27b` and the pinned stock CodeAgent executor. The challenge requires combining several operations before submitting a typed result. There is no direct answer lookup in the model loop.

| Family | Task operations |
| --- | --- |
| CSV | Filter active records by zone, group signed ledger amounts by SKU, apply a group threshold and order the keys. |
| Cleaning | Filter batches, normalize both input and exclusion labels, deduplicate across batches and apply ordering. |
| Numeric | Filter enabled rows, compute signed balances, threshold, rank and sum selected values. |
| Transform | Join two logical tables, calculate a margin, filter and sort by score with a key tie break. |
| JSON | Traverse nested sites and events, check statuses, join with a reference catalog and sum eligible offsets. |
| Python | Trace a sliced loop with branches, index-dependent accumulator updates and signed arithmetic. |

The fixtures are bounded strings or JSON objects. Cross-table tasks use named logical input components inside one fixture. They involve no additional filesystem or network tool. Each phase has distinct template names and distinct seeds. Four variants vary rules, parameters and output ordering while sharing operations intentionally to permit transfer tests. The deterministic verifier computes a typed result outside the agent loop, using separately written reference calculations. It does not execute generated Python or expose reference data to the model. The Python oracle parses only the trusted fixture’s list literal and computes the loop result from the registered parameters. The V1/V2 verifier sources and frozen datasets remain intact.

```mermaid
flowchart LR
    D[Registered development fixtures] --> G{Difficulty and instrumentation gate}
    G --> L[Distinct learning tasks]
    L --> P[Verified answer-free procedure pool]
    P --> F[Three matched fit arms]
    F --> S[(Frozen paired evidence)]
    S --> E{Weighted activation}
    E --> H[Separate five-arm evaluation]
```

The full suite passed 118 tests. The offline challenge tests checked all 12 development tasks and a case from every registered template against independently written restricted Python programs. They also tested deterministic panels, strict typing, matched hint length, resume and rejection of scripted receipts from the live pipeline. This verifies that all six challenge families are expressible within the existing sandbox and task budgets. Scripted execution is an engineering check, outside the live evidence store. [JUnit receipt](benchmarks/challenge-v3/pytest.xml)

## Reproduction

```sh
.venv-agentforge/bin/agentforge study-v3 verify-registration
.venv-agentforge/bin/python -m pytest -q tests/test_challenge_v3.py
.venv-agentforge/bin/agentforge study-v3 run development runs/reproduce-challenge-v3 --allow-external
.venv-agentforge/bin/agentforge study-v3 run learning runs/reproduce-challenge-v3 --allow-external
.venv-agentforge/bin/agentforge study-v3 run fit runs/reproduce-challenge-v3 --allow-external
.venv-agentforge/bin/agentforge study-v3 run fit-results runs/reproduce-challenge-v3
.venv-agentforge/bin/agentforge study-v3 run evaluation runs/reproduce-challenge-v3 --allow-external
```

The CLI checks each prospective gate before provider access. Use `--resume` on an interrupted stage with its existing campaign directory. The evidence database is created only after reconciling the completed fit receipts. The fitting commands use the confirmed Groq Free plan at $0. Independent custody and evaluator review remain pending. [V3 protocol](EXPERIMENTAL_PROTOCOL_V3.md) · [Frozen registration](benchmarks/challenge-v3/registration.json) · [Generator and oracles](src/agentforge/challenge_cases.py)

## Live Qwen development results

Qwen verified **4/12** challenge tasks, compared with 36/36 on the simpler V2 capability panel. The panels assess different templates and tasks. This comparison describes their observed difficulty under the same model profile and runtime limits.

| Family | Verified | Other outcomes |
| --- | ---: | --- |
| CSV | 2/2 | Both recovered from one restricted-syntax rejection |
| Cleaning | 0/2 | One maximum-step failure and one model-call budget failure |
| Numeric | 0/2 | Two maximum-step failures |
| Transformation | 0/2 | Two maximum-step failures |
| JSON | 0/2 | Two objectively incorrect submissions |
| Python | 2/2 | Both completed in one request |

The development run made 40 requests, with **28,841 input and 6,312 output tokens measured across 39 requests**. This is a 35,153-token measured subtotal. One HTTP 429 had unavailable usage, so total cost and tokens per success are undefined. It was retried once under the existing request policy. The receipt advertised a four-second retry and 4,669 remaining tokens in the reported quota counter. The counter does not identify the specific limit that caused the 429. Three completions ended at the length cap. Per-task wall time p50 was 1.850 s and p95 was 6.018 s. The first and last responses were 371 seconds apart, including pacing.

The outcome traces separately recorded ten restricted-syntax and sixteen local interpreter errors. Transformation contributed eight syntax rejections. Numeric contributed eight interpreter errors. They are action counts, so several may belong to one attempt. The raw model programs are absent from the normal trace. The tests demonstrate valid compatible programs, while the live receipts establish that Qwen did not consistently generate them within the registered budget. [Development checkpoint](runs/challenge-v3-qwen/development/)

## Progression and integrity

The only successful families were CSV and Python, below the required three. The missing-usage response also independently failed development eligibility. The CLI rejected the learning stage before provider access. The learning, fitting, five-arm evaluation, and conditional cross-model study therefore have no V3 live results.

The first downstream read exposed a receipt field collision. The checkpoint's arm schedule uses the key `plan`, which also appeared as a billing-plan label in the registration. The receipt reader now compares the arm schedule and separately checks the registration-bound provider and spending settings. The source-only addendum binds the original and corrected receipt reader. The panel hashes, inference settings, gate and all live receipts stayed fixed. [Receipt reader addendum](benchmarks/challenge-v3/receipt-addendum.json)
