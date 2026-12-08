# Baseline calibration report

**7 December 2026, Asia/Kolkata.** Apple Silicon MacBook Air M3, 8 GiB unified memory. The baseline still uses the unmodified smolagents checkout at `d70f95ee6f03f670b05db903504b5d4c31d388c2`. The pilot manifest and verifier source seals still match the published values.

## Historical failure analysis

Re-scoring reproduced the verdicts for all 18 historical trials. All 17 failures eventually submitted a final answer and were rejected by the strict verifier. The table covers every recorded historical trial. Its cells describe output and tool evidence. They do not infer private model reasoning beyond what the candidate supports.

| Task | 0.6B seed 11 | 0.6B seed 23 | 1.7B seed 11 |
| --- | --- | --- | --- |
| CSV group sum | Returned the first qualifying value and omitted the other | Summed all groups and added an equation wrapper | Computed the correct filtered sum and submitted an equation string |
| Cleaning, stable deduplication | Embedded the correct deduplicated list in a wrapper object | Embedded the correct deduplicated list in a wrapper object | Returned all entries, including duplicates |
| Numeric span | Returned the maximum itself | Returned the maximum itself | Returned the maximum itself after recovering from a combined reader/final call |
| Numeric sort | Returned an unsorted sequence in a wrapper object | Described the original, unsorted sequence as sorted inside an object | Returned the original order |
| JSON boolean count | Returned the total item count, including inactive items | Returned the total item count, including inactive items | Verified success |
| Python slice sum | Returned the first element only | Returned the first element only | Submitted the wrong scalar for the slice sum after recovering from a combined reader/final call |

Three failures were formatting-only. Fourteen had incorrect underlying content, sometimes with incompatible formatting as well. The observed patterns support operation or instruction-following mistakes. Available traces retain tool proposals, action errors, request accounting and submitted outputs, without raw intermediate rationale or historical request bodies. The traces cannot separate deliberate instruction disregard from misinterpretation, or establish a precise internal reason for every wrong value.

The two combined-call errors are explained by upstream's rule that a final answer must be the sole call in that action. Both recovered to accepted submissions and had independent correctness errors afterward. The evidence showed no historical budget exhaustion, provider interruption, corrupt fixture or verifier defect. The Python tasks ask for the output of fixed snippets, with no model-generated code or Python execution tool in the loop. [Original run artifacts](benchmarks/evidence/) · [Pinned agent loop](smolagents/src/smolagents/agents.py)

## Shared calibration and measured comparison

The [predeclared calibration plan](benchmarks/calibration-v1/plan.md) used the same six validation fixtures, seed 11, temperature zero, disabled thinking, 4,096 context and the existing action, token and deadline limits. The `calibrated` profile asks for the fixture reader and final answer in separate actions, an explicit check of task conditions and a bare JSON integer or array. `legacy` remains available. Both profiles use the same scorer, tools, budget and stock agent loop. Future memory comparisons can select the same profile for both arms. No fixture values or verifier results were added to its instructions.

| Completed 4K run | Verified | Measured input + output | Tokens per success | Trial p50 / p95 | Requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3 1.7B, legacy | 1/6 | 15,823 + 410 | 16,233 | 1.64 / 4.29 s | 14 |
| Qwen3 1.7B, calibrated | 1/6 | 14,909 + 321 | 15,230 | 1.33 / 1.89 s | 13 |

Both completed runs had complete provider usage. The calibrated profile used 1,003 fewer tokens in this ordered screen and verified the same JSON task. The earlier profile included a cold load while the calibrated run was warm. With six trials, p95 is the observed maximum. The profile did not meet the advance criterion of 3/6 verified successes and the latency difference cannot be assigned to the prompt. The calibrated profile was adequate for the separate mechanism demo. [Completed and interrupted calibration artifacts](benchmarks/calibration-v1/results-retry/)

## Local model feasibility

Before download the volume had 14.5 GiB available and the OS reported 38% system-wide memory free. The quantized Qwen3 4B tag required 2,497,293,931 bytes of weights and fits on disk. Around 11.2 GiB remained after the probe. The pinned Ollama digest is `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. The Ollama server used one loaded model and one concurrent request. [Model inventory](benchmarks/calibration-v1/model-inventory.json) · [Ollama model](https://ollama.com/library/qwen3:4b) · [Ollama context configuration](https://docs.ollama.com/context-length)

| Attempt | Observed resources and outcome |
| --- | --- |
| Initial 1.7B cold load at 4K | Swap grew from 5,152.12 to 5,747.94 MiB. The 512 MiB guard stopped the run before a scored trial. |
| 1.7B retry at 4K | Both profiles completed. The OS-reported free percentage stayed at or above 22% in samples from those runs. Ollama reported 1,451,533,270 bytes resident for the model, fully assigned to VRAM accounting on unified memory. |
| 4B at 4K | The overall campaign swap reading rose from 5,714.19 to 6,239.69 MiB. The guard stopped loading before a scored trial, with free percentage down to 10%. |
| Isolated 4B at 2K | The recorded readings went from 6,087.31 to 6,896.44 MiB swap used, with free percentage down to 14%. The guard stopped loading before a scored trial. |

The 4B model remains cached. Both 4B probes ended before any usable performance, latency or token measurements. This machine and workload did not clear the local operating guard in either probe. Memory and swap are system-wide samples with other host processes present. The readings cannot isolate total AgentForge RSS or prove failure on an otherwise idle machine. No existing models, Docker volumes or user files were removed. Model tags remain configurable, and a compatible HTTPS API can be selected explicitly using the existing environment credential. No external inference was used. [Cold-load interruption](benchmarks/calibration-v1/results/) · [2K feasibility trace](benchmarks/calibration-v1/feasibility-2k/)

## Confirmatory registration and reproduction

The [separate local registration](benchmarks/confirmatory-v1.registration.json) commits to 240 unseen fixtures across 24 new template IDs, six task families and three generation blocks. All families have equal task counts. Blocks contain 96, 72 and 72 tasks, so the final analysis must account for block sizes. The seed, fixtures, labels and builder are segregated in a permission-restricted local evaluator vault outside the distributed benchmark assets. The current runner uses the sealed pilot. The confirmatory release had no inference and still requires independent custody, validation of the evaluator and block-wise precision before confirmatory execution. Neither pilot-heldout fixtures nor their verifier were changed.

From the project root, start the workspace Ollama server as in the [README](README.md) and run the monitor into a new output directory.

```sh
.venv-agentforge/bin/python benchmarks/calibration-v1/run_local.py \
  --output runs/reproduce-calibration
```

For the separate 2K feasibility attempt, set `OLLAMA_CONTEXT_LENGTH=2048` when starting the server and add `--four-b-only`. The script preserves guard interruptions and partial artifacts. Run `uv run --locked --extra test pytest -q` for automated checks. The suite passed **44 tests**. [JUnit results](benchmarks/strategy-demo-v1/pytest.xml)

The next calibration decision is to use a compatible stronger model on a broader validation sample with sufficient success and failure headroom. Record matched warm/cold status and calibrate context and cost limits before selecting the final model.
