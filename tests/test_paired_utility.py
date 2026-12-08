"""Numerical, isolation, and schedule regressions for paired utility."""

from dataclasses import replace
import math

import pytest

from agentforge.efficiency_study import ARMS, analyze, html_report, neutral_text, schedule, split_panel
from agentforge.reliability import PairedEvidence, estimate
from agentforge.strategies import RECIPES
from agentforge.study_v2 import panels
from agentforge.utility import exact_upper, student_cdf, student_quantile, utility, value

STRATUM = ("strategy", "json", "recipient")


def pairs(n, *, hinted=True, plain=True, tokens=80, offset=0, recipe="strategy",
          family="json", recipient="recipient"):
    return [PairedEvidence(f"test-{i}", (101, 203, 307)[i % 3], recipe, family, recipient,
                           hinted, plain, plain, tokens, 100, 100)
            for i in range(offset, offset+n)]


def test_concordant_successes_and_failures_provide_cost_evidence_only():
    rows = pairs(60, tokens=50)
    low = utility(rows, STRATUM)
    costly = utility(pairs(60, tokens=160), STRATUM)
    assert low.promotion and low.lower > 0
    assert costly.suppressed and costly.upper < 0
    assert estimate(rows, "plain").gains == estimate(rows, "plain").losses == 0
    failed = utility(pairs(60, tokens=50, hinted=False, plain=False), STRATUM)
    assert failed.mean == low.mean
    assert failed.loss_upper == low.loss_upper


def test_accuracy_improvement_and_accuracy_loss_safeguard():
    gain = utility(pairs(60, hinted=True, plain=False, tokens=130), STRATUM)
    assert gain.promotion and gain.mean > .85
    rows = [*pairs(12, hinted=False, tokens=1), *pairs(48, tokens=1, offset=12)]
    harm = utility(rows, STRATUM)
    assert harm.mean > 0 and harm.positive_probability > .9
    assert harm.loss_upper > .05 and harm.suppressed and not harm.promotion


def test_unknown_zero_usage_missing_overhead_and_duplicates():
    row = pairs(1)[0]
    assert value(replace(row, plain_tokens=0), .25, 0) is None
    assert value(replace(row, treatment_tokens=0), .25, 100) is None
    assert value(row, .25, None) is None
    assert utility(pairs(60), STRATUM, overhead=None).pairs == 0
    assert utility([row] * 60, STRATUM).pairs == 1
    with pytest.raises(ValueError, match="Conflicting"):
        utility([row, replace(row, treatment=False)], STRATUM)


def test_sparse_and_conflicting_posterior_abstention_and_hierarchical_scope():
    target = pairs(6, tokens=60)
    siblings = pairs(10, tokens=300, recipe="sibling", offset=100)
    foreign = pairs(60, tokens=1, recipient="other", offset=200)
    pooled = utility(target + siblings, STRATUM)
    standalone = utility(target + siblings, STRATUM, pooling=False)
    assert pooled.mean < standalone.mean
    assert pooled == utility(target + siblings + foreign, STRATUM)
    assert not pooled.promotion and not standalone.promotion
    mixed = utility(pairs(30, tokens=50) + pairs(30, tokens=200, offset=30), STRATUM)
    assert mixed.lower < 0 < mixed.upper and not mixed.promotion


def test_known_student_quantiles_and_exact_accuracy_bound():
    assert student_cdf(1, 1) == pytest.approx(.75)
    assert student_cdf(1, 2) == pytest.approx(.5 + 1 / (2 * math.sqrt(3)))
    assert student_quantile(.975, 10) == pytest.approx(2.22813885)
    assert exact_upper(0, 60) == pytest.approx(1 - .05 ** (1/60))


def test_reversible_suppression_and_overhead():
    expensive = pairs(15, tokens=250)
    assert utility(expensive, STRATUM).suppressed
    assert utility(expensive + pairs(90, tokens=35, offset=15), STRATUM).promotion
    assert utility(pairs(60, tokens=60), STRATUM).promotion
    assert not utility(pairs(60, tokens=60), STRATUM, overhead=100).promotion


