"""Deterministic checks for the separately registered study and analysis."""

import json
from pathlib import Path

import pytest
from smolagents.models import ChatMessage, MessageRole, Model
from smolagents.monitoring import TokenUsage
from typer.testing import CliRunner

from agentforge.cli import app
from agentforge.checkpoint import open_checkpoint
from agentforge.qualification import assess
from agentforge.reliability import PairedEvidence, ReliabilityStore, estimate
from agentforge.strategies import CATALOG
from agentforge.study_v2 import eligibility, panels, registration, run_phase
from agentforge.study_v2_evaluation import EVAL_ARMS, evaluation_report, exact_loss_upper, plan, read_phase

PILOT = Path("benchmarks/pilot-v1")


def test_registration_pins_fresh_disjoint_panels():
    manifest = registration(Path("EXPERIMENTAL_PROTOCOL_V2.md"), PILOT)
    assert manifest == json.loads(Path("benchmarks/development-v2/registration.json").read_text())
    assert [len(items) for items in panels(PILOT).values()] == [36, 36, 90]
    assert len({t.fixture for items in panels(PILOT).values() for t in items}) == 162


def receipt(task, success=True, arm="plain", tokens=120, token_source="measured"):
    request = {"token_source": token_source, "input_tokens": tokens if token_source != "unavailable" else None,
               "output_tokens": 0 if token_source != "unavailable" else None, "finish_reason": "stop"}
    return {"task_id": task.id, "family": task.family, "success": success, "failure_category": None,
            "arm": arm, "strategy_id": "hint" if arm != "plain" else None, "elapsed_seconds": 1.0,
            "trace": {"requests": [request]}}


def test_v2_prospective_gate_accepts_strong_baselines_and_v1_does_not():
    tasks = panels(PILOT)["eligibility"]
    rows = [receipt(t) for t in tasks]
    assert eligibility(rows, tasks)["eligible"]
    assert not assess(rows, [t.id for t in tasks])["qualified"]
    for row in rows:
        if row["family"] == "python":
            row["success"] = False
    assert not eligibility(rows, tasks)["eligible"]
    rows = [receipt(t) for t in tasks]
    rows[0]["trace"]["requests"][0]["token_source"] = "unavailable"
    assert not eligibility(rows, tasks)["eligible"]


def test_fixed_fit_and_eval_control_schedules(tmp_path):
    samples = panels(PILOT)
    recipes = [CATALOG[task.template] for task in samples["eligibility"][:6]]
    fit = plan(samples["fit"], recipes, identity="example", fixed_timing=True)
    assert fit == plan(samples["fit"], recipes, identity="example", fixed_timing=True)
    assert len(fit) == 108
    for offset in range(0, len(fit), 3):
        block = {r["arm"]: r for r in fit[offset:offset+3]}
        assert abs(block["similarity"]["hint_bytes"] - block["shuffled_irrelevant"]["hint_bytes"]) <= 24
        assert len({r["task_id"] for r in block.values()}) == 1
        assert block["similarity"]["strategy_id"] != block["shuffled_irrelevant"]["strategy_id"]
    path = tmp_path / "synthetic.sqlite"
    with ReliabilityStore(path, scope="synthetic", cohort="example") as store:
        before = store.fingerprint()
        evaluation = plan(samples["evaluation"], recipes, identity="example", store=store,
                          build_tokens=0, fixed_timing=True)
        assert len(evaluation) == 450
        assert all(r["strategy_id"] is None for r in evaluation if r["arm"] in {"reliability", "cost-aware"})
        assert store.fingerprint() == before


def test_paired_bootstrap_tracks_losses_and_withholds_incomplete_cost():
    tasks = panels(PILOT)["evaluation"]
    rows = [receipt(task, success=not (i == 0 and arm == "cost-aware"), arm=arm,
                    tokens=50 if arm == "cost-aware" else 120)
            for i, task in enumerate(tasks) for arm in EVAL_ARMS]
    result = evaluation_report(rows, dict.fromkeys(EVAL_ARMS, 0), draws=50)
    cost = result["contrasts_vs_similarity"]["cost-aware"]
    assert cost["losses"] == 1 and cost["gains"] == 0
    assert cost["cost_ratio"] < 0.5 and cost["intervals_95"]["cost_ratio"][1] < 1
    assert cost["loss_upper_97_5"] > 0.05 and not result["exploratory_signal"]
    assert exact_loss_upper(0, 90) == pytest.approx(1 - 0.025 ** (1 / 90))
    rows[0] = receipt(tasks[0], arm="plain", token_source="unavailable")
    result = evaluation_report(rows, dict.fromkeys(EVAL_ARMS, 0), draws=50)
    assert result["arm_metrics"]["plain"]["tokens_per_success"] is None
    assert result["contrasts_vs_similarity"]["plain"]["cost_ratio"] is None


