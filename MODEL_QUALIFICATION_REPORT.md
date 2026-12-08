# Model qualification report

**7 December 2026, Asia/Kolkata.** The lower-memory Qwen3 1.7B profile completed the guarded 36-task screen and verified 3/36. It did not qualify. Live strategy exposure remains gated on a qualified recipient.

## Registered screen

The [plan](benchmarks/qualification-v1/plan.md) selects the first two validation instances for each of six task families and each of three dataset seeds. It holds the agent, scorer, calibrated prompt, model seed, and task budgets constant. Qualification requires **15–29 successes out of 36**, a success in every family, complete measured usage, and zero provider, budget, context truncation, or resource-guard failures. That leaves both failure and success headroom for a later strategy comparison. The criteria were set before inference.

## Resource feasibility

The prior 4B Q4_K_M probes tripped the swap threshold at both 4,096 and 2,048 context. They were not repeated, and no model weights were downloaded or deleted. This screen reused cached Qwen3 1.7B Q4_K_M weights, with one loaded model, one concurrent request, 2,048 context, Flash Attention, q8_0 KV cache, and the multi-user prompt cache disabled. Smaller weight quantizations could reduce footprint further, but would need separate accuracy qualification. The available evidence does not justify another 4B load on this host. [Prior calibration](BASELINE_CALIBRATION_REPORT.md) · [Ollama memory and KV settings](https://docs.ollama.com/faq) · [Ollama context settings](https://docs.ollama.com/context-length)

| Resource measure | Observed |
| --- | ---: |
| Ollama model residency at 2,048 context | 1,106,750,995 bytes, about 1.03 GiB |
| Earlier same-model residency at 4,096 context | 1,451,533,270 bytes, about 1.35 GiB |
| KV cache reported by llama.cpp | 119 MiB, both K and V q8_0 |
| Lowest sampled OS-reported memory-free percentage | 21% |
| System-wide swap from preflight to sample maximum | 5,499.88 → 5,811.00 MiB, +311.12 MiB |
| Guard limits | Minimum 10% memory free and maximum 512 MiB swap growth |

The lower-memory settings together reduced reported model residency by about 329 MiB from the earlier observation. This was a bundled operational change, so the difference cannot be attributed to one setting. Ollama residency is not peak process RSS or total system demand. The monitor sampled the host about every 0.75 seconds and verified the live model digest and actual context. [Resource samples and run hashes](benchmarks/qualification-v1/local-17b.guard.json)

## Measured results

| Family | Verified / total |
| --- | ---: |
| CSV | 0 / 6 |
| Cleaning | 0 / 6 |
| Numeric | 0 / 6 |
| Transform | 0 / 6 |
| JSON | 3 / 6 |
| Python | 0 / 6 |

The run used **83,286 input + 1,735 output tokens** across 73 calls, or **28,340.3 tokens per verified success**. Task p50 was 1.18 seconds and p95 was 2.02 seconds. Usage was measured on every request. The largest recorded input plus output was 1,259 tokens; the backend recorded no context truncation. All 33 failures were independently scored as incorrect answers. Output patterns were consistent with reasoning or instruction-following errors. One upstream error-followup step was recorded. Provider retries, provider failures and budget failures were zero. No comparison across quantizations was conducted, so this screen cannot determine whether KV quantization affected accuracy. [Run summary](benchmarks/qualification-v1/local-17b/summary.json) · [Verified decision](benchmarks/qualification-v1/local-17b/verified-decision.json)

## Hybrid model configuration

Select an explicit provider. The same metering, verifier and qualification logic apply to each. There is no automatic fallback between providers.

| Provider | Configuration |
| --- | --- |
| `ollama` | Local HTTP loopback base ending in `/v1`, exact installed tag and optional digest. No user credential. Pin the model revision for reproducibility. Qualification requires the registered 2,048 context and an independently verified resource sidecar. |
| `openai` | Defaults to `https://api.openai.com/v1`. Set `AGENTFORGE_API_KEY` or `OPENAI_API_KEY` in the execution environment. Use a model with Chat Completions tool calls, compatible request parameters and usage accounting. |
| `openai-compatible` | Supply the provider’s HTTPS `/v1` base, model ID and `AGENTFORGE_API_KEY`. The endpoint must support Chat Completions, tool calls and prompt/completion usage. Choose `--output-parameter max_completion_tokens` if needed. Use `--omit-seed` when the backend rejects the seed parameter. |
 
Both external profiles require `--allow-external` on the invocation. Use it only after explicit approval for paid work and pass a pinned `--model-revision` for qualification. CLI model options can also come from `AGENTFORGE_PROVIDER`, `AGENTFORGE_MODEL`, `AGENTFORGE_BASE_URL` and `AGENTFORGE_MODEL_REVISION`. Credentials are read from the environment, omitted from artifacts and stripped from model candidate and handled error output. The client disables network redirects, ambient proxies, SDK retries and automatic fallback. Native vendor protocols are outside this adapter; a provider needs a compatible Chat Completions endpoint. The external setup has automated coverage only. No credentials were available in the execution environment and no external inference was attempted.

## Reproduction

Start the cached local Ollama binary from the project root. Leave the worker idle before starting the guarded command. Use a new result path.

```sh
OLLAMA_HOST=127.0.0.1:11455 OLLAMA_MODELS="$PWD/.audit-baseline/ollama/models" \
  OLLAMA_NO_CLOUD=1 OLLAMA_CONTEXT_LENGTH=2048 OLLAMA_NUM_PARALLEL=1 \
  OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 \
  OLLAMA_MULTIUSER_CACHE=0 .audit-baseline/ollama/ollama serve

.venv-agentforge/bin/python benchmarks/qualification-v1/run_guarded.py runs/qualification-reproduction
```

An approved external qualification uses `agentforge run benchmarks/pilot-v1 OUTPUT --qualification --profile calibrated --provider openai --model MODEL --model-revision REVISION --allow-external`. Substitute `openai-compatible` and `--base-url` for another compatible endpoint. Set credentials in the environment only. The registered budget permits at most 180 request attempts across 36 tasks, with 256 completion tokens per request. This is a workload cap and does not establish a dollar cap. Choose an explicit spending limit with the provider before enabling the run.

The locked suite passed **57 tests**. Independent custody and evaluator review remain pending for the separate confirmatory release. The frozen pilot held-out and confirmatory data were not used for model selection. The next live step needs approval for a named provider/model and a spending limit. [Test results](benchmarks/exposure-v1/final-pytest.xml)
