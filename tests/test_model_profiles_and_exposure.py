"""Credential, resource, qualification and matched-evidence contracts."""

import json
from pathlib import Path
import sqlite3

import pytest
from smolagents.models import ChatMessage, ChatMessageToolCall, ChatMessageToolCallFunction, MessageRole, Model
from smolagents.monitoring import TokenUsage
from typer.testing import CliRunner

from agentforge.budget import Budget
from agentforge.cli import app
from agentforge.exposure import ARMS, collect, plan_exposures
from agentforge.local_guard import breach
from agentforge.memory import model_identity
from agentforge.providers import ModelProfile
from agentforge.qualification import assess, sample
from agentforge.strategies import CATALOG
from agentforge.tasks import generate
from agentforge.verifiers import reference


def test_external_consent_and_key_stay_out_of_profile(monkeypatch):
    from agentforge import providers

    captured = []
    monkeypatch.setattr(providers, "OpenAIModel", lambda **kwargs: captured.append(kwargs))
    monkeypatch.setenv("AGENTFORGE_API_KEY", "fixture-key-private")
    config = ModelProfile.resolve("openai-compatible", "tool-model", "https://example.test/v1", "r1",
                                  send_seed=False)
    with pytest.raises(ValueError, match="approval"):
        config.client(11)
    assert not captured
    _, key = config.client(11, allow_external=True)
    assert key == captured[0]["api_key"] == "fixture-key-private"
    assert "fixture-key-private" not in repr(config)
    assert "seed" not in captured[0]
    assert captured[0]["client_kwargs"]["max_retries"] == 0
    assert not captured[0]["client_kwargs"]["http_client"].follow_redirects
    assert not captured[0]["client_kwargs"]["http_client"].trust_env
    captured[0]["client_kwargs"]["http_client"].close()


@pytest.mark.parametrize("provider,endpoint,model", [
    ("ollama", "http://example.test/v1", "qwen3:1.7b"),
    ("ollama", None, "model:cloud"),
    ("openai-compatible", None, "model"),
    ("openai", "http://localhost/v1", "model"),
    ("openai", "https://user:secret@example.test/v1", "model"),
    ("openai", "https://example.test/v1?api_key=hidden", "model"),
])
def test_unsupported_provider_config(provider, endpoint, model):
    with pytest.raises(ValueError):
        ModelProfile.resolve(provider, model, endpoint, None)


