# Validation calibration plan

Compare the first six frozen validation tasks in recorded order, one task per family, with seed 11. Compare Qwen3 1.7B legacy versus calibrated, then Qwen3 4B using the same calibrated profile. The 4B comparison is against the calibrated 1.7B profile. The recorded legacy 1.7B run provides a historical replication check. Keep the scorer, agent loop, model budget and one-model worker constant. Use a 4,096 token model window and temperature zero with thinking disabled for this screen.

The shared calibrated profile makes the input and final-answer contract explicit and asks the model to check the operation against the task before submitting. It applies equally to memory and no-memory runs. Prioritize strict verified success, with ties broken by measured total tokens per verified success and then warm latency. The development screen requires at least 3/6 correct, complete provider accounting, no provider or budget errors, and no task exceeding the existing deadline. A later diverse validation slice must confirm the choice before using it for research. This screen has no inferential claim.

For additional local weights, reserve at least 6 GiB of available disk before downloading. Use the quantized Qwen3 4B tag (~2.5 decimal GB of weights), one model at a time, one concurrent request and a 4K window. Abort local comparisons if sampled system-wide memory free falls below 10% or observed swap growth exceeds 512 MiB. Record load/offload, backend memory, free memory, swap and trial latency. These thresholds are local guardrails and do not represent universal model requirements. Use the configurable HTTPS profile as an alternative if local candidates cannot pass the gate. [Ollama Qwen3 4B](https://ollama.com/library/qwen3:4b) · [Ollama context length](https://docs.ollama.com/context-length)

For the mechanism demonstration, choose a successful validation source and the next distinct validation fixture of the same family/template in manifest order. Compare one plain and one hint-supplied execution using the selected calibration profile, same pinned model and seed. Report changed verdict and costs and record an exposure. The demonstration database is isolated from research memory.

## Feasibility follow-up

After the original 4K guard interrupted the 4B load before any scored result, allow one isolated 4B run at a 2,048-token context with the same stop thresholds and validation fixtures. This is a resource probe with a changed context and is outside the original matched-context comparison.
