import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from smolagents.models import ChatMessage, MessageRole, Model
from smolagents.monitoring import TokenUsage

from agentforge.budget import Budget, Ledger
from agentforge.checkpoint import open_checkpoint
from agentforge.cli import run_groq_checkpoint
from agentforge.groq_free import CANDIDATES, ENDPOINT, RETRY_POLICY, credential, pace, retry_after
from agentforge.providers import ModelProfile
from agentforge.runner import MeteredModel
from agentforge.tasks import generate


def test_dotenv_requires_confirmed_account_and_secure_permissions(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_FREE_TIER_CONFIRMED", raising=False)
    path = tmp_path / ".env"
    path.write_text("GROQ_API_KEY=sensitive-fixture\nGROQ_FREE_TIER_CONFIRMED=0\n")
    path.chmod(0o600)
    with pytest.raises(ValueError, match="Confirm"):
        credential(path)
    path.write_text("GROQ_API_KEY=sensitive-fixture\nGROQ_FREE_TIER_CONFIRMED=1\n")
    assert credential(path) == "sensitive-fixture"
    path.chmod(0o644)
    with pytest.raises(ValueError, match="owner-only"):
        credential(path)
    assert "sensitive-fixture" not in capsys.readouterr().out


def test_named_free_provider_only(monkeypatch):
    from agentforge import providers

    called = []
    monkeypatch.setattr(providers, "OpenAIModel", lambda **options: called.append(options) or SimpleNamespace())
    monkeypatch.setenv("GROQ_API_KEY", "private-fixture")
    monkeypatch.setenv("GROQ_FREE_TIER_CONFIRMED", "1")
    with pytest.raises(ValueError, match="named Groq"):
        ModelProfile.resolve("openai-compatible", CANDIDATES[0], ENDPOINT, "a")
    with pytest.raises(ValueError, match="fixed Groq"):
        ModelProfile.resolve("groq", CANDIDATES[0], "https://example.test/v1", "a")
    config = ModelProfile.resolve("groq", CANDIDATES[0], None, "a")
    with pytest.raises(ValueError, match="approval"):
        config.client(11)
    assert not called
    model, _ = config.client(11, allow_external=True)
    assert model.agentforge_retry_policy == RETRY_POLICY
    assert called[0]["extra_body"] == {"service_tier": "on_demand"}
    assert called[0]["client_kwargs"]["max_retries"] == 0
    assert config.output_parameter == "max_completion_tokens"
    assert config.metadata()["authorized_spend_usd"] == 0
    assert "private-fixture" not in repr(config.metadata())
    called[0]["client_kwargs"]["http_client"].close()


class RateLimited(RuntimeError):
    status_code = 429

    def __init__(self, delay):
        self.response = SimpleNamespace(headers={"retry-after": str(delay)})


class GroqStub(Model):
    agentforge_retry_policy = RETRY_POLICY

    def __init__(self, delay, *, status=429):
        super().__init__(model_id="offline")
        self.delay, self.status, self.calls = delay, status, 0

    def generate(self, _messages, **kwargs):
        self.calls += 1
        if self.calls == 1:
            error = RateLimited(self.delay)
            error.status_code = self.status
            raise error
        assert kwargs["max_completion_tokens"] <= 256
        return ChatMessage(role=MessageRole.ASSISTANT, content="0",
                           token_usage=TokenUsage(input_tokens=20, output_tokens=1))


def test_429_retry_counts_both_attempts_and_keeps_unknown_usage(monkeypatch):
    from agentforge import runner

    waits = []
    monkeypatch.setattr(runner, "sleep", waits.append)
    ledger = Ledger(Budget(), "measured")
    stub = GroqStub(1)
    MeteredModel(stub, ledger, "max_completion_tokens").generate([])
    assert stub.calls == 2 and waits == [1.0]
    first, second = ledger.requests
    assert first["http_status"] == 429 and first["token_source"] == "unavailable"
    assert second["request_retry"] and second["input_tokens"] == 20


@pytest.mark.parametrize("budget,delay,status", [
    (Budget(max_model_calls=1), 1, 429),
    (Budget(deadline_seconds=2), 90, 429),
    (Budget(), 1, 403),
])
def test_retry_cannot_exceed_budget_or_retry_permissions(budget, delay, status):
    stub = GroqStub(delay, status=status)
    ledger = Ledger(budget, "measured")
    with pytest.raises(RateLimited):
        MeteredModel(stub, ledger, "max_completion_tokens").generate([])
    assert stub.calls == len(ledger.requests) == 1


def test_pace_rolling_quota_and_pause():
    waits = []
    request = {"finished_unix": 95, "input_tokens": 6000, "input_estimate": 800,
               "output_tokens": 100, "output_limit": 256}
    pace([{"trace": {"requests": [request]}}], clock=lambda: 100, wait=waits.append)
    assert waits == [55]
    request["retry_after_seconds"] = 1000
    with pytest.raises(ValueError, match="cooldown"):
        pace([{"trace": {"requests": [request]}}], clock=lambda: 100, wait=waits.append)
    assert retry_after({"retry-after": "NaN"}) == 2.0


def test_checkpoint_resume_keeps_completed_and_preserves_interruption(tmp_path, monkeypatch):
    from agentforge import cli

    tasks = generate("validation", (101,), 1)[:3]
    manifest = {"run_id": uuid4().hex, "task_ids": [t.id for t in tasks],
                "output_limit_parameter": "max_completion_tokens"}
    called = []

    def fake(task, *args, **kwargs):
        called.append(task.id)
        if task.id == tasks[1].id:
            raise KeyboardInterrupt
        return {"task_id": task.id, "family": task.family, "template": task.template, "split": task.split,
                "candidate": None, "failure_category": "incorrect_answer", "model_calls": 0,
                "provider_retries": 0, "tool_calls": 0, "error_followup_steps": 0, "elapsed_seconds": 0,
                "corrective_retries": 0, "trace": {"requests": [], "actions": [], "dispatched_tools": []}}

    monkeypatch.setattr(cli, "execute", fake)
    with open_checkpoint(tmp_path) as checkpoint:
        checkpoint.open_run(manifest, resume=False)
        with pytest.raises(KeyboardInterrupt):
            run_groq_checkpoint(checkpoint, manifest, tasks, None, Budget(), "")
    with open_checkpoint(tmp_path) as checkpoint:
        with pytest.raises(ValueError, match="differ"):
            checkpoint.open_run({**manifest, "task_ids": []}, resume=True)
        saved = checkpoint.open_run({**manifest, "run_id": uuid4().hex}, resume=True)
        run_groq_checkpoint(checkpoint, saved, tasks, None, Budget(), "")
    rows = [json.loads(line) for line in (tmp_path / "trials.jsonl").read_text().splitlines()]
    assert called == manifest["task_ids"]
    assert rows[1]["failure_category"] == "execution_error"
    assert rows[1]["tokens"]["total_tokens"] is None


def test_full_screen_preserves_registered_gate_and_order(tmp_path, monkeypatch):
    from agentforge import cli
    from agentforge.qualification import sample
    from agentforge.verifiers import reference

    tasks = sample(generate("validation", (101, 203, 307), 4))
    ids = [task.id for task in tasks]
    manifest = {"run_id": uuid4().hex, "task_ids": ids, "output_limit_parameter": "max_completion_tokens"}
    correct = set(ids[:18])
    observed = []

    def fake(task, _model, budget, **kwargs):
        assert budget == Budget() and kwargs["profile"] == "calibrated"
        observed.append(task.id)
        return {"task_id": task.id, "family": task.family, "template": task.template, "split": task.split,
                "candidate": reference(task) if task.id in correct else {"test_wrong": True},
                "failure_category": None, "model_calls": 1, "provider_retries": 0, "tool_calls": 1,
                "error_followup_steps": 0, "elapsed_seconds": 0.5, "corrective_retries": 0,
                "trace": {"requests": [{"token_source": "measured", "input_tokens": 100,
                                        "output_tokens": 10, "finish_reason": "tool_calls"}],
                          "actions": [], "dispatched_tools": []}}

    monkeypatch.setattr(cli, "execute", fake)
    with open_checkpoint(tmp_path) as checkpoint:
        checkpoint.open_run(manifest, resume=False)
        run_groq_checkpoint(checkpoint, manifest, tasks, None, Budget(), "")
    qualification = json.loads((tmp_path / "qualification.json").read_text())
    report = json.loads((tmp_path / "summary.json").read_text())
    assert observed == ids and qualification["qualified"] and qualification["successful_families"] == 6
    assert report["evaluation_tokens"]["total_tokens"] == 3960


def test_groq_wire_schema_matches_public_answer_contract():
    from agentforge.runner import final_answer_tool
    from smolagents.models import get_tool_json_schema

    tasks = {task.family: task for task in generate("validation", (101,), 1)}
    ledger = Ledger(Budget(), "measured")

    def schema(family, typed=True):
        tool = final_answer_tool(tasks[family], ledger, typed=typed)
        return get_tool_json_schema(tool)["function"]["parameters"]["properties"]["answer"]

    assert schema("csv")["type"] == "integer"
    assert schema("cleaning")["type"] == "array" and schema("cleaning")["items"] == {"type": "string"}
    assert schema("transform")["items"] == {"type": "integer"}
    assert schema("csv", typed=False)["type"] == "string"


def test_provider_rejected_native_output_recovers_as_model_step():
    from smolagents.models import ChatMessageToolCall, ChatMessageToolCallFunction
    from agentforge.runner import execute
    from agentforge.verifiers import reference

    task = generate("validation", (101,), 1)[0]

    class NativeRejected(Model):
        agentforge_retry_policy = RETRY_POLICY
        agentforge_typed_answer = True

        def __init__(self):
            super().__init__(model_id="stub")
            self.calls = 0

        def generate(self, messages, **kwargs):
            self.calls += 1
            if self.calls == 1:
                error = RateLimited(1)
                error.status_code = 400
                error.body = {"error": {"code": "tool_use_failed", "failed_generation": "RAW_REJECTED_PAYLOAD"}}
                raise error
            return ChatMessage(role=MessageRole.ASSISTANT, tool_calls=[ChatMessageToolCall(
                id="final", type="function",
                function=ChatMessageToolCallFunction(name="final_answer", arguments={"answer": reference(task)}))],
                token_usage=TokenUsage(input_tokens=22, output_tokens=4))

    stub = NativeRejected()
    row = execute(task, stub, Budget(), profile="calibrated")
    assert stub.calls == row["model_calls"] == 2
    assert row["failure_category"] is None
    requests = row["trace"]["requests"]
    assert requests[0]["model_output_rejected"] and requests[0]["token_source"] == "unavailable"
    assert "RAW_REJECTED_PAYLOAD" not in json.dumps(row)
    assert row["trace"]["actions"][0]["error_type"] == "AgentParsingError"


def test_rejected_model_action_does_not_stop_qualification_checkpoint(tmp_path, monkeypatch):
    from agentforge import cli

    tasks = generate("validation", (101,), 1)[:2]
    ids = [task.id for task in tasks]
    manifest = {"run_id": uuid4().hex, "task_ids": ids, "output_limit_parameter": "max_completion_tokens"}

    def fake(task, *args, **kwargs):
        rejected = task.id == ids[0]
        requests = [{"http_status": 400, "model_output_rejected": True,
                     "token_source": "unavailable", "input_tokens": None, "output_tokens": None}] if rejected else [
                         {"token_source": "measured", "input_tokens": 30, "output_tokens": 5}
                     ]
        return {"task_id": task.id, "family": task.family, "template": task.template, "split": task.split,
                "candidate": None, "failure_category": "invalid_model_action" if rejected else "incorrect_answer",
                "model_calls": 1, "provider_retries": 0, "tool_calls": 0, "error_followup_steps": 0,
                "elapsed_seconds": 0, "corrective_retries": 0,
                "trace": {"requests": requests, "actions": [], "dispatched_tools": []}}

    monkeypatch.setattr(cli, "execute", fake)
    with open_checkpoint(tmp_path) as checkpoint:
        checkpoint.open_run(manifest, resume=False)
        run_groq_checkpoint(checkpoint, manifest, tasks, None, Budget(), "")
    rows = [json.loads(line) for line in (tmp_path / "trials.jsonl").read_text().splitlines()]
    assert [row["task_id"] for row in rows] == ids
    assert rows[0]["tokens"]["total_tokens"] is None
    assert not json.loads((tmp_path / "qualification.json").read_text())["measured_usage"]