def test_posterior_deduplicates_and_rejects_mixed_recipient():
    record = PairedEvidence("t", 1, "s", "json", "synthetic-qwen", True, False, False, 20, 10, 15)
    assert estimate([record] * 12, "plain").pairs == 1
    duplicate = PairedEvidence("t", 1, "s", "json", "other", True, False, False, 20, 10, 15)
    with pytest.raises(ValueError, match="one strategy"):
        estimate([record, duplicate], "plain")


class ScriptedModel(Model):
    def generate(self, messages, **kwargs):
        return ChatMessage(role=MessageRole.ASSISTANT, content="<code>\nfinal_answer(0)\n</code>",
                           token_usage=TokenUsage(input_tokens=20, output_tokens=5))


def test_scripted_checkpoint_is_recoverable_and_refused_for_live_fit(tmp_path):
    path = tmp_path / "scripted"
    task = panels(PILOT)["fit"][0]
    manifest = {"phase": "fit"}
    schedule = [{"task_id": task.id, "arm": "plain", "hint": ""}]
    model = ScriptedModel(model_id="offline")
    rows = run_phase(path, manifest, [task], schedule, model, key="", token_source="scripted",
                     pace_requests=lambda _: None)
    recovered = run_phase(path, manifest, [task], schedule, model, key="", token_source="scripted",
                          resume=True, pace_requests=lambda _: pytest.fail("Resume redispatched an arm"))
    assert json.loads(json.dumps(rows)) == recovered
    with pytest.raises(ValueError, match="registered live"):
        read_phase(path, manifest, [task], phase="fit", expected=schedule)


def test_interrupted_arm_is_preserved_with_unknown_usage(tmp_path):
    task = panels(PILOT)["fit"][0]
    path = tmp_path / "started"
    path.mkdir()
    plan = [{"task_id": task.id, "arm": "plain", "hint": ""}]
    manifest = {"phase": "fit"}
    with open_checkpoint(path) as checkpoint:
        checkpoint.open_run({**manifest, "plan": plan, "token_source": "scripted", "run_id": "test"}, resume=False)
        checkpoint.begin(f"{task.id}:plain")
    rows = run_phase(path, manifest, [task], plan, ScriptedModel(model_id="offline"), key="",
                     token_source="scripted", resume=True,
                     pace_requests=lambda _: pytest.fail("Resume redispatched an interrupted arm"))
    assert rows[0]["engine_state"] == "interrupted"
    assert rows[0]["tokens"]["total_tokens"] is None
    assert rows[0]["tokens"]["requests_by_token_source"] == {"unavailable": 1}


def test_frozen_supported_stratum_applies_only_to_its_own_family(tmp_path):
    specimens = panels(PILOT)
    recipes = [CATALOG[task.template] for task in specimens["eligibility"][:6]]
    recipe = CATALOG["json_count"]
    with ReliabilityStore(tmp_path / "scratch.sqlite", scope="synthetic", cohort="example") as store:
        store.add_synthetic([PairedEvidence(str(i), i % 3, recipe.id, "json", "example",
                                             True, False, False, 105, 100, 100) for i in range(15)])
        fingerprint = store.fingerprint()
        results = plan(specimens["evaluation"], recipes, identity="example", store=store,
                       build_tokens=0, fixed_timing=True)
        weighted = [item for item in results if item["arm"] == "reliability" and item["strategy_id"]]
        assert len(weighted) == 15
        assert {item["strategy_id"] for item in weighted} == {recipe.id}
        assert store.fingerprint() == fingerprint


def test_cli_can_inspect_and_rank_an_isolated_synthetic_store(tmp_path):
    runner = CliRunner()
    path = tmp_path / "synthetic.sqlite"
    recipe = CATALOG["json_count"]
    with ReliabilityStore(path, scope="synthetic", cohort="demo") as store:
        store.add_synthetic([PairedEvidence(str(i), i % 3, recipe.id, "json", "model",
                                             True, False, False, 110, 100, 105) for i in range(8)])
    response = runner.invoke(app, ["reliability", "inspect", str(path), "demo", recipe.id, "json", "model",
                                   "--scope", "synthetic"])
    assert response.exit_code == 0, response.output
    assert json.loads(response.output)["comparisons"]["plain"]["gains"] == 8
    ranked = runner.invoke(app, ["reliability", "rank", str(path), "demo", "Count active JSON items", "json", "model",
                                "--scope", "synthetic", "--strategy-key", recipe.key])
    assert ranked.exit_code == 0, ranked.output
    assert json.loads(ranked.output)["rankings"][0]["recipe"]["key"] == recipe.key
