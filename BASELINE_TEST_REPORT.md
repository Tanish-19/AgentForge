# Baseline test report

**Audit date** 7 December 2026, Asia/Kolkata  
**Upstream** Hugging Face smolagents `1.27.0.dev0`, commit `d70f95ee6f03f670b05db903504b5d4c31d388c2`  
**Host** Darwin arm64, macOS 27.2.1 build 26B131, user-reported MacBook Air M3 with 8 GB RAM  
**Python** Anaconda CPython 3.13.5 arm64. Upstream CI uses Python 3.10 and 3.12 on Linux.

## Environment setup

Created `.venv-audit` in the project root and installed the checkout editable. The initial sandboxed PyPI install failed at DNS resolution. The fallback venv inherited Anaconda site packages and used the installed setuptools to build the editable package. A subsequent approved PyPI operation installed optional test dependencies and both pytest plugins into the same venv. This is a mixed audit environment, so use the package snapshot to interpret the results. Use a clean locked arm64 Python 3.12 environment for future benchmark runs.

```sh
export UV_CACHE_DIR="$PWD/.audit-baseline/uv-cache"
uv venv --system-site-packages --python /opt/anaconda3/bin/python3 .venv-audit
.venv-audit/bin/python -m pip install --no-deps --no-build-isolation -e ./smolagents
```

The optional packages added for the broader run included pytest-datadir and pytest-timeout, MCP, toolkit, browser, Gradio, LiteLLM, telemetry instrumentation, Bedrock, Transformers, MLX, soundfile and the three remote sandbox SDKs. See [installed versions](.audit-baseline/installed-versions.txt). The initial environment inherited some Anaconda dependency conflicts. A separate clean venv, `.venv-audit-core`, was created with only the core and OpenAI extra. Its 35 installed packages passed `uv pip check`, and both scripted smoke tests passed again. See [clean package versions](.audit-baseline/core-versions.txt). There was no system-wide package installation.

## Upstream tests with installed base dependencies

Ran from `smolagents/`, with test plugins disabled and collection continuing where possible.

```sh
RUN_ALL= PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ../.venv-audit/bin/python -m pytest \
  -o addopts='' --continue-on-collection-errors -q -ra \
  --junitxml=../.audit-baseline/pytest.xml tests
```

| Passed | Failed | Skipped | Errors | Elapsed |
| ---: | ---: | ---: | ---: | ---: |
| 807 | 76 | 64 | 14 | 29.24 s |

Six errors occurred in module collection and eight in setup. Missing MCP and related collection imports blocked whole modules, and missing pytest-datadir prevented several image fixtures from initializing. Most failures had missing optional packages as the direct cause. Of the 64 skips, 55 were gated by `RUN_ALL`. See the [initial pytest output](.audit-baseline/pytest.log) and [JUnit XML](.audit-baseline/pytest.xml).

## Expanded dependency attempts

After installing optional packages, the broad suite collected many tests that the initial run could not reach. Two attempts (with and without a per-test timeout) aborted during `mlx_lm` import in `test_get_mlx_message_tricky_stop_sequence`. A Python timeout did not contain the native abort. These attempts produced no final count or JUnit report. [Expanded output](.audit-baseline/pytest-expanded.log), [bounded output](.audit-baseline/pytest-bounded.log).

## Broad upstream rerun with MLX excluded

The broad rerun excluded the two live MLX model cases and the mocked case that imports `mlx_lm`. Pytest completed with a 15-second test timeout and offline Hub and Transformers settings.

```sh
export UV_CACHE_DIR="$(cd .. && pwd)/.audit-baseline/uv-cache"
UV_OFFLINE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 LITELLM_LOCAL_MODEL_COST_MAP=True \
  RUN_ALL= PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ../.venv-audit/bin/python -m pytest \
  -o addopts='' -p pytest_datadir.plugin -p pytest_timeout --timeout=15 \
  --continue-on-collection-errors -q -ra -k 'not test_get_mlx_message and not MLXModel' \
  --junitxml=../.audit-baseline/pytest-recovery.xml tests
```

| Passed | Failed | Skipped | Deselected | Errors | Elapsed |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,002 | 19 | 66 | 3 | 0 | 145.84 s |

[Pytest output](.audit-baseline/pytest-recovery.log), [JUnit XML](.audit-baseline/pytest-recovery.xml). Failures in this run break down as follows.

| Count | Observable cause |
| ---: | --- |
| 7 | Five MCP stdio and two MCP HTTP transport tests timed out. The subprocess stderr showed `ModuleNotFoundError: mcp`, since the tests invoke `python` by name and the venv was missing from PATH. |
| 6 | Optional dependencies were missing. Four Wikipedia cases required Wikipedia-API, and two speech tool construction cases required Accelerate. |
| 3 | Transformers weights and tokenizers were absent from the offline cache. |
| 3 | One webpage test could not resolve Hugging Face. Two LiteLLM no-key tests received DNS failures in place of their expected authentication errors. |

Of the skips, 60 required `RUN_ALL` and six used other upstream skip conditions. Live cloud model and sandbox integration, browser workflows gated by the suite, external evaluation examples, and the three MLX cases remain unvalidated. The Docker client was present, but access to its daemon socket was denied in the shell sandbox. Mock-executor tests provide checks of API wiring only. No comparative benchmark was run.

