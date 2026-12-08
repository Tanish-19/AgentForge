# CSV and JSON failure analysis

The two original Groq text-code qualifications recorded 24 failed CSV and JSON trials across Qwen 3.8 27B and GPT-OSS 120B. In every one, the trace recorded zero `final_answer` dispatches. The original interpreter correctly handled all 12 distinct CSV and JSON fixtures when given valid scripted programs. The audited runner uses the same fixture reader, restricted AST interpreter, answer tool and independent verifier for both models.

## What the historical receipts establish

The original traces retain action types, rejection categories, successful tool dispatches and metering. They did not retain generated source, the returned fixture payload or a reasoning-token breakdown. The task contract and actual verifier inputs were inspected offline. The table gives the candidate Python type and objective verdict for each historical trial. It omits candidate values. The task receipt alone cannot identify the precise offending expression for each restriction error.

- CSV inputs are stored as strings in the frozen task records and decoded by trusted `csv.reader` using an in-memory string buffer. Row 0 is the header. No tool exposes a file name or accepts a path. The live CodeAgent has no authorized imports and no filesystem, network or general Python evaluation capability.
- The validation JSON document decodes to a dictionary with an `items` list. Each item has an integer ID and a Boolean `active`. A program must index the root key before iterating. There is no reason to reopen or parse a JSON file.
- The CSV instruction asks for a native Python integer computed over the units cells of group A. The JSON instruction asks for the count of true flags. The unchanged verifier receives the task fixture and submitted value. It checks independently calculated typed equality. The historical str/list/null candidates were fallback values or absent outputs, following zero final submissions. The traces do not support a primary verifier-formatting defect.
- Each interpreter action and each fixture read or final submission count toward the five-tool cap. Repeated invalid programs can exhaust actions or consume the remaining tool budget. The historical pattern begins before fixture access in all six Qwen CSV trials and four 120B CSV trials. Both models reached the fixture on every JSON trial, then hit syntax or interpreter failures and never dispatched a final answer.

### Qwen 3.8 27B

Each token cell is the provider-measured input/output subtotal. An HTTP 429 contributes an unknown usage entry in addition to any displayed subtotal.

[Original qualification receipts](runs/groq-text-code-qwen38-qualification/trials.jsonl)

| Validation ID | Seed | Family | Terminal category | Syntax / interpreter errors | Fixture reads / submissions | Length stops | HTTP 429 | Measured I/O | Candidate type / verified |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `018fc7fdfb1a9e32e8600bf0` | 101 | csv | `max_steps` | 3 / 0 | 0 / 0 | 3 | 0 | 3343 / 1109 | str / no |
| `1ed5ba0e61221bf9b6cfd33a` | 101 | json | `tool_call_budget` | 1 / 2 | 1 / 0 | 1 | 0 | 1820 / 668 | list / no |
| `4431eaad6b9cc47af3471de6` | 101 | csv | `provider_error` | 3 / 0 | 0 / 0 | 2 | 1 | 2447 / 853 | list / no |
| `c79826ba524f96b5dd64852a` | 101 | json | `provider_error` | 1 / 1 | 1 / 0 | 2 | 1 | 1820 / 668 | list / no |
| `5950962bf4791e6d5ba385c9` | 203 | csv | `model_call_budget` | 3 / 0 | 0 / 0 | 2 | 1 | 2447 / 853 | list / no |
| `5b50fd5fac92a55253299193` | 203 | json | `tool_call_budget` | 1 / 2 | 1 / 0 | 1 | 0 | 1820 / 668 | list / no |
| `e08238b5242dba4052674807` | 203 | csv | `provider_error` | 3 / 0 | 0 / 0 | 2 | 1 | 2447 / 853 | list / no |
| `64430b8b2927026d5a83f5e8` | 203 | json | `tool_call_budget` | 1 / 2 | 1 / 0 | 1 | 0 | 1820 / 668 | list / no |
| `9e52cb5b667cfbc7920367d3` | 307 | csv | `provider_error` | 3 / 0 | 0 / 0 | 2 | 1 | 2447 / 853 | list / no |
| `cdb945cbb78343e96f246f6e` | 307 | json | `provider_error` | 1 / 1 | 1 / 0 | 2 | 1 | 1820 / 668 | list / no |
| `c62cd81ff2a7ac60ef7515b7` | 307 | csv | `provider_error` | 3 / 0 | 0 / 0 | 2 | 1 | 2464 / 851 | list / no |
| `141bdc77593ca3c7b344ebf1` | 307 | json | `tool_call_budget` | 1 / 2 | 1 / 0 | 1 | 0 | 1820 / 668 | list / no |

