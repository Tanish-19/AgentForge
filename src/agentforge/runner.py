"""Unmodified ToolCallingAgent with instrumented model and tool boundaries."""

import csv
import io
import json
import re
from pathlib import Path
import subprocess
from time import monotonic, sleep, time
from typing import Any

from smolagents import CodeAgent, Tool, ToolCallingAgent
from smolagents.agent_types import AgentText
from smolagents.default_tools import FinalAnswerTool
from smolagents.memory import ActionStep
from smolagents.models import ChatMessage, MessageRole, Model, get_tool_json_schema
from smolagents.monitoring import LogLevel

from . import BASELINE_COMMIT
from .budget import Budget, Ledger
from .groq_free import RETRY_POLICY, retry_after
from .guarded_python import RestrictedExecutor
from .tasks import Task, json_text


CODE_PROFILES = frozenset({"text-code", "text-code-v2", "text-code-v3", "text-code-v4"})
EXECUTION_PROFILES = ("legacy", "calibrated", *sorted(CODE_PROFILES))
CODE_SYSTEM_PROMPT = """Solve by returning one Python block using <code> and </code> tags.
Use read_fixture() to get the current input. JSON fixtures are already parsed into Python
lists or dictionaries. CSV fixtures are lists of rows of strings, including the header.
Python snippet fixtures are plain text. Use the public task instruction to select the
operation. Read Python snippet tasks as data and compute their
stated result. Use final_answer(value) with the requested Python integer or list.
No imports, eval, exec, files, network, dynamic attributes or arbitrary functions. Use
ordinary assignments, loops, comprehensions, indexing, str.splitlines(), str.split(),
list.append(), dict.fromkeys(), and basic builtins such as int, len, sum, max, min, and sorted.
You can read, compute and submit in one block. Keep the code short."""
CODE_SYSTEM_PROMPT_V2 = """Return one short Python action between <code> and </code>.
Read once with read_fixture() and submit the requested Python value with final_answer(value).
There are no paths or imports. CSV is already a list of rows of strings. Row 0 contains
headers. Use numeric indices, skip row 0 in computations and use int() for numeric cells.
JSON is already a Python dict or list. Use bracket indexing for keys and nested values.
Booleans are Python True and False. Use if tests or list comprehensions for filtering.
Use simple assignment, indexing, slices, comparisons, loops, comprehensions and basic
builtins such as int, len, sum, min, max and sorted. Python snippets are text to reason
about. str.split(), list.append() and dict.fromkeys() are available.
No parsing libraries, file access, function definitions or eval. Submit in the same block."""

START_PROMPT = "Read the input with read_fixture. Send your final result using final_answer. Follow the requested answer format."


def fixture_schema(task: Task) -> str:
    """Describe exposed CSV headers or JSON shape without including data values."""
    if task.family == "csv":
        header = next(csv.reader(io.StringIO(task.fixture)), [])
        columns = [f"{i}={name}" for i, name in enumerate(header[:12]) if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,31}", name)]
        return "CSV zero-based columns: " + ", ".join(columns) if columns else ""
    if task.family != "json":
        return ""

    def shape(value, depth=0):
        if depth >= 4:
            return type(value).__name__
        if isinstance(value, dict):
            return {k: shape(v, depth + 1) for k, v in list(value.items())[:8]
                    if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,31}", k)}
        if isinstance(value, list):
            return [shape(value[0], depth + 1)] if value else []
        return type(value).__name__

    try:
        decoded = json.loads(task.fixture)
    except ValueError:
        return ""
    return f"JSON structure (keys and types only): {json_text(shape(decoded))}"


