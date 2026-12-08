# Groq compatibility investigation

**7–8 December 2026, Asia/Kolkata.** All requests in this investigation used the confirmed Groq Free organization, the existing endpoint and on-demand serving. The prior native qualification checkpoints, frozen datasets, objective verifier and pinned smolagents checkout were preserved.

## Confirmed failure path

The prior AgentForge profile used `ToolCallingAgent`. Its model request includes `tools_to_call_from`, and the smolagents OpenAI adapter turns that into native `tools` with `tool_choice: required`. The pinned adapter serializes the generic `final_answer(answer: any)` as a string argument in JSON Schema. The benchmark's task instructions ask for a native JSON integer or array. Groq validates model-emitted tool arguments before AgentForge's objective scorer receives them.

The controlled GPT-OSS 20B probe declared a string parameter and asked for integer 5. Groq's private `failed_generation` field contained an integer in the `answer` slot and the error message carried a schema signal. With the same requested answer and an integer schema, Groq accepted the native call. This isolates a genuine transport schema mismatch for the original scalar failure. The raw generation was inspected in memory. The saved receipts retain types and known indicators only. [Sanitized provider probes](benchmarks/groq-compatibility-v1/provider-probes.jsonl)

Correcting the schema does not eliminate all tool-use errors. A typed 120B replay still produced a `tool_use_failed` response with a tool-choice signal. Its rejected generation mentioned `final_answer` and contained a list, and the wire schema declared an array. The exact internal parser rejection is unavailable. The typed Qwen transform replay did not reproduce its earlier failure. Both replay payloads declared `tool_choice: required` and low reasoning effort. The observed roles were system/user on the first request and system/user/assistant/user on the second. The pinned smolagents adapter represents the observation as text in user-role history. [Sanitized native replays](benchmarks/groq-compatibility-v1/native-replays.jsonl)

A separate GPT-OSS 20B text-mode replay reproduced HTTP 400 after emitting a length-truncated first response. Both sanitized requests had no native `tools` or `tool_choice`. The error fields did not identify an undeclared Python call, so no such cause is assigned. The result shows that removing native declarations reduces the original compatibility conflict while leaving provider-side output rejection possible. [Text rejection replay](benchmarks/groq-compatibility-v1/text-rejection-replay.json)

## Minimal diagnostic measurements

| Free GPT-OSS 20B request | Status | Verified probe result | Input / output tokens |
| --- | ---: | --- | ---: |
| Plain text | 200 | Passed | 78 / 18 |
| Strict JSON Schema response, no tools | 200 | Passed | 116 / 28 |
| Native echo function | 200 | Passed | 124 / 34 |
| Native final answer with conflicting schema | 400 | Rejected integer under string schema | Unknown |
| Native final answer with matching integer schema | 200 | Passed | 130 / 30 |

