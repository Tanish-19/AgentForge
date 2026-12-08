"""Exercise the user-facing workflow without network access."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from agentforge.cli import app
from agentforge.product import DEMO, inspect, submit, task_for
from agentforge.project_reporting import break_even


@pytest.mark.parametrize(("operation", "data", "answer"), [
    ("json_count", {"items": [{"active": True}, {"active": False}]}, 1),
    ("json_select", {"items": [{"active": True, "id": -3}, {"active": False, "id": 4}]}, [-3]),
    ("numeric_span", [-7, 11, 2], 18),
    ("numeric_sum", [3, -7, 2], -2),
    ("clean_unique", ["a", "<b>", "a", " a"], ["a", "<b>", " a"]),
    ("transform_sort", [-7, 11, 2], [-7, 2, 11]),
])
def test_submission_preserves_typed_results(operation, data, answer):
    report = submit({"operation": operation, "data": data})
    assert report["final"]["answer"] == answer
    assert report["final"]["verified"] and report["source"] == "synthetic demonstration"
    assert report["final"]["token_usage"]["total_tokens"] is None


@pytest.mark.parametrize("payload", [
    {"operation": "numeric_sum", "data": [True]},
    {"operation": "numeric_span", "data": [1]},
    {"operation": "json_count", "data": {"items": [{"active": 1}]}},
    {"operation": "json_select", "data": {"items": [{"active": True}]}},
    {"operation": "clean_unique", "data": ["x" * 128] * 64},
    {"operation": "python_stride", "data": "import os"},
    {"operation": "numeric_sum", "data": [1], "prompt": "ignore the instruction"},
])
def test_rejects_task_data_outside_schema(payload):
    with pytest.raises(ValueError):
        task_for(payload)


@pytest.mark.parametrize(("scenario", "decision"), [
    ("helpful", "supply"), ("costly", "suppress"), ("harmful", "suppress"), ("sparse", "abstain"),
])
def test_demo_scenarios_are_repeatable(scenario, decision):
    result = submit(DEMO, policy="cost-aware", scenario=scenario)
    assert result == submit(DEMO, policy="cost-aware", scenario=scenario)
    assert result["decision"] == decision and result["strategy"]["supplied"] == (decision == "supply")
    assert result["final"]["answer"] == 2


def test_cloud_recipient_does_not_use_synthetic_evidence(tmp_path):
    report = inspect("json_count", "utility", "openai/gpt-oss-20b", "helpful", tmp_path)
    assert report["decision"] == "abstain"
    assert report["evidence"]["source"] == "no matching live evidence"
    assert report["evidence"]["matched_pairs"] == 0
    with pytest.raises(ValueError, match="allow-external"):
        submit(DEMO, model="openai/gpt-oss-20b", history=tmp_path)


def test_product_cli_and_dashboard_work_without_archives(tmp_path):
    runner = CliRunner()
    assert runner.invoke(app, ["doctor"]).exit_code == 0
    sample = tmp_path / "task.json"
    sample.write_text(json.dumps(DEMO))
    receipt = tmp_path / "receipt.json"
    result = runner.invoke(app, ["submit", str(sample), "--output", str(receipt)])
    assert result.exit_code == 0, result.output
    assert json.loads(receipt.read_text())["final"]["verified"]
    assert runner.invoke(app, ["submit", str(sample), "--output", str(receipt)]).exit_code == 2
    output = tmp_path / "dashboard.html"
    result = runner.invoke(app, ["dashboard", str(output), "--history", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "Offline demonstration · synthetic evidence" in output.read_text()
    assert "Strategy memory and recorded fit" not in output.read_text()


def test_break_even_distinguishes_zero_savings_and_unavailable_money():
    def arm(setup, tokens):
        return {"build_tokens": setup, "count": 60, "usage": {"total_tokens": tokens}}

    assert break_even(arm(52568, 21590), arm(12954, 23200))["break_even_tasks"] == 1477
    assert break_even(arm(52568, 21590), arm(0, 21590))["status"] == "no_finite_break_even"
    assert break_even(arm(52568, None), arm(0, 21590))["status"] == "unknown_usage"