def task_prompt(task: Task, profile: str, strategy_hint: str = "") -> str:
    if profile not in EXECUTION_PROFILES:
        raise ValueError("Unknown execution profile")
    if profile == "legacy":
        prompt = f"{task.instruction}\n\n{START_PROMPT}"
    elif profile in CODE_PROFILES:
        prompt = task.instruction
        if profile in {"text-code-v3", "text-code-v4"} and (schema := fixture_schema(task)):
            prompt += "\n" + schema
        if profile == "text-code-v4" and task.family == "python":
            prompt += (
                "\nThe public source fixture is already supplied below as a quoted string. "
                "Use its exact literals and slice or arithmetic semantics to compute the printed value. "
                "You can write an equivalent restricted expression inside the action and pass its result to "
                "final_answer. The snippet is data. Do not use eval or exec.\n"
                f"Python source: {json_text(task.fixture)}"
            )
    else:
        answer_type = "a bare JSON array" if "JSON list" in task.instruction else "a bare JSON integer"
        prompt = (
            f"{task.instruction}\n\n"
            "First call read_fixture by itself and wait for its observation. "
            "Apply the requested operation to the observed data. Check the result against every "
            "condition in the task, then call final_answer by itself. "
            f"Set its answer argument to {answer_type}. Omit prose, equations, code fences and wrapper objects."
        )
    if strategy_hint:
        prompt += f"\n\nOptional reusable procedure: {strategy_hint}"
    return prompt


def require_baseline(checkout: Path) -> str:
    import smolagents

    checkout = checkout.resolve()
    source = checkout / "src" / "smolagents" / "__init__.py"
    if Path(smolagents.__file__).resolve() != source:
        raise ValueError("Install the designated smolagents checkout in editable mode")
    git = ["git", "-C", str(checkout)]
    commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output([*git, "status", "--porcelain", "--untracked-files=all"], text=True)
    if commit != BASELINE_COMMIT or status:
        raise ValueError("Baseline requires a clean checkout at the pinned smolagents commit")
    return commit


class MeteredModel(Model):
    def __init__(self, underlying: Model, ledger: Ledger, output_parameter: str, *, code_mode: bool = False):
        super().__init__(model_id=underlying.model_id)
        self.underlying = underlying
        self.ledger = ledger
        self.output_parameter = output_parameter
        self.code_mode = code_mode

    def parse_tool_calls(self, message):
        return self.underlying.parse_tool_calls(message)

    def generate(self, messages, **kwargs):
        tools = kwargs.get("tools_to_call_from") or []
        payload = {
            "messages": [message.dict() if hasattr(message, "dict") else message for message in messages],
            "tools": [get_tool_json_schema(tool) for tool in tools],
        }
        if self.code_mode and tools:
            raise ValueError("Text-code execution must not send native tools")
        purpose = "action" if tools else "code_action" if self.code_mode else "fallback"
        groq = getattr(self.underlying, "agentforge_retry_policy", None) == RETRY_POLICY
        for attempt in range(2 if groq else 1):
            event, limit, timeout = self.ledger.start_request(payload, purpose)
            message = None
            delay = None
            if groq and hasattr(self.underlying, "agentforge_last_quota"):
                self.underlying.agentforge_last_quota.clear()
            started = monotonic()
            try:
                kwargs.update({self.output_parameter: limit, "timeout": timeout})
                message = self.underlying.generate(messages, **kwargs)
                raw = getattr(message, "raw", None)
                details = getattr(getattr(raw, "usage", None), "completion_tokens_details", None)
                reasoning_tokens = getattr(details, "reasoning_tokens", None)
                if type(reasoning_tokens) is int and reasoning_tokens >= 0:
                    event["reasoning_tokens"] = reasoning_tokens
                fingerprint = getattr(raw, "system_fingerprint", None)
                if groq and isinstance(fingerprint, str) and re.fullmatch(r"fp_[a-zA-Z0-9_-]{1,80}", fingerprint):
                    event["system_fingerprint"] = fingerprint
                choices = getattr(raw, "choices", None)
                if choices:
                    reason = getattr(choices[0], "finish_reason", None)
                    if reason in {"stop", "tool_calls", "length", "content_filter"}:
                        event["finish_reason"] = reason
                return message
            except Exception as error:
                event["error_type"] = type(error).__name__
                status = getattr(error, "status_code", None)
                if type(status) is int:
                    event["http_status"] = status
                if groq:
                    body = getattr(error, "body", None)
                    details = body.get("error", body) if isinstance(body, dict) else None
                    code = details.get("code") if isinstance(details, dict) else None
                    if code in ("tool_use_failed", "rate_limit_exceeded", "blocked_api_access",
                                "model_not_found", "invalid_request_error"):
                        event["provider_error_code"] = code
                    if status == 400 and code == "tool_use_failed" and (tools or self.code_mode):
                        # Convert a rejected model action into a bounded agent step.
                        # Keep provider usage unknown and keep the raw body out of prompts.
                        event["model_output_rejected"] = True
                        feedback = ("The response was rejected. Return a single valid Python code block in text."
                                    if self.code_mode else
                                    "The tool call was rejected. Submit one valid tool call matching its declared input schema.")
                        return ChatMessage(role=MessageRole.ASSISTANT, content=feedback)
                if groq and status == 429 and getattr(error, "response", None) is not None:
                    delay = retry_after(error.response.headers)
                    event["retry_after_seconds"] = delay
                if (delay is None or attempt > 0 or delay + 1 >= self.ledger.remaining_time()
                        or len(self.ledger.requests) >= self.ledger.budget.max_model_calls):
                    raise
                event["retry_scheduled"] = True
            finally:
                event["elapsed_seconds"] = monotonic() - started
                if groq:
                    event["finished_unix"] = time()
                    event["request_retry"] = attempt > 0
                    headers = getattr(self.underlying, "agentforge_last_quota", {})
                    if headers:
                        event["quota"] = headers.copy()
                self.ledger.finish_request(event, getattr(message, "token_usage", None))
            sleep(delay)


