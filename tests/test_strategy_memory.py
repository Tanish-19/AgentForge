import json
import sqlite3
import subprocess
import sys

import pytest

from agentforge.diagnostics import diagnose
from agentforge.memory import StrategyStore, model_identity
from agentforge.results import score
from agentforge.strategies import CATALOG
from agentforge.tasks import generate
from agentforge.verifiers import reference


MODEL = model_identity("ollama", "qwen3:1.7b", "f" * 64)
OTHER = model_identity("openai", "sk-sensitive-model-name", "private-revision")


def task_at(index=0, *, split="validation"):
    return [t for t in generate(split, (101,), 3) if t.family == "json"][index]


def outcome(task, *, number=1, success=True, category="incorrect_answer"):
    return {
        "execution_id": f"{number:032x}", "task_id": task.id, "candidate": "EXAMPLE_PRIVATE_ANSWER",
        "request_messages": ["EXAMPLE_SECRET_PROMPT"], "hidden_reference": "EXAMPLE_HIDDEN_VERIFIER",
        "success": success, "failure_category": None if success else category,
        "elapsed_seconds": 0.2, "model_calls": 1, "tool_calls": 1,
        "error_followup_steps": 0, "provider_retries": 0, "corrective_retries": 0,
        "trace": {"actions": [{"step": 1, "tool_proposals": ["read_fixture", "SECRET_TOOL_NAME"],
                               "error_type": None, "accepted_final": True,
                               "arguments": "EXAMPLE_PRIVATE_ARGUMENT"}],
                  "requests": [{"purpose": "action", "token_source": "measured", "input_tokens": 80,
                                "output_tokens": 10, "raw": "EXAMPLE_RAW_REQUEST"}],
                  "dispatched_tools": ["final_answer"]},
    }


def test_duplicate_provenance_and_restart(tmp_path):
    path = tmp_path / "demo.sqlite"
    task = task_at()
    row = outcome(task)
    with StrategyStore(path, scope="demo") as store:
        strategy = store.record(task, row, model=MODEL)
        assert store.record(task, row, model=MODEL) == strategy
        with pytest.raises(ValueError, match="different evidence"):
            store.record(task, {**row, "model_calls": 2}, model=MODEL)
    with StrategyStore(path, scope="demo") as store:
        target = task_at(1)
        recipe, = store.search(target.instruction, family="json", model=MODEL, excluded_task=target.id)
        assert recipe.id == strategy
        store.record(target, outcome(target, number=2, success=False), model=MODEL, applied=recipe, learn=False)
    output = subprocess.check_output(
        [sys.executable, "-c", "from agentforge.cli import app; app()", "memory", "export", str(path)], text=True)
    entry, = json.loads(output)["strategies"]
    assert entry["verification_status"] == "candidate"
    assert (entry["historical_successes"], entry["historical_failures"], entry["usage_count"]) == (1, 1, 1)
    assert (entry["input_tokens"], entry["output_tokens"]) == (160, 20)
    assert entry["source_execution_id"] == row["execution_id"]
    assert [event["role"] for event in entry["evidence"]] == ["source", "exposure"]
    assert entry["source_model"] == MODEL
    for needle in ("EXAMPLE_", "SECRET_TOOL_NAME", task.fixture):
        assert needle not in output
        assert needle.encode() not in path.read_bytes()


def test_failed_candidate_and_retrieval_scope(tmp_path):
    path = tmp_path / "demo.sqlite"
    task = task_at()
    with StrategyStore(path, scope="demo") as store:
        store.record(task, outcome(task, success=False), model=MODEL)
        assert store.inspect()[0]["verification_status"] == "hypothesis"
        assert not store.search(task.instruction)
        store.record(task, outcome(task, number=2), model=MODEL)
        assert store.search(task.instruction, family="json", model=MODEL)
        assert not store.search(task.instruction, family="json", model=OTHER)
        assert not store.search(task.instruction, family="csv")
        assert not store.search(task.instruction, excluded_task=task.id)
        assert not store.search("wombat")
        assert not store.search(task.instruction, family="json", template="json_select")
        held = task_at(split="heldout")
        with pytest.raises(ValueError, match="write scope"):
            store.record(held, outcome(held, number=3), model=MODEL)
    with pytest.raises(ValueError, match="scope mismatch"):
        StrategyStore(path, scope="research")


def test_transaction_rollback_missing_recipe_and_unsupported_schema(tmp_path):
    path = tmp_path / "demo.sqlite"
    task = task_at()
    with StrategyStore(path, scope="demo") as store:
        with pytest.raises(sqlite3.IntegrityError):
            store.record(task, outcome(task), model=MODEL, applied=CATALOG[task.template])
        assert store.export()["executions"] == []
    with sqlite3.connect(path) as database:
        database.execute("PRAGMA user_version = 999")
    with pytest.raises(ValueError, match="Unsupported"):
        StrategyStore(path)


@pytest.mark.parametrize(("failure", "hypothesis"), [
    ("incorrect_answer", "reasoning_or_instruction_following"),
    ("data_quality", "data_quality"),
    ("code_error", "code_error"),
    ("verifier_error", "verifier_error"),
    ("invalid_tool_arguments", "instruction_following_failure"),
    ("model_call_budget", "budget_exhaustion"),
    ("provider_timeout", "infrastructure_failure"),
])
def test_taxonomy(failure, hypothesis):
    row = outcome(task_at(), success=False, category=failure)
    assert diagnose(row).hypothesis == hypothesis


def test_observed_actions_and_formatting_never_change_scoring():
    task = task_at()
    row = outcome(task)
    row["candidate"] = {"type": "json", "value": reference(task)}
    row["trace"]["actions"][0] = {
        "step": 1, "tool_proposals": ["read_fixture", "final_answer"],
        "error_type": "AgentExecutionError", "accepted_final": False,
    }
    graded = score(task, row)
    assert not graded["success"]
    diagnosis = diagnose(graded)
    assert diagnosis.hypothesis == "incorrect_output_formatting"
    assert "combined_final_call_rejected" in diagnosis.observations
    assert diagnose(outcome(task, success=False) | {"trace": {"actions": [
        {"tool_proposals": ["<unknown>"], "error_type": "AgentToolExecutionError"}
    ]}}).hypothesis == "wrong_tool_selection"


def test_failed_infrastructure_execution_is_recorded_without_recipe(tmp_path):
    task = task_at()
    row = outcome(task, success=False, category="provider_error")
    row["trace"]["requests"][0]["token_source"] = "unavailable"
    with StrategyStore(tmp_path / "memory.sqlite", scope="demo") as store:
        assert store.record(task, row, model=MODEL) is None
        execution, = store.export()["executions"]
        assert execution["input_tokens"] is None
        assert json.loads(execution["trajectory"])["hypothesis"] == "infrastructure_failure"


def test_replayed_execution_cannot_change_evidence_role(tmp_path):
    task = task_at()
    row = outcome(task)
    with StrategyStore(tmp_path / "memory.sqlite", scope="demo") as store:
        store.record(task, row, model=MODEL)
        with pytest.raises(ValueError, match="different strategy evidence"):
            store.record(task, row, model=MODEL, applied=CATALOG[task.template])
