from dataclasses import replace

import pytest

from agentforge.reliability import PairedEvidence, ReliabilityStore, eligible_blocks, estimate
from agentforge.selection import SelectionPolicy, select
from agentforge.strategies import CATALOG, Recipe

RECIPE = CATALOG["json_count"]
QUERY = "Count the active items in JSON."


def pairs(outcome, *, start=0, count=12, family="json", recipient="model-a",
          strategy=RECIPE.id, treatment_tokens=220):
    return [PairedEvidence(f"synthetic-{i}", (101, 203, 307)[i % 3], strategy, family, recipient,
                           *outcome, treatment_tokens, 200, 210) for i in range(start, start + count)]


def test_known_beta_posterior_and_concordance():
    rows = pairs((True, False, False), count=6) + pairs((True, True, True), start=6, count=2)
    p = estimate(rows, "plain")
    assert (p.gains, p.losses, p.both_success, p.both_fail) == (6, 0, 2, 0)
    assert p.posterior_mean == 7 / 8
    assert p.probability_harm == pytest.approx(0.5 ** 7)
    assert p.credible_interval_95 == pytest.approx((0.025 ** (1 / 7), 0.975 ** (1 / 7)))
    assert p.supported and p.conservative_lift > 0
    assert not estimate(rows[:3], "plain").supported


def test_conflicting_controls_and_cold_start_abstain(tmp_path):
    with ReliabilityStore(tmp_path / "test.sqlite", scope="synthetic", cohort="example") as db:
        db.add_synthetic(pairs((True, False, True)))
        modes = {
            mode: select(QUERY, [RECIPE], family="json", recipient="model-a",
                         policy=SelectionPolicy(mode), store=db)
            for mode in ("plain", "similarity", "reliability")
        }
        assert modes["plain"] is None and modes["similarity"].recipe == RECIPE
        assert modes["reliability"] is None
        assert select(QUERY, [RECIPE], family="json", recipient="new-model",
                      policy=SelectionPolicy("reliability"), store=db) is None
        assert estimate(db.rows(RECIPE.id, "json", "model-a"), "shuffled_irrelevant").both_success == 12


def test_suppression_persists_and_can_reverse(tmp_path):
    path = tmp_path / "test.sqlite"
    losses = pairs((False, True, True), count=6)
    with ReliabilityStore(path, scope="synthetic", cohort="example") as db:
        db.add_synthetic(losses)
        db.add_synthetic(losses)
        assert estimate(db.rows(RECIPE.id, "json", "model-a"), "plain").harmful
        assert db.db.execute("SELECT suppressed FROM suppression_event").fetchall() == [(1,)]
        assert select(QUERY, [RECIPE], family="json", recipient="model-a",
                      policy=SelectionPolicy("reliability"), store=db) is None
        with pytest.raises(ValueError, match="Conflicting"):
            db.add_synthetic([replace(losses[0], plain=False)])
        assert len(db.rows(RECIPE.id, "json", "model-a")) == 6
    with ReliabilityStore(path, scope="synthetic", cohort="example") as db:
        db.add_synthetic(pairs((True, False, False), start=6, count=30))
        assert db.db.execute("SELECT suppressed FROM suppression_event ORDER BY id").fetchall() == [(1,), (0,)]
        assert len(db.rows(RECIPE.id, "json", "model-a")) == 36
        assert select(QUERY, [RECIPE], family="json", recipient="model-a",
                      policy=SelectionPolicy("reliability"), store=db).recipe == RECIPE
        snapshot = db.fingerprint()
        assert db.contains_recipient_task("model-a", losses[0].task)
    with ReliabilityStore(path, scope="synthetic", cohort="example", read_only=True) as db:
        assert db.fingerprint() == snapshot
    with pytest.raises(ValueError, match="source"):
        ReliabilityStore(path, scope="live", cohort="example")


def test_evidence_is_disjoint_across_recipients_and_families(tmp_path):
    with ReliabilityStore(tmp_path / "test.sqlite", scope="synthetic", cohort="example") as db:
        db.add_synthetic(pairs((True, False, False)))
        db.add_synthetic(pairs((False, True, True), recipient="model-b"))
        db.add_synthetic(pairs((False, True, True), family="other-family", start=20))
        assert estimate(db.rows(RECIPE.id, "json", "model-a"), "plain").gains == 12
        assert estimate(db.rows(RECIPE.id, "json", "model-b"), "plain").harmful
        assert estimate(db.rows(RECIPE.id, "other-family", "model-a"), "plain").harmful
        with pytest.raises(ValueError, match="Conflicting"):
            db.add_synthetic(pairs((True, False, False), family="other-family"))


def test_balanced_gains_and_losses_have_uncertain_lift():
    rows = pairs((True, False, False), count=6) + pairs((False, True, True), start=6, count=6)
    p = estimate(rows, "plain")
    assert p.supported and not p.harmful and p.conservative_lift < 0
    assert p.posterior_mean == 0.5
    assert p.credible_interval_95[0] < 0.5 < p.credible_interval_95[1]