class ReadFixture(Tool):
    name = "read_fixture"
    description = "Read the complete fixture for the current task."
    inputs = {}
    output_type = "string"

    def __init__(self, fixture: str, ledger: Ledger):
        super().__init__()
        self.fixture = fixture
        self.ledger = ledger

    def forward(self) -> str:
        self.ledger.start_tool(self.name)
        return self.fixture


class CodeReadFixture(ReadFixture):
    """Expose only the current fixture, decoded as ordinary data when it is JSON."""

    output_type = "any"

    def __init__(self, fixture: str, ledger: Ledger, *, csv_fixture: bool = False):
        super().__init__(fixture, ledger)
        self.csv_fixture = csv_fixture

    def forward(self) -> Any:
        content = super().forward()
        if self.csv_fixture:
            return list(csv.reader(io.StringIO(content)))
        try:
            return json.loads(content)
        except ValueError:
            return content


class MeteredFinalAnswer(FinalAnswerTool):
    def __init__(self, ledger: Ledger):
        super().__init__()
        self.ledger = ledger

    def forward(self, answer: Any) -> Any:
        self.ledger.start_tool(self.name)
        return super().forward(answer)


def final_answer_tool(task: Task, ledger: Ledger, *, typed: bool) -> MeteredFinalAnswer:
    tool = MeteredFinalAnswer(ledger)
    if typed:
        # The pinned upstream serializes "any" as a JSON string. Groq validates
        # tool arguments against the wire schema before returning them.
        schema = {"type": "integer", "description": "The requested JSON integer."}
        if "JSON list" in task.instruction:
            schema = {"type": "array", "items": {"type": "string" if task.family == "cleaning" else "integer"},
                      "description": "The requested JSON array."}
        tool.inputs = {"answer": schema}
    return tool


def redact(candidate: Any, secret: str) -> Any:
    if isinstance(candidate, AgentText):
        candidate = candidate.to_raw()
    encoded = json_text(candidate)
    if secret:
        encoded = encoded.replace(json_text(secret)[1:-1], "[REDACTED]")
    return json.loads(encoded)


