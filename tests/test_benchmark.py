import json
from dataclasses import replace

import pytest
from typer.testing import CliRunner

from agentforge.budget import Budget, BudgetStop, Ledger
from agentforge.cli import app
from agentforge.dataset import freeze, load
from agentforge.results import score, summarize
from agentforge.tasks import ASSIGNMENTS, REGISTRY, SPLITS, generate
from agentforge.verifiers import reference, verify


def test_frozen_dataset_reproducible_and_isolated(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    seal = freeze(first, (101, 203), 3)
    assert freeze(second, (101, 203), 3) == seal
    assert {file.name: file.read_bytes() for file in first.iterdir()} == {
        file.name: file.read_bytes() for file in second.iterdir()
    }
    _, splits = load(first, seal)
    assert all(len(tasks) == 36 for tasks in splits.values())
    assert len({task.id for tasks in splits.values() for task in tasks}) == 108
    assert len({name for names in ASSIGNMENTS.values() for name in names}) == 18
    assert set(REGISTRY) == {task.template for tasks in splits.values() for task in tasks}
    with pytest.raises(FileExistsError):
        freeze(first, (7,), 1)
    with pytest.raises(ValueError, match="externally supplied"):
        load(first, "bad")
    with (first / "heldout.jsonl").open("ab") as corrupted:
        corrupted.write(b"\n")
    with pytest.raises(ValueError, match="shard hash mismatch"):
        load(first)


# Independent golden inputs for each template and explicit wrong candidates.
@pytest.mark.parametrize(("split", "fixture", "expected"), [
    ("learning", "group,units,rate\nA,3,2\nB,5,4", 8),
    ("learning", '[" a "," b"]', ["a", "b"]),
    ("learning", "[2,3,8]", 13),
    ("learning", "[7,2,3]", [3, 2, 7]),
    ("learning", '{"result":{"value":7},"value":8}', 7),
    ("learning", "print(sum(range(2, 5)) + 6)", 15),
    ("validation", "group,units,rate\nA,3,2\nB,5,4\nA,8,1", 11),
    ("validation", '["a","b","a"]', ["a", "b"]),
    ("validation", "[34,21,26]", 13),
    ("validation", "[2,4,3]", [2, 3, 4]),
    ("validation", '{"items":[{"active":true},{"active":false},{"active":true}]}', 2),
    ("validation", "values = [3, 7, 5, 9, 8]\nprint(sum(values[::2]))", 16),
    ("heldout", "group,units,rate\nA,3,2\nB,5,4\nA,8,1", 34),
    ("heldout", '[" A"," B ","a "," C"]', ["a", "b", "c"]),
    ("heldout", "[78,81,67,61,76]", 76),
    ("heldout", "[[3,4],[8,5]]", [1, -3]),
    ("heldout", '{"items":[{"id":3,"active":true},{"id":2,"active":false}]}', [3]),
    ("heldout", "values = [3, 7, 5, 9, 8]\nprint((values[-2] + values[0]) % 5)", 2),
])
def test_golden_verifiers(split, fixture, expected, request):
    index = request.node.callspec.indices["split"] % 6
    task = replace(generate(split, (101,), 1)[index], fixture=fixture)
    assert reference(task) == expected
    assert verify(task, expected)
    assert verify(task, json.dumps(expected))
    assert not verify(task, {"result": expected})
    assert not verify(task, True)
    assert not verify(task, f"Result: {expected}")


@pytest.mark.parametrize("split", SPLITS)
def test_all_generated_tasks_scorable(split):
    for task in generate(split, (101, 203, 307), 4):
        assert verify(task, reference(task))


def test_budget_enforces_request_and_tool_limits():
    ledger = Ledger(Budget(max_model_calls=1, max_tool_calls=1), "measured")
    event, limit, remaining = ledger.start_request({"prompt": "test"}, "action")
    assert limit == 256 and remaining > 0
    ledger.finish_request(event, None)
    assert event["token_source"] == "unavailable"
    ledger.start_tool("read_fixture")
    with pytest.raises(BudgetStop, match="tool_call_budget"):
        ledger.start_tool("final_answer")

    ledger = Ledger(Budget(max_model_calls=1), "measured")
    ledger.start_request({}, "action")
    with pytest.raises(BudgetStop, match="model_call_budget"):
        ledger.start_request({}, "fallback")


def test_cli_freeze_and_heldout_gate(tmp_path):
    cli = CliRunner()
    dataset = str(tmp_path / "data")
    assert cli.invoke(app, ["generate", dataset, "--seed", "101", "--per-template", "1"]).exit_code == 0
    assert cli.invoke(app, ["verify-dataset", dataset]).exit_code == 0
    assert cli.invoke(app, ["generate", dataset, "--seed", "101"]).exit_code == 2
    result = cli.invoke(app, ["run", dataset, str(tmp_path / "output"), "--model", "qwen3:0.6b", "--split", "heldout"])
    assert result.exit_code == 2
    assert "entire split" in result.output


def test_failure_spend_counted_and_absent_usage_disables_ratio():
    task = replace(generate("validation", (101,), 1)[2], fixture="[9,3,2]")
    row = {
        "task_id": task.id, "candidate": 7, "failure_category": None, "elapsed_seconds": 1,
        "family": task.family, "model_calls": 1, "tool_calls": 1, "provider_retries": 0,
        "corrective_retries": 0, "error_followup_steps": 0,
        "trace": {"requests": [{"token_source": "measured", "input_tokens": 8, "output_tokens": 2}]},
    }
    good = score(task, row)
    bad = score(task, {**row, "candidate": 9})
    summary = summarize([good, bad], [good])
    assert summary["evaluation_tokens_per_success"] == 20
    assert summary["combined_tokens_per_success"] == 30
    assert summarize([bad, bad])["repeated_failure_task_ids"] == [task.id]
    unknown = {**bad, "trace": {"requests": [{"token_source": "unavailable"}]}}
    summary = summarize([good, unknown])
    assert summary["evaluation_tokens"]["measured_input_subtotal"] == 8
    assert summary["combined_tokens_per_success"] is None


def test_combining_seeds_keeps_repeats_and_rejects_mismatched_profiles():
    from agentforge.results import combine_runs

    keys = (
        "arm", "dataset_manifest_sha256", "split", "provider", "model", "model_metadata",
        "budget", "verifier_sha256", "runner_sha256", "budget_sha256", "temperature",
        "reasoning_effort", "run_kind", "learning_phase", "upstream_commit", "lockfile_sha256",
        "output_limit_parameter", "versions", "system", "python",
    )
    manifest = {**dict.fromkeys(keys, "fixture"), "task_ids": ["unique"], "model_seed": 11}
    row = {"task_id": "unique", "success": False, "objective_correct": False,
           "failure_category": "incorrect_answer", "elapsed_seconds": 1.0,
           "family": "csv", "model_calls": 1, "tool_calls": 1, "provider_retries": 0,
           "corrective_retries": 0, "error_followup_steps": 0,
           "trace": {"requests": [{"token_source": "measured", "input_tokens": 8, "output_tokens": 2}]}}
    combined = combine_runs([(manifest, [row]), ({**manifest, "model_seed": 23}, [row])])
    assert combined["repeated_failure_task_ids"] == ["unique"]
    assert combined["combined_tokens"] == 20
    assert combined["success_wilson_95_descriptive"] is None
    assert set(combined["by_model_seed"]) == {"11", "23"}
    with pytest.raises(ValueError, match="Duplicate"):
        combine_runs([(manifest, [row]), (manifest, [row])])
    with pytest.raises(ValueError, match="differ"):
        combine_runs([(manifest, [row]), ({**manifest, "budget": "different"}, [row])])
    with pytest.raises(ValueError, match="incomplete"):
        combine_runs([(manifest, [])])