### GPT-OSS 120B

Each token cell is the provider-measured input/output subtotal. An HTTP 429 contributes an unknown usage entry in addition to any displayed subtotal.

[Original qualification receipts](runs/groq-text-code-120b-qualification/trials.jsonl)

| Validation ID | Seed | Family | Terminal category | Syntax / interpreter errors | Fixture reads / submissions | Length stops | HTTP 429 | Measured I/O | Candidate type / verified |
| --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `018fc7fdfb1a9e32e8600bf0` | 101 | csv | `max_steps` | 3 / 0 | 0 / 0 | 1 | 0 | 3516 / 896 | str / no |
| `1ed5ba0e61221bf9b6cfd33a` | 101 | json | `tool_call_budget` | 2 / 2 | 1 / 0 | 0 | 0 | 2254 / 555 | list / no |
| `4431eaad6b9cc47af3471de6` | 101 | csv | `max_steps` | 2 / 0 | 0 / 0 | 2 | 0 | 3261 / 898 | str / no |
| `c79826ba524f96b5dd64852a` | 101 | json | `max_steps` | 3 / 1 | 1 / 0 | 1 | 0 | 3151 / 905 | str / no |
| `5950962bf4791e6d5ba385c9` | 203 | csv | `max_steps` | 2 / 0 | 0 / 0 | 2 | 0 | 3040 / 912 | str / no |
| `5b50fd5fac92a55253299193` | 203 | json | `tool_call_budget` | 1 / 2 | 2 / 0 | 0 | 0 | 1360 / 374 | NoneType / no |
| `e08238b5242dba4052674807` | 203 | csv | `max_steps` | 2 / 1 | 1 / 0 | 2 | 0 | 3521 / 888 | str / no |
| `64430b8b2927026d5a83f5e8` | 203 | json | `tool_call_budget` | 1 / 2 | 2 / 0 | 0 | 0 | 2265 / 624 | list / no |
| `9e52cb5b667cfbc7920367d3` | 307 | csv | `max_steps` | 2 / 1 | 1 / 0 | 2 | 0 | 3909 / 854 | str / no |
| `cdb945cbb78343e96f246f6e` | 307 | json | `tool_call_budget` | 2 / 2 | 1 / 0 | 0 | 0 | 2254 / 555 | list / no |
| `c62cd81ff2a7ac60ef7515b7` | 307 | csv | `max_steps` | 2 / 0 | 0 / 0 | 2 | 0 | 3073 / 979 | str / no |
| `141bdc77593ca3c7b344ebf1` | 307 | json | `max_steps` | 3 / 1 | 1 / 0 | 0 | 0 | 3131 / 729 | str / no |

## Scripted reproduction

The deterministic reproduction ran 12 tasks under each of the original and revised profiles. It used a one-block program that filters CSV rows by group and converts the units cell before addition. The JSON procedure indexes the root list and counts explicit Python `True` values. All 24 scripted executions verified, used one scripted call, and dispatched exactly the interpreter, fixture reader and final tool. The scripted responses are procedural and consume fixture data at runtime. The code and prompt contain no expected answer. The sandbox regression cases still reject imports, file access, reflection, dynamic call aliases and oversized operations. [Scripted runner tests](tests/test_text_code_agent.py)

## Live Qwen diagnostics

| Profile | CSV result | JSON result | Requests with measured usage | Measured tokens | Unavailable requests |
| --- | --- | --- | ---: | ---: | ---: |
| Original text-code, low reasoning | Max steps, 3 length stops | Provider error, two 429s | 5 | 4,452 | 2 |
| Text-code v2, reasoning disabled | Submitted wrong integer | Submitted wrong integer | 3 | 1,061 | 0 |
| Text-code v3, reasoning disabled and schema hint | Verified | Verified | 2 | 574 | 0 |