def execute(task: Task, model: Model, budget: Budget, *, token_source: str = "measured",
            output_parameter: str = "max_tokens", secret: str = "",
            profile: str = "legacy", strategy_hint: str = "") -> dict:
    prompt = task_prompt(task, profile, strategy_hint)
    ledger = Ledger(budget, token_source)
    actions = []
    code_mode = profile in CODE_PROFILES
    executor = RestrictedExecutor(ledger) if code_mode else None

    def observe(step: ActionStep, **_kwargs) -> None:
        reported = step.model_output_message
        calls = step.tool_calls or (reported.tool_calls if reported else None) or []
        names = [call.name if hasattr(call, "name") else call.function.name for call in calls]
        actions.append({
            **({"local_execution_error": executor.last_error}
               if executor and step.error and type(step.error).__name__ == "AgentExecutionError" and executor.last_error else {}),
            "step": step.step_number,
            "tool_proposals": [name if name in {"read_fixture", "final_answer", "python_interpreter"} else "<unknown>" for name in names],
            "error_type": type(step.error).__name__ if step.error else None,
            "accepted_final": step.is_final_answer,
            "elapsed_seconds": step.timing.duration,
        })

    metered = MeteredModel(model, ledger, output_parameter, code_mode=code_mode)
    options = {"model": metered, "max_steps": budget.max_actions, "step_callbacks": [observe],
               "verbosity_level": LogLevel.OFF}
    if code_mode:
        agent = CodeAgent(tools=[CodeReadFixture(task.fixture, ledger, csv_fixture=task.family == "csv"), MeteredFinalAnswer(ledger)],
                          executor=executor, use_structured_outputs_internally=False, **options)
        agent.prompt_templates["system_prompt"] = CODE_SYSTEM_PROMPT if profile == "text-code" else CODE_SYSTEM_PROMPT_V2
    else:
        agent = ToolCallingAgent(
            tools=[ReadFixture(task.fixture, ledger),
                   final_answer_tool(task, ledger, typed=getattr(model, "agentforge_typed_answer", False) is True)],
            max_tool_threads=1, **options)
    candidate = None
    engine_state = "exception"
    exception_type = None
    try:
        result = agent.run(prompt, return_full_result=True)
        engine_state = result.state
        candidate = redact(result.output, secret)
    except Exception as error:
        exception_type = type(error).__name__
    if ledger.remaining_time() <= 0:
        ledger.stop_reason = ledger.stop_reason or "deadline"
    errors = [entry["error_type"] for entry in ledger.requests if "error_type" in entry and not entry.get("model_output_rejected")]
    action_errors = [entry["error_type"] for entry in actions if entry["error_type"]]
    category = ledger.stop_reason
    if category is None and errors:
        category = "provider_timeout" if "APITimeoutError" in errors else "provider_error"
    if category is None and exception_type:
        category = "execution_error"
    if category is None and engine_state != "success":
        recent = next((error for error in reversed(action_errors) if error != "AgentMaxStepsError"), None)
        category = {
            "AgentParsingError": "invalid_model_action",
            "AgentToolCallError": "invalid_tool_arguments",
            "AgentToolExecutionError": "tool_execution_error",
        }.get(recent, "max_steps")
    return {
        "task_id": task.id, "family": task.family, "template": task.template, "split": task.split,
        "dataset_seed": task.seed, "candidate": candidate, "engine_state": engine_state,
        "failure_category": category, "exception_type": exception_type,
        "elapsed_seconds": monotonic() - ledger.started,
        "model_calls": len(ledger.requests), "tool_calls": len(ledger.tools),
        "provider_retries": sum(event.get("request_retry", False) for event in ledger.requests), "corrective_retries": 0,
        "error_followup_steps": sum(event["error_type"] is not None and next_event["step"] <= budget.max_actions
                                    for event, next_event in zip(actions, actions[1:])),
        "trace": {"requests": ledger.requests, "dispatched_tools": ledger.tools, "actions": actions},
    }