def test_schedule_reuses_only_identical_prompts_and_separates_transfer():
    from pathlib import Path

    main, transfer = split_panel(panels(Path("benchmarks/pilot-v1"))["evaluation"])
    assert (len(main), len(transfer)) == (60, 12)
    assert not {t.id for t in main} & {t.id for t in transfer}
    recipes = [RECIPES[task.template] for task in main[::10]]
    choices = {recipe.id: {key: {"promotion": False} for key in ("utility", "cost-aware")} for recipe in recipes}
    plan = schedule(main, recipes, choices)
    assert len(plan) == 240 and sum(len(row["logical_arms"]) for row in plan) == 360
    for row in plan:
        if "plain" in row["logical_arms"]:
            assert set(row["logical_arms"]) == {"plain", "utility", "cost-aware"}
            assert row["hint"] == ""
    assert all(abs(len(neutral_text(recipe.description)) - len(recipe.description)) <= 24 for recipe in recipes)


def test_analysis_preserves_unknown_cost_and_reports_physical_vs_logical(tmp_path):
    physical = []
    for i in range(3):
        for arms, amount, hint in ((["plain", "utility", "cost-aware"], 20, 0), (["similarity"], 40, 60),
                                   (["neutral"], 30, 60), (["irrelevant"], 35, 60)):
            physical.append({"task_id": str(i), "family": "json", "success": True, "elapsed_seconds": .2,
                             "model_calls": 1, "tool_calls": 2, "provider_retries": 0,
                             "selection_seconds": dict.fromkeys(arms, 0.001), "logical_arms": arms, "hint_bytes": hint,
                             "trace": {"requests": [{"token_source": "measured", "input_tokens": amount, "output_tokens": 1}],
                                       "dispatched_tools": ["read_fixture"]},
                             "tokens": {"total_tokens": amount + 1}})
    report = analyze(physical, 100, 200, draws=50)
    assert report["physical_arms"] == 12 and report["logical_arms"] == 18
    assert set(report["arm_metrics"]) == set(ARMS)
    assert report["arm_metrics"]["cost-aware"]["abstentions"] == 3
    assert report["arm_metrics"]["cost-aware"]["total_tokens"] == 363
    assert not report["exploratory_signal"]
    physical[0]["trace"]["requests"][0]["token_source"] = "unavailable"
    physical[0]["tokens"]["total_tokens"] = None
    partial = analyze(physical, 100, 200, draws=50)
    assert partial["physical_usage"]["total_tokens"] is None
    assert partial["contrasts_vs_similarity"]["cost-aware"]["cost_upper_95"] is None
    html_report(tmp_path / "report.html", {**partial, "model": "<script>"})
    page = (tmp_path / "report.html").read_text()
    assert "&lt;script&gt;" in page and "<script>" not in page


def test_cli_utility_inspection_uses_read_only_scoped_evidence(tmp_path):
    import json
    from typer.testing import CliRunner
    from agentforge.cli import app
    from agentforge.reliability import ReliabilityStore

    path = tmp_path / "synthetic.sqlite"
    with ReliabilityStore(path, scope="synthetic", cohort="example") as store:
        store.add_synthetic(pairs(60, tokens=50))
        snapshot = store.fingerprint()
    args = ["efficiency", "inspect", str(path), "example", "strategy", "json", "recipient"]
    cli = CliRunner()
    result = cli.invoke(app, [*args, "--scope", "synthetic"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["decision"] == "promote"
    assert json.loads(result.output)["snapshot_sha256"] == snapshot
    assert cli.invoke(app, args).exit_code == 2


def test_dashboard_labels_unmeasured_cost_and_requires_completed_reports(tmp_path):
    import json
    from agentforge.efficiency_dashboard import PANELS, render

    locations = []
    for design, _, n in PANELS:
        path = tmp_path / design
        path.mkdir()
        locations.append(path)
        (path / "analysis.html").write_text("<!doctype html>")
        (path / "analysis.json").write_text(json.dumps({
            "design": design, "model": "<model>", "pairs": n, "physical_arms": n * 4,
            "arm_metrics": {"plain": {"successes": n, "count": n, "abstentions": 0,
                                      "usage": {"total_tokens": None, "measured_input_subtotal": 10,
                                                "measured_output_subtotal": 2}, "tokens_per_success": None}}
        }))
    output = tmp_path / "dashboard.html"
    render(output, *locations)
    markup = output.read_text()
    assert "12 measured" in markup and "Unknown" in markup and "&lt;model&gt;" in markup
    (locations[1] / "analysis.html").unlink()
    with pytest.raises(ValueError, match="both completed"):
        render(output, *locations)
