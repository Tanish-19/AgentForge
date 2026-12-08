# smolagents repository audit

Audited on 7 December 2026 against Hugging Face smolagents `1.27.0.dev0` at commit `d70f95ee6f03f670b05db903504b5d4c31d388c2`. The checkout is the nested [smolagents directory](smolagents/), with its own Git history and Hugging Face remote. The test results and evidence limits are in [Baseline test report](BASELINE_TEST_REPORT.md).

## Repository map

| Area | Ownership and purpose |
| --- | --- |
| [Core package](smolagents/src/smolagents/) | `agents.py` runs the agent loop. `models.py` normalizes provider calls and messages. `memory.py` holds steps and callbacks. `monitoring.py` handles logs, timing and usage. |
| Tools and data | `tools.py`, `default_tools.py`, `mcp_client.py` and `tool_validation.py` cover registration, adapters and validation. `agent_types.py` adapts text, image and audio. `serialization.py` handles transfer across executor boundaries. |
| Execution | `local_python_executor.py` implements an AST interpreter. `remote_executors.py` wraps the Docker, E2B, Modal and Blaxel backends. Three prompt YAML files distinguish JSON tool calling, free-form Python and structured Python. |
| Interfaces | `cli.py` supplies `smolagent`, `vision_web_browser.py` supplies `webagent`, and `gradio_ui.py` renders streamed chat and execution. |
| [Examples](smolagents/examples/) and [docs](smolagents/docs/) | Guided tour, lifecycle and safety docs, RAG, plan customization, delegation, multiple providers, sandboxing, SQL, browser, async/server demos and evaluation scripts. The async demo runs the synchronous agent in a thread. |
| [Tests](smolagents/tests/) and [CI](smolagents/.github/workflows/) | Unit and integration coverage across package surfaces, optional provider/service checks, docs snippets, lint, publishing, docs builds and secret scanning. Fixtures patch initialization to quiet logs. |
| Packaging and deployment | [pyproject.toml](smolagents/pyproject.toml) defines setuptools, package data, extras and entry points. The root Dockerfile packages the CLI on Python 3.12 slim. `e2b.toml` is separate sandbox configuration. |

## Execution and planning

```mermaid
flowchart LR
    A["run(task)"] --> B["TaskStep + prompt + state"]
    B --> C{"Planning due?"}
    C -->|Yes| D["Model call → PlanningStep"]
    C -->|No| E["Model call → action"]
    D --> E
    E --> F["Python executor or tool dispatcher"]
    F --> G["ActionStep + observation or error"]
    G --> H{"Final answer accepted?"}
    H -->|Yes| I["FinalAnswerStep"]
    H -->|No, steps remain| C
    H -->|No, limit reached| J["Fallback model call"]
    J --> I
```

- [MultiStepAgent](smolagents/src/smolagents/agents.py) builds messages from the current system prompt and step history. Additions to the action history feed subsequent model calls. `run(stream=True)` exposes events through a generator. A completed non-streaming run can return `RunResult` with output, step dictionaries, state, timing and usage. An engine state of `success` means the loop accepted an answer.
- Optional `planning_interval` schedules planning at step 1 and every interval afterward. The initial plan uses task and available capabilities. Later calls use summarized current history and a remaining-step hint. Jinja templates and typed step callbacks support customization. The scheduling cadence is configuration-driven, with no outcome-based policy across sessions.
- Use `final_answer_checks` for application checks that can safely feed feedback into the loop. Rejection becomes an action error. A max-steps exit invokes a separate fallback model request and returns its output with `max_steps_error` in the full result. Any acceptance gate must score that path independently. The replan hint reads the instance-level `max_steps` even when a run-level override changes the loop limit.
- Meter the provider boundary for budgets. Planning, fallback and child calls need explicit accounting. In this checkout the streamed planning code accumulates usage inside the content branch, while some API adapters emit a separate usage delta. Also, the exhausted-loop stream yields its previous action again after recording the fallback step. Use keyed event identity and callback contract tests before using stream events as an authoritative ledger.

## Delegation and tools

- Named, described managed agents are exposed as callable capabilities. The parent passes a templated textual assignment and receives a templated report with an optional summary. Each child runs its own loop. This provides hierarchical delegation, with no durable broker, shared budget, independent job scheduler or cross-process message protocol. The built-in remote CodeAgent executor factory rejects managed agents.
- `ToolCallingAgent` sends JSON schemas for available tools, consumes native calls or parses a text fallback, resolves named state references, validates arguments and dispatches to a tool or child. One call runs inline. Multiple calls can use a thread pool. Mutable agents and tool state require explicit isolation if parallelized.
- `CodeAgent` extracts a Python action, optionally via a structured response, and passes it to the `PythonExecutor` interface. `final_answer` ends an action and signals completion. Observations include results and captured output. Reusing a local executor retains its variable state.
- `Tool` and `@tool` support typed schemas and lazy setup. Adapters cover MCP clients/collections, Hub artifacts, Spaces, Gradio and LangChain. Built-ins include final answer, Python, web/search, Wikipedia and speech-to-text. Tool schemas constrain the interface. Tool bodies retain their own permissions and side effects.