The five requests had a measured subtotal of 448 input + 110 output = **558 tokens**. The separate native replays had a measured subtotal of **3,951 tokens** and one unknown-usage rejection. The separate text replay had **519 measured tokens** and one unknown-usage rejection. On the controlled HTTP 400 the headers still reported 996 daily requests and 7,484 minute tokens remaining. After the matching native call they reported 995 and 7,373. In the 120B native rejection replay, the headers reported 998 requests and 5,657 tokens remaining. These observations distinguish model-output rejection from exhausted quota. Remaining requests and remaining tokens are different provider windows. Groq also documents separate limits that may apply to an organization. [Groq rate-limit headers](https://console.groq.com/docs/rate-limits)

Standalone structured output worked with tools omitted. Groq does not support that JSON Schema mode combined with native tool calls. The registered agent experiments do not inject a structured-response request into the tool loop. The Groq requests use the documented low reasoning setting and on-demand serving. GPT-OSS native models do not advertise parallel tool use. [Structured output compatibility](https://console.groq.com/docs/structured-outputs) · [Reasoning options](https://console.groq.com/docs/reasoning) · [Tool support](https://console.groq.com/docs/tool-use/overview)

## Implemented text-code profile

`--profile text-code` selects stock smolagents CodeAgent with a concise text prompt and no native API tool or structured-output declaration. Generated Python is interpreted locally through the upstream AST executor with an additional syntax, method and builtin allowlist. The only fixture capability is the current task's data and the only submission capability is the existing final-answer tool. Trusted decoding presents JSON as ordinary lists or dictionaries and CSV as rows; Python source fixtures remain text. The executor blocks imports, filesystem and network calls, eval/exec, arbitrary/reflection calls, and unapproved attributes. It limits action size and syntax, and charges each interpreter invocation, fixture read and answer submission against the existing tool budget. The interpreter is an in-process restriction and does not provide OS-level sandbox isolation. [Runner](src/agentforge/runner.py) · [Restricted executor](src/agentforge/guarded_python.py)

Known Groq HTTP 400 `tool_use_failed` responses now become rejected model actions with generic feedback. The existing stock action loop can continue, within the original model, action, tool, token and wall-time limits. This is not an extra provider retry. Rejected requests remain in the trace with unknown tokens. Access, configuration and other infrastructure failures are independently recorded. Actual 429s retain the separate bounded retry and checkpoint policy.

GPT-OSS 120B exercised this path in the live screen. On the twelfth task, a Python fixture, the fourth request received HTTP 400 `tool_use_failed` with 967 requests and 4,704 minute tokens remaining. The trace marked the action rejected, left usage unknown and recorded a fifth request with provider usage. The task ended as `invalid_model_action` and qualification continued to the next fixture.

The first smoke passed the synthetic Python calculation, cleaning and sorting, with CSV blocked in local execution. After making CSV rows directly available, all four tasks executed and submitted through local Python in one model request each. Three passed objective verification; CSV returned an incorrect value. The final smoke used **1,327 measured tokens** and sent no native tools. The initial smoke used **5,419 measured tokens**. Both are separate from qualification. [Initial smoke](benchmarks/groq-compatibility-v1/code-smoke.jsonl) · [Final smoke](benchmarks/groq-compatibility-v1/code-smoke-final.jsonl)

## Registered qualification and downstream gates

The [new registration](benchmarks/groq-compatibility-v1/plan.md) keeps the exact 36 validation tasks and qualification rules, including 15–29 successes, all six families, complete measured usage and absence of provider, budget, and truncation failures. It records the new text execution profile rather than combining its results with the previous native runs. Strategy identity now includes text execution mode, and the exposure command checks the matching qualification profile and restricted-executor source. The study uses one shared execution mode for plain, similarity and irrelevant-control arms.

Requests used temperature 0, seed 11 and low reasoning effort. Each task had at most four agent actions, five model requests, five metered tool calls, 256 completion tokens per request, 8,192 total tokens and a 35-second wall-time deadline. Tasks ran sequentially. The between-task pacer waited outside the task deadline, and each HTTP 429 could schedule one retry only within the remaining request and time limits. A checkpoint commits each task once and retains an interruption receipt with unknown usage when a process stops after beginning a task. Retrying an interrupted task would otherwise conceal requests that may already have reached the provider.

| Candidate | Verified / recorded | Successful families | Measured tokens (input / output) | Requests with unknown usage | Task p50 / p95 | Gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| GPT-OSS 20B | 3 / 6 (36 planned) | 3 / 6 | 4,729 (3,526 / 1,203) | 1 | 0.57 / 2.71 s | Incomplete, failed |
| Qwen 3.8 27B | 22 / 36 (61.1%) | 4 / 6 | 49,744 (37,253 / 12,491) | 10 | 1.04 / 6.79 s | Complete, failed |
| GPT-OSS 120B | 19 / 36 (52.8%) | 4 / 6 | 80,531 (64,891 / 15,640) | 2 | 1.77 / 5.15 s | Complete, failed |

Token figures are measured subtotals where usage is unknown. Latency is per executed task and excludes between-task pacing. The candidates have separate receipts, and the 20B sample is too small for a head-to-head comparison.

The GPT-OSS 20B text checkpoint stopped after six tasks. A JSON task exhausted the tool budget and hit a completion length limit. A later Python task reproduced a tool-use rejection with an empty native tool list. The checkpoint preserves the original runner digest. The model-output recovery handler was corrected prospectively before starting Qwen. [20B text checkpoint](runs/groq-text-code-20b-qualification/)

Qwen passed the numerical success-count range but had zero verified successes on CSV and JSON. Its family scores were cleaning 5/6, CSV 0/6, JSON 0/6, numeric 6/6, Python 5/6 and transform 6/6. Twenty-one responses finished at the output-length limit. The trial failure categories were eight provider errors, four tool-budget failures, one model-call budget failure and one max-step failure. Four bounded retries were recorded. All ten unmeasured calls were HTTP 429 `rate_limit_exceeded`, with `Retry-After` of 1–15 seconds. Their reported remaining counters spanned 950–993 daily requests and 4,053–6,266 minute tokens. The 429 responses confirm throttling. The captured counters alone do not identify which provider limit triggered it. [Qwen text checkpoint](runs/groq-text-code-qwen38-qualification/)

Every Qwen length-truncated response was on CSV (13) or JSON (8). The CSV action trace recorded 18 restricted-syntax errors. The JSON trace recorded six restricted-syntax errors and ten local interpreter errors. These observations distinguish local program validity and step exhaustion from provider throttling. Several faults can occur in one task, so the action counts do not sum to the trial failure counts.

GPT-OSS 120B also passed the numerical range. Its family scores were cleaning 6/6, CSV 0/6, JSON 0/6, numeric 6/6, Python 1/6 and transform 6/6. Of 101 requests, 23 finished at the length limit, one returned HTTP 429 with `Retry-After: 5`, and one returned the recoverable HTTP 400. The trial failure categories were 11 max-step failures, four tool-budget failures, one provider error and one invalid model action. Restricted-syntax errors occurred on Python (19 actions), CSV (13) and JSON (12). Local interpreter errors also occurred on JSON (10) and CSV (2). The first and last recorded response times were 14 minutes 38 seconds apart, including quota pacing. [120B text checkpoint](runs/groq-text-code-120b-qualification/)

## Strategy exposure and reliability gate

No tested configuration cleared qualification. The corrected profile therefore did not seed live strategy memory or open plain, similarity, or irrelevant-control arms. There is no estimate of strategy benefit, negative transfer or cost from these screens. Bayesian reliability, cost-aware ranking and strategy suppression remain gated by the preregistered live evidence threshold. That threshold requires complete matched blocks with measured usage and applies at the model, task-family and strategy level. [Live exposure evidence gate](benchmarks/groq-v1/evidence-gate.md)

The recorded outputs identify two separate limits for any future study design: completing valid restricted programs within the token and action budgets, and avoiding provider throttling while preserving a complete cost trace. Changing execution semantics or budgets would require a separately registered configuration and new qualification receipts.

## Reproduction

Only use the same confirmed Groq Free organization. The ignored project-root `.env` has owner-only permissions and accepts `GROQ_API_KEY` and `GROQ_FREE_TIER_CONFIRMED=1`. Keep the key out of command arguments and result files. From the project root, the bounded probes write new artifacts and will not overwrite the recorded probe files.

```sh
.venv-agentforge/bin/python benchmarks/groq-compatibility-v1/probe.py --output runs/groq-provider-probes-reproduction.jsonl
.venv-agentforge/bin/python benchmarks/groq-compatibility-v1/native_replay.py --output runs/groq-native-replay-reproduction.jsonl
.venv-agentforge/bin/python benchmarks/groq-compatibility-v1/smoke.py --output runs/code-smoke-reproduction.jsonl

.venv-agentforge/bin/agentforge run benchmarks/pilot-v1 runs/code-qualification-reproduction \
  --provider groq --model openai/gpt-oss-120b --model-revision groq-catalog-2026-12-07 \
  --qualification --profile text-code --allow-external
```

Use `--resume` with the same configuration and source digests for an interrupted qualification checkpoint. A changed executor or recovery implementation requires a new checkpoint. Do not replace existing trials.

## Verification

The AgentForge suite passed all 82 tests, including restricted syntax, Python/tool budgets, no native API tools in the text profile, unknown usage on rejected requests, bounded recovery, continuation after a rejected action, and checkpoint and profile isolation. The pinned upstream worktree remained clean at `d70f95ee6f03f670b05db903504b5d4c31d388c2`. Validation-only loading checked the existing dataset seal and confirmed six tasks per family. All three SQLite checkpoints passed integrity checks, matched their exports, and reproduced the published verifier outcomes and eligibility decisions. Held-out and confirmatory tasks were outside this run, and independent custody and evaluator review remain pending. [Automated test evidence](benchmarks/groq-compatibility-v1/pytest.xml)
