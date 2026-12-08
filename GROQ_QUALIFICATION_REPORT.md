# Groq Free qualification report

**7 December 2026, Asia/Kolkata.** Authenticated discovery confirmed all three registered candidates were visible to the user-confirmed Groq Free organization. Their validation runs stopped at Groq tool-use rejections. No candidate qualified.

## Credential and spending guard

The workspace `.env` is Git-ignored and owner-readable/writable only. Enter the credential after `GROQ_API_KEY=` in that file. In Groq Console, check the organization associated with the key under Billing. Once it is confirmed as **Free**, set `GROQ_FREE_TIER_CONFIRMED=1`. The same two settings may be supplied as environment variables. AgentForge reads dotenv data without executing it or interpolating values. The key stays out of CLI arguments, manifests and reports.

The only permitted Groq endpoint is `https://api.groq.com/openai/v1`. The adapter uses on-demand inference, only the reviewed Free-listed candidate IDs, and `--allow-external`. That flag does not attest billing tier. Groq distinguishes Free from Developer billing at the account level, and its model list cannot establish the key's billing tier. A non-Free account cannot satisfy this project's $0 restriction merely by selecting on-demand or by setting a local flag. Keep the organization on Free while the run is active. The adapter never upgrades the account or falls back to another provider. [Groq billing](https://console.groq.com/docs/billing-faqs) · [Serving tiers](https://console.groq.com/docs/service-tiers)

## Candidate selection

| Order | Documented Free-plan model | Selection rationale |
| --- | --- | --- |
| 1 | `openai/gpt-oss-20b` | Production model with reasoning, local function calling, JSON Schema capability and the catalog's higher reported throughput of the two GPT-OSS models. |
| 2 | `qwen/qwen3.8-27b` | Preview alternative with tunable reasoning, function calling and JSON Schema capability. |
| 3 | `openai/gpt-oss-120b` | Production reasoning and coding candidate with function calling and JSON Schema capability. Evaluate only if earlier candidates miss the gate and Free capacity remains. |

All three are publicly documented at 30 RPM, 1,000 RPD, 8,000 TPM and 200,000 TPD on the Free plan. Actual organization/project limits and visibility can differ. Remaining Free-listed entries are Canopy Labs Arabic and English speech models, Whisper Large V3 and Turbo, the two Llama Prompt Guard 2 sizes, and GPT-OSS-Safeguard 20B. Those specialized models are outside this qualification. [Supported models](https://console.groq.com/docs/models) · [Free rate limits](https://console.groq.com/docs/rate-limits) · [Tool support](https://console.groq.com/docs/tool-use/overview)

The exact tool loop is the existing calibrated smolagents profile. After the 20B diagnostic exposed a provider validation issue, the Groq adapter advertised the integer or array type already specified in the public task instructions. That wire-level correction applied prospectively to Qwen and 120B. The unsuccessful 20B receipt was retained. GPT-OSS and Qwen are candidates for their model-card reasoning, coding and formatting capabilities. This benchmark tests Python snippet-output reasoning, not general code generation. Groq's separate strict JSON Schema response mode does not combine with tool calling, so the run uses the existing local tools and unchanged objective verifier. The requested temperature is zero, seed is 11, reasoning effort is low, and the original completion-token cap stays in force. [Structured outputs](https://console.groq.com/docs/structured-outputs) · [Reasoning controls](https://console.groq.com/docs/reasoning) · [OpenAI compatibility](https://console.groq.com/docs/openai)

## Checkpointing and retry policy

The original registered 36 validation fixtures, success window **15–29**, family coverage, usage completeness and budget/provider failure rules are unchanged. Run manifests bind the model, original task order, profile, budgets and source hashes. SQLite records the task start and commits its outcome atomically. JSONL and reports are rebuilt from those committed outcomes. A resume skips completed tasks and requires the same manifest. If a previous process died mid-task, resume publishes an infrastructure failure with unknown usage and continues the remaining tasks. It does not silently rerun and replace the uncertain outcome.

Between tasks, rolling usage pacing leaves headroom for the documented 8K TPM. An HTTP 429 may trigger one bounded, in-budget retry per model action using the provider's `Retry-After` header. The retry counts against the original five-attempt cap and the task deadline. A rejected request without usage remains unmeasured, so a recovered response does not change the qualification completeness rule. A long reset pauses at a checkpoint. Authentication, access, payment and bad-request failures stop the current invocation. The run records only allowlisted error metadata and provider fingerprints when reported. Groq's public model IDs are serving aliases; a run label does not prove an immutable provider revision.

## Live qualification results

All three runs used the confirmed Free-plan key and on-demand serving. One successful authenticated model-list call preceded the screen. The attempts below are **partial checkpoints**, not 36-task accuracy estimates. The required complete measured usage and provider-error-free execution were already impossible after each rejection. The runner stopped rather than spending more Free quota on a run that could not qualify.

| Candidate | Trials recorded / planned | Verified among recorded | Measured input + output subtotal | Requests with unknown usage / attempts | Task p50 |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-OSS 20B | 1 / 36 | 0 | 1,039 + 26 | 1 / 2 | 1.05 s |
| Qwen 3.8 27B | 4 / 36 | 2 | 9,800 + 169 | 1 / 8 | 0.67 s |
| GPT-OSS 120B | 2 / 36 | 1 | 3,211 + 99 | 1 / 4 | 1.14 s |

- **GPT-OSS 20B** stopped at the CSV task after one successful tool-use response. The separate diagnostic reproduced an HTTP 400 `tool_use_failed` with `final_answer` and schema signals. The recorded qualification attempt predates the typed wire correction. This result cannot establish the model's task ability. [20B checkpoint](runs/groq-20b-qualification/) · [20B diagnostic](runs/groq-20b-compatibility-diagnostic.json)
- **Qwen 3.8 27B** verified CSV and cleaning, submitted an incorrect numeric answer, and stopped on a transformation HTTP 400 `tool_use_failed`. [Qwen checkpoint](runs/groq-qwen38-qualification/)
- **GPT-OSS 120B** verified CSV and stopped on a cleaning HTTP 400 `tool_use_failed`. Its separate diagnostic reproduced the provider code without enough detail to identify a schema mismatch. [120B checkpoint](runs/groq-120b-qualification/) · [120B diagnostic](runs/groq-120b-compatibility-diagnostic.json)

The registered screens recorded **14 inference attempts, 11 with measured usage**. Known consumption was **14,050 input + 294 output = 14,344 tokens**. Separate diagnostics added five attempts, three measured and two unmeasured, with a known subtotal of **3,164 input + 86 output = 3,250 tokens**. Neither subtotal imputes usage for rejected requests. The combined known consumption across both stages was **17,594 tokens**. No HTTP 429 occurred, so no live retry or quota resume was needed. The provider rejected tool output before the objective verifier could score it. The available evidence does not establish a general model ranking or explain the exact failure mode for both later candidates. No paid serving mode or paid account was used.

## Reproduction and remaining work

From the project root, after confirming the account is Free, discover the account-visible candidates, then qualify the first visible candidate in the registered order. The revision argument below identifies the provider catalog observation; keep it identical at resume and exposure.

```sh
.venv-agentforge/bin/agentforge groq-models --allow-external

.venv-agentforge/bin/agentforge run benchmarks/pilot-v1 runs/groq-20b-qualification \
  --provider groq --model openai/gpt-oss-20b --model-revision groq-catalog-2026-12-07 \
  --qualification --profile calibrated --allow-external
```

Repeat the identical run command with `--resume` after an interruption or quota cooldown. The three terminal provider failures remain in their original checkpoints. A fresh compatibility campaign needs a separate registered run, with the same task, scoring and budget gates. The registered order and stop conditions are in the [Groq validation plan](benchmarks/groq-v1/plan.md). All 68 automated tests passed, including credential refusal, rate accounting, pacing, checkpoint recovery and the original qualification decision. Offline tests exercised the checkpoint and retry code. The table above uses live provider responses only. [JUnit evidence](benchmarks/groq-v1/pytest.xml)