## Memory, recovery and observability

- [AgentMemory](smolagents/src/smolagents/memory.py) stores task, plan and action records in process and reconstructs model context. Replay, full and succinct snapshots, and code extraction aid diagnosis. `reset=False` preserves conversation on the same object. A normal reset clears steps and monitor, while agent state and the executor can persist. Cross-run isolation requires new instances; agent save/load is configuration and tool packaging.
- [Agent errors and retry helpers](smolagents/src/smolagents/utils.py) distinguish parsing, execution, tool dispatch/execution, generation and step exhaustion. Recoverable action errors become observations and the loop advances. Action generation errors typically propagate, and planning/fallback have different error paths. API adapters include rate-limit retry machinery and potential additional SDK retry behavior.
- Rich logs, timing and token usage, replay, optional OpenTelemetry/Phoenix instrumentation and Gradio streams provide useful raw evidence. There is no persistent episode store, verified learning write policy, independent evaluator registry, failure attribution model, idempotency contract or task-wide resource ledger.

## Model integrations and hardware

| Profile | Existing support and fit |
| --- | --- |
| Local Ollama | Upstream guided tour and example use `LiteLLMModel` with `ollama_chat/…`. `OpenAIModel` accepts an API base/client and can use Ollama’s local OpenAI-compatible chat endpoint with a placeholder key. Check tool schemas, stop behavior, context limits and usage for the chosen tag. Live tool calling was verified with one bounded fixture and explicit thinking control. |
| Other local | `MLXModel` for Apple Silicon, `TransformersModel` for supported PyTorch devices and `LlamaCppModel` for a llama.cpp OpenAI-compatible server. `VLLMModel` is an optional backend outside the M3/8 GB default profile. |
| Cloud and gateways | Hugging Face `InferenceClientModel`, `OpenAIModel`, `AzureOpenAIModel`, `AmazonBedrockModel`, `NvidiaModel`, and LiteLLM + Router for providers such as Anthropic, routing and fallbacks. Use explicit opt-in and treat capability support as model-specific. |

Python `>=3.10` is declared. CI uses Linux/Python 3.10 and 3.12. Core dependencies are Hugging Face Hub, requests, Rich, Jinja2, Pillow and python-dotenv. The `test` and `dev` extras bring broad provider, UI, browser, numeric and ML stacks. Keep a small arm64 development/runtime environment separate from the CI matrix. Native inference needs compatible wheels, browser tools need their browser/driver, and remote execution needs its service or Docker daemon. The Mac’s 8 GB figure is user-reported. Runtime sizing and context limits are proposed in the [architecture](AGENTFORGE_ARCHITECTURE.md). [Ollama compatibility](https://docs.ollama.com/api/openai-compatibility)

## Evaluation and benchmarking

- [smolagents benchmark example](smolagents/examples/smolagents_benchmark/run.py) runs vanilla, code and tool-calling configurations against gated dataset tasks. It records answers, reference answers, source, traces and usage in JSONL, with optional Hub upload. It exercises different capability sets and includes live search tools. The vanilla path accesses `agent.monitor` with a model assigned to `agent`. Review that instrumentation before using the script.
- [Open Deep Research GAIA run](smolagents/examples/open_deep_research/run_gaia.py) supplies dataset loading, per-task execution, trace recording and resume support. Its [GAIA scorer](smolagents/examples/open_deep_research/scripts/gaia_scorer.py) provides answer normalization and matching as a separate helper. Both examples are reference code reviewed statically during this audit.
- Upstream tests verify internal behaviors and selected integrations. They provide regression coverage for the dependency pin. AgentForge needs its own task manifests, independent objective evaluators, budget parity, held-out task protocol and comparative statistics.

## Isolation, distribution and attribution

- The local interpreter uses AST restrictions, import and callable controls, operation limits, execution timeout and output limits. Hugging Face explicitly classifies it as **outside its security boundary**. Tool calling can also invoke powerful Python functions through its registry. Start with reviewed deterministic tools. Treat network access, credentials, files and side effects as separately scoped capabilities. [Upstream security policy](smolagents/SECURITY.md)
- Built-in remote executors ship code, approved tools and variables to a kernel or sandbox. Docker uses a token-protected Jupyter Gateway bound to loopback by default and accepts container run options. Review runtime images, dependency installation, egress, credentials, resources and mounts before enabling generated code. JSON serialization is the default and legacy pickle is opt-in. Tool/agent imports can execute artifact code, so review and pin sources before enabling them. No isolation assurance was established by the smoke tests.
- Retain the upstream checkout or distribute a pinned artifact with the upstream [Apache-2.0 license](smolagents/LICENSE), copyright notices, attribution and applicable notices under §4. The audited revision has no tracked NOTICE file. Mark changes if modified upstream files are ever distributed. Preserve licenses for models, datasets, tools and third-party assets separately, and record the upstream SHA in all benchmark reports. [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)