def test_cost_aware_ranks_cheap_and_charges_overheads(tmp_path):
    cheaper = Recipe("cheaper", "json", RECIPE.description, RECIPE.applicability, "synthetic")
    with ReliabilityStore(tmp_path / "test.sqlite", scope="synthetic", cohort="example") as db:
        db.add_synthetic(pairs((True, False, False), treatment_tokens=1200))
        db.add_synthetic(pairs((True, False, False), start=20, strategy=cheaper.id))
        policy = SelectionPolicy("cost-aware", token_penalty=0.0002, extraction_tokens=300,
                                 extraction_horizon=10, retrieval_tokens=7)
        result = select(QUERY, [RECIPE, cheaper], family="json", recipient="model-a", policy=policy, store=db)
        assert result.recipe == cheaper
        assert result.incremental_token_estimate == max(result.context_estimate, 20) + 30 + 7
        assert select(QUERY, [cheaper], family="json", recipient="model-a",
                      policy=SelectionPolicy("cost-aware"), store=db) is None
        assert select(QUERY, [cheaper], family="json", recipient="model-a",
                      policy=replace(policy, context_limit=1), store=db) is None
        assert select(QUERY, [cheaper], family="json", recipient="model-a",
                      policy=replace(policy, extraction_tokens=100_000), store=db) is None


def block(source="scripted"):
    return [dict(task_id="fixture", family="json", template="json_count", model_seed=11, dataset_seed=101,
                 arm=arm, strategy_id=strategy, supply_status="response_observed" if strategy else "absent",
                 applicable_for_task=applicable, failure_category=None, measured_tokens=123,
                 token_sources={source: 1}, verified_success=arm == "similarity")
            for arm, strategy, applicable in (("plain", None, None), ("similarity", RECIPE.id, True),
                                               ("shuffled_irrelevant", "irrelevant", False))]


def test_eligibility_rejects_scripted_missing_unknown_and_unobserved():
    scripted = block()
    assert eligible_blocks(scripted, recipient="model-a", token_source="measured") == []
    assert len(eligible_blocks(scripted, recipient="model-a", token_source="scripted")) == 1
    live = block("measured")
    assert len(eligible_blocks(live, recipient="model-a", token_source="measured")) == 1
    assert eligible_blocks(live[:2], recipient="model-a", token_source="measured") == []
    for change in ({"measured_tokens": None}, {"token_sources": {"measured": 1, "unavailable": 1}},
                   {"supply_status": "attempted"}, {"failure_category": "provider_error"},
                   {"failure_category": "tool_call_budget"}):
        assert eligible_blocks([*live[:2], {**live[2], **change}], recipient="model-a", token_source="measured") == []
    with pytest.raises(ValueError, match="repeated"):
        eligible_blocks([*live, live[0]], recipient="model-a", token_source="measured")


def test_live_database_refuses_synthetic_write(tmp_path):
    with ReliabilityStore(tmp_path / "live.sqlite", scope="live", cohort="example") as db:
        with pytest.raises(ValueError, match="Synthetic"):
            db.add_synthetic(pairs((True, False, False)))
        assert db.rows(RECIPE.id, "json", "model-a") == []


def test_import_rejects_scripted_exposure_receipt(tmp_path):
    import json
    import sqlite3

    exposure = tmp_path / "scripted"
    exposure.mkdir()
    with sqlite3.connect(exposure / "exposures.sqlite") as connection:
        connection.execute("CREATE TABLE experiment (id,manifest)")
        receipt = {"run_kind": "scripted", "experiment_id": "mock",
                   "model": {}, "plan": {}}
        connection.execute("INSERT INTO experiment VALUES (?,?)", ("mock", json.dumps(receipt)))
    with ReliabilityStore(tmp_path / "isolated-test.sqlite", scope="live", cohort="example") as store:
        with pytest.raises(ValueError, match="Exposure source"):
            store.import_live(exposure, tmp_path / "missing-qualification", [])
        assert store.db.execute("SELECT count(*) FROM paired_evidence").fetchone() == (0,)


def test_repeated_evidence_does_not_increase_support_and_batch_conflicts_roll_back(tmp_path):
    with ReliabilityStore(tmp_path / "paired.sqlite", scope="synthetic", cohort="example") as store:
        rows = pairs((True, False, False), count=5)
        store.add_synthetic(rows)
        store.add_synthetic(rows)
        assert not estimate(store.rows(RECIPE.id, "json", "model-a"), "plain").supported
        conflicting = [*pairs((True, False, False), start=10, count=2), replace(rows[0], plain=True)]
        with pytest.raises(ValueError, match="Conflicting"):
            store.add_synthetic(conflicting)
        assert store.rows(RECIPE.id, "json", "model-a") == rows


def test_complete_concordance_is_not_proof_of_strategy_utility():
    result = estimate(pairs((True, True, True)), "plain")
    assert result.both_success == 12
    assert result.posterior_mean == 0.5
    assert not result.supported
