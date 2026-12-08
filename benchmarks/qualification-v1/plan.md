# Model qualification plan

Use 36 sealed pilot validation tasks. Select the first two instances per family for each of the three dataset seeds in manifest order. Keep the scorer, model seed 11, calibrated prompt and standard budget of four actions, five requests, five tools, 8,192 total token admission, 256 completion tokens per request and 35 seconds per task. Use one worker. Complete all 36 before evaluating qualification.

Advance a pinned profile only if it passes 15–29 of 36 tasks inclusive, has at least one verified success in each of six families, reports measured token usage on every attempted request, and incurs no provider failure, budget failure, truncation evidence or hardware-guard interruption. Report success by family, token totals and p50/p95 latency. The upper and lower bounds preserve room for both positive and negative effects. This is a validation screening criterion.

Probe the existing cached Qwen3 1.7B Q4_K_M model once with 2,048 context and a lower-memory Ollama configuration. Enable Flash Attention and q8_0 KV cache, disable the multi-user cache, and use one loaded model and one request at a time. Hold the prior 10% minimum OS-reported free memory and 512 MiB maximum swap growth. Stop at the first breach. Monitor actual backend residency and whether the request exceeds the context. The 4B Q4_K_M model already breached the guard at 4K and 2K. Do not repeat those loads. Smaller weight quantizations remain a possibility, subject to disk and independent accuracy checks, and are outside this probe.

A failed or incomplete local screen triggers the scripted evidence path pending approval for external API use. External execution is opt-in, with no automatic provider fallback. The pilot held-out and confirmatory datasets are outside this screen.