The old Qwen CSV replay generated `header.index(...)`, which the guard does not expose, and then attempted `range`, which is also unavailable in this restricted executor. Three length stops consumed 227/256, 256/256 and 256/256 completion tokens as reasoning. The JSON replay received two 429s and produced no code. Those rejections carry no reported usage. In the original full historical qualifications, measured truncation and missing provider usage are separate failures. The old baseline does not permit reconstructing the reasoning split retrospectively.

V2 retained the sandbox and shortened the shared read/submit contract. It explicitly selected Qwen's documented no-reasoning mode while keeping the 256-token completion cap. The v2 CSV program used the wrong column positions. The first v2 JSON program treated the root dictionary as a list and produced an interpreter error. Its follow-up treated items as indexed rows and submitted the wrong count. V3 adds only the CSV header positions or JSON keys and value types, derived from the same readable fixture. Both v3 probes generated valid code, executed locally and verified on the first request. Provider usage reported 245 input and 44 output tokens for CSV, and 245 input and 40 output for JSON. Neither v3 response reported a reasoning-token detail, so the field remained absent. The no-reasoning setting is recorded separately. A missing closing action tag in raw code captures is expected when the server stops on that delimiter. The stock agent reconstructs it; use the provider finish reason for truncation. [Groq reasoning modes](https://console.groq.com/docs/reasoning) · [Registration and probe](benchmarks/groq-csv-json-v2/plan.md)

The diagnostic replay reused two earlier validation fixtures and ran at a fixed order. It isolates observed coding and transport failures, with no estimate of generalization or independent causal effect from changing the reasoning setting. Tagged Python is deliberately captured by the small probe only. Campaign traces keep structural diagnostics and any provider-reported reasoning count, with no raw provider error body. Missing usage remains unknown and continues to fail qualification.

## Fresh 36-task Qwen qualification

| Metric | Text-code v3 |
| --- | --- |
| Verified | 30/36 |
| Family coverage | CSV 6/6, JSON 6/6, cleaning 6/6, numeric 6/6, transform 6/6, Python 0/6 |
| Usage | 10,530 input + 1,704 output = 12,234 measured tokens across all 42 requests |
| Per-task latency | p50 0.257 s, p95 0.923 s, excluding between-task pacing |
| Provider retries, unavailable usage, length stops, budget failures | 0 each |
| Unchanged qualification gate | Failed, with 30 successes above the 29 ceiling and no Python success |

Each Python task submitted an incorrect integer without dispatching a fixture read. None was a formatting-only failure. The meter and verifier show direct submission without evidence of observing the snippet. The campaign does not retain generated Python or hidden reasoning, so the mechanism behind the unsupported answers is unresolved. This is a read-before-answer failure on a separate task family. CSV and JSON passed the targeted correction without a sandbox permission change. The old and new configurations share fixtures and differ in both prompt and reasoning behavior. The scores are validation observations for the respective profiles. [V3 qualification checkpoint](runs/groq-qwen-text-code-v3-qualification/)

The completed checkpoint passed SQLite integrity and export checks. Reapplying the unchanged scorer and gate reproduced every success flag and the qualification decision. Live exposure was gated by this decision. The provider stayed on the confirmed Free plan, with no quota purchase or local-model download. The full AgentForge suite passed 96 tests with zero failures and skips. [Test receipt](benchmarks/groq-csv-json-v2/pytest.xml)

## Reproduction

From the project root, use fresh output paths for live diagnostics and the checkpoint. The live commands require the existing Free-plan credential confirmation.

```sh
.venv-agentforge/bin/python -m pytest -q tests/test_text_code_agent.py
.venv-agentforge/bin/python benchmarks/groq-csv-json-v2/probe.py runs/qwen-v3-reproduction.jsonl --v3
.venv-agentforge/bin/agentforge run benchmarks/pilot-v1 runs/qwen-v3-screen-reproduction \
  --provider groq --model qwen/qwen3.8-27b --model-revision groq-catalog-2026-12-07 \
  --qualification --profile text-code-v3 --allow-external
```