## MCP integration rerun

Reran the five stdio cases and two loopback HTTP cases with the venv first on PATH and loopback binding permitted. All seven passed in 4.56 s. The focused result resolves the earlier setup failures without changing the broad run totals. [MCP output](.audit-baseline/pytest-mcp.log), [MCP JUnit XML](.audit-baseline/pytest-mcp.xml).

## Speech and public webpage rerun

Installed Accelerate and Wikipedia-API and reran two speech construction cases, four Wikipedia cases and the Hugging Face homepage case with network access. All seven passed in 12.19 s. Speech construction verifies class wiring only. [Dependency snapshot](.audit-baseline/installed-versions-after-recovery.txt), [rerun output](.audit-baseline/pytest-tools-retry.log), [rerun JUnit XML](.audit-baseline/pytest-tools-retry.xml).

Across the separate reruns, 14 of the 19 broad-run failures subsequently passed. Three local checkpoint-backed Transformers cases and two live LiteLLM authentication-error cases had no passing rerun. The 66 skips and three MLX exclusions remain part of the broad-run record.

## Targeted core regression tests

Reran the upstream memory, planning monitoring, OpenAI client configuration, local executor, tool validation and serialization modules with the expanded environment.

| Passed | Failed | Skipped | Errors | Elapsed |
| ---: | ---: | ---: | ---: | ---: |
| 502 | 0 | 2 | 0 | 18.95 s |

The two skips came from local interpreter tests whose optional modules were absent from `sys.modules`. These cases overlap the wider upstream runs. [Targeted output](.audit-baseline/pytest-core.log), [targeted JUnit XML](.audit-baseline/pytest-core.xml).

## Smoke tests

| Check | Result | Evidence |
| --- | --- | --- |
| `smolagent --help` | Pass | Editable install exposes the [CLI entry point and flags](.audit-baseline/cli-help.log). |
| `ToolCallingAgent` with scripted OpenAI transport | Pass | Native tool call multiplied 6 by 7, the second request contained the observation, and `final_answer` returned integer 42 after two requests. |
| `CodeAgent` with scripted OpenAI transport | Pass | Benign Python computed and printed 42, then the next action recovered the retained variable and returned integer 42. Two requests. |
| SQLite FTS5 | Pass | Created an FTS5 virtual table using Python’s SQLite 3.45.3. |

[Scripted smoke source](.audit-baseline/smoke.py) and [clean environment output](.audit-baseline/smoke-clean.log). Both used the real wrapper, SDK, agent loop and executions, with an in-process HTTP mock serving a scripted two-turn response. The token counts printed there were fixture metadata. The executable snippets used a fixed trusted arithmetic task.

## Live Ollama execution

An Ollama v0.40.21 release was unpacked under `.audit-baseline/ollama` after verifying SHA-256 against the GitHub release asset metadata. [Ollama v0.40.21](https://github.com/ollama/ollama/releases/tag/v0.40.21)

A temporary server used loopback port 11455, workspace model storage, one loaded model, one request at a time, 2,048 context and cloud disabled. The probe used `OpenAIModel` and `ToolCallingAgent` with three action steps, a 256-token per-request setting, temperature zero and retries disabled. Passing requires exactly one `lookup_color("sample")` call and exact `teal` from an accepted final answer.

| Model | Result | Evidence |
| --- | --- | --- |
| `qwen3:0.6b`, Q4_K_M, digest `7df6b6e09427a769808717c0a93cadc4ae99ed4eb8bf5ca557c90846becea435` | **Fail on strict task contract.** API and tool dispatch worked. | Called the lookup twice, used all three steps, and returned a prose answer mentioning teal through the fallback. State was `max_steps_error`. [Log](.audit-baseline/ollama-smoke.log), [model metadata](.audit-baseline/ollama-models.json). |
| Same model with `reasoning_effort="none"` | **Pass in the clean venv.** | Exactly one lookup with argument `sample`, exact output `teal`, state `success`. [Log](.audit-baseline/ollama-smoke-no-thinking.log). |
| `qwen3:1.7b` | **Could not execute.** | Model pull stopped because the workspace volume ran out of available space. The incomplete download was removed. [Pull log](.audit-baseline/ollama-pull-17b.log). |

The temporary server was stopped after each probe.

The successful run used the following settings from the AgentForge directory, with the already downloaded model. Run the probe in another shell from the same directory while the server is live.

```sh
OLLAMA_HOST=127.0.0.1:11455 OLLAMA_MODELS="$PWD/.audit-baseline/ollama/models" \
  OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_CONTEXT_LENGTH=2048 \
  OLLAMA_NO_CLOUD=1 .audit-baseline/ollama/ollama serve

OLLAMA_HOST=127.0.0.1:11455 AUDIT_REASONING_EFFORT=none \
  .venv-audit-core/bin/python .audit-baseline/ollama_smoke.py
```

[Live smoke source](.audit-baseline/ollama_smoke.py). This probe verifies wiring and one task outcome. Representative model quality, Apple Silicon peak memory, and comparative performance remain unmeasured.