def test_cli_external_denial_precedes_data_or_output(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTFORGE_API_KEY", "do-not-print")
    output = tmp_path / "output"
    result = CliRunner().invoke(app, [
        "run", str(tmp_path / "missing"), str(output), "--provider", "openai", "--model", "model",
    ])
    assert result.exit_code == 2
    assert "approval" in result.output and "do-not-print" not in result.output
    assert not output.exists()


def test_qualification_thresholds_and_coverage():
    tasks = sample(generate("validation", (101, 203, 307), 4))
    assert len(tasks) == 36
    ids = [task.id for task in tasks]
    rows = [{"task_id": task.id, "family": task.family, "success": index < 15,
             "trace": {"requests": [{"token_source": "measured", "input_tokens": 100, "output_tokens": 20}]}}
            for index, task in enumerate(tasks)]
    assert assess(rows, ids, local_context=2048)["qualified"]
    assert not assess(rows[:-1], ids)["qualified"]
    rows[0]["trace"]["requests"][0]["finish_reason"] = "length"
    assert not assess(rows, ids)["qualified"]
    rows[0]["trace"]["requests"][0]["finish_reason"] = "stop"
    rows[-1]["failure_category"] = "deadline"
    assert not assess(rows, ids)["qualified"]
    with pytest.raises(ValueError, match="validation"):
        sample(generate("heldout", (101,), 1))


def test_resource_guard_retains_original_thresholds():
    initial = {"free_percent": 35, "swap_used_mib": 1000, "swapout_mib": 0, "resident_models": []}
    assert not breach(initial, {**initial, "swap_used_mib": 1512, "free_percent": 10})
    assert breach(initial, {**initial, "swap_used_mib": 1512.1})
    assert breach(initial, {**initial, "free_percent": 9})
    assert breach(initial, {**initial, "resident_models": [{}, {}]})


@pytest.fixture
def paired():
    pool = generate("validation", (101,), 3)
    identity = model_identity("scripted", "test", "1")
    sources = [task for task in pool if task.index == 0]
    targets = [task for task in pool if task.index in {1, 2}]
    snapshot = {"scope": "demo", "strategies": [
        {"id": CATALOG[t.template].id, "recipe_key": t.template,
         "evidence": [{"task_id": t.id, "model": identity, "role": "source", "success": True, "split": t.split}]}
        for t in sources
    ]}
    return targets, snapshot, identity


class FakeModel(Model):
    def __init__(self, task, arm, calls):
        super().__init__(model_id="scripted")
        self.task, self.arm, self.calls = task, arm, calls
        self.index = 0

    def generate(self, messages, **kwargs):
        self.calls.append((self.task.id, self.arm, kwargs["max_tokens"]))
        self.index += 1
        if self.index == 1:
            prompt = str([message.content for message in messages])
            assert ("Optional reusable procedure:" in prompt) == (self.arm != "plain")
            assert self.task.id not in prompt
            tool, args = "read_fixture", {}
        else:
            answer = reference(self.task) if self.arm == "similarity" else {"wrong": True}
            tool, args = "final_answer", {"answer": answer}
        return ChatMessage(role=MessageRole.ASSISTANT,
                           tool_calls=[ChatMessageToolCall(id=str(self.index), type="function",
                                                         function=ChatMessageToolCallFunction(name=tool, arguments=args))],
                           token_usage=TokenUsage(input_tokens=80, output_tokens=20))


def test_reproducible_balanced_exposure_and_matched_control(paired, tmp_path):
    tasks, snapshot, identity = paired
    plan = plan_exposures(tasks, snapshot, identity, order_seed=90210)
    assert plan == plan_exposures(tasks[::-1], snapshot, identity, order_seed=90210)
    assert len(plan["blocks"]) == 12
    assert len({tuple(b["order"]) for b in plan["blocks"][:6]}) == 6
    calls = []
    output = tmp_path / "pair"
    result = collect(output, plan, tasks, lambda t, a: FakeModel(t, a, calls), Budget(),
                     model={"provider": "scripted"}, model_seed=11, run_kind="scripted")
    assert len(calls) == 72 and result["complete_blocks"] == 12
    with sqlite3.connect(output / "exposures.sqlite") as db:
        raw = db.execute("SELECT evidence FROM observation").fetchall()
    rows = [json.loads(row[0]) for row in raw]
    assert len(rows) == 36 and all(row["measured_tokens"] is None for row in rows)
    assert all(row["token_sources"] == {"scripted": 2} for row in rows)
    for row in rows:
        if row["arm"] == "plain":
            assert row["supply_status"] == "absent"
        else:
            assert row["supply_status"] == "response_observed" and row["application_status"] == "unobservable"
        assert "candidate" not in row


def test_budget_applied_to_each_arm_and_mutated_plan_rejected(paired, tmp_path):
    tasks, snapshot, identity = paired
    plan = plan_exposures(tasks, snapshot, identity, order_seed=9)
    plan["blocks"] = plan["blocks"][:1]
    calls = []
    result = collect(tmp_path / "capped", plan, tasks, lambda t, a: FakeModel(t, a, calls),
                     Budget(max_model_calls=1), model={"provider": "scripted"}, model_seed=11,
                     run_kind="scripted")
    assert len(calls) == len(ARMS) == 3 and result["complete_blocks"] == 1
    data = (tmp_path / "capped" / "observations.jsonl").read_text()
    assert all(row["failure_category"] == "model_call_budget" for row in map(json.loads, data.splitlines()))
    plan["blocks"][0]["order"] = ["plain"] * 3
    with pytest.raises(ValueError, match="Invalid exposure block"):
        collect(tmp_path / "invalid", plan, tasks, lambda t, a: FakeModel(t, a, calls),
                Budget(), model={"provider": "scripted"}, model_seed=11, run_kind="scripted")
    assert len(calls) == 3


def test_no_matching_control_and_same_model_filter(paired):
    tasks, snapshot, identity = paired
    snapshot["strategies"] = snapshot["strategies"][:1]
    plan = plan_exposures(tasks, snapshot, identity, order_seed=0)
    assert not plan["blocks"]
    assert "no_length_matched_irrelevant_control" in {entry["reason"] for entry in plan["excluded"]}
    plan = plan_exposures(tasks, snapshot, "another-model", order_seed=0)
    assert {entry["reason"] for entry in plan["excluded"]} == {"no_verified_applicable_strategy"}


def test_resuming_exposure_retains_commits_and_does_not_replay_interrupted_arm(paired, tmp_path):
    tasks, snapshot, identity = paired
    plan = plan_exposures(tasks, snapshot, identity, order_seed=90210)
    plan["blocks"] = plan["blocks"][:1]
    order = plan["blocks"][0]["order"]
    calls = []
    output = tmp_path / "resume"

    class CrashModel(FakeModel):
        def generate(self, *args, **kwargs):
            calls.append(("interrupted", self.arm, None))
            raise KeyboardInterrupt

    def factory(task, arm):
        return (CrashModel if arm == order[1] else FakeModel)(task, arm, calls)

    options = dict(model={"provider": "scripted"}, model_seed=11, run_kind="scripted")
    with pytest.raises(KeyboardInterrupt):
        collect(output, plan, tasks, factory, Budget(), **options)

    resumed = []
    summary = collect(output, plan, tasks, lambda task, arm: FakeModel(task, arm, resumed),
                      Budget(), **options, resume=True)
    assert summary["complete_blocks"] == 1
    assert {entry[1] for entry in resumed} == {order[2]}
    rows = [json.loads(line) for line in (output / "observations.jsonl").read_text().splitlines()]
    assert [row["arm"] for row in rows] == order
    assert rows[1]["failure_category"] == "execution_error" and rows[1]["measured_tokens"] is None
    assert sum(row["model_calls"] is None for row in rows) == 1
