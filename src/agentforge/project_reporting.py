"""Recorded-cost projections and presentation of archived evidence."""

from fractions import Fraction
from html import escape
import json
from math import ceil
from pathlib import Path

from .efficiency_study import fit_snapshot, policy_receipt
from .product import DEMO, submit
from .reliability import estimate


def break_even(candidate: dict, reference: dict) -> dict:
    """Compare entire campaign setup and mean recipient tokens per attempt."""
    values = [(arm["build_tokens"], arm["usage"]["total_tokens"], arm["count"])
              for arm in (candidate, reference)]
    if any(setup is None or tokens is None or not count for setup, tokens, count in values):
        return {"status": "unknown_usage", "incremental_setup_tokens": None,
                "recurring_savings_per_task": None, "break_even_tasks": None}
    (setup, total, count), (other_setup, other_total, other_count) = values
    acquisition = setup - other_setup
    savings = Fraction(other_total, other_count) - Fraction(total, count)
    horizon = ceil(acquisition / savings) if acquisition > 0 and savings > 0 else None
    if acquisition > 0:
        status = "projected" if savings > 0 else "no_finite_break_even"
    else:
        status = "no_incremental_setup_to_recover"
    return {"status": status, "incremental_setup_tokens": acquisition,
            "recurring_savings_per_task": float(savings), "break_even_tasks": horizon}


def cost_analysis(history: Path) -> dict:
    names = (("cost-aware", "similarity"), ("cost-aware", "plain"), ("cost-aware", "neutral"),
             ("similarity", "plain"), ("similarity", "neutral"), ("irrelevant", "similarity"))
    report = json.loads((history / "efficiency-v1-evaluation" / "analysis.json").read_text())
    if report["design"] != "efficiency-validation-v1" or report["pairs"] != 60:
        raise ValueError("Expected the completed 60-task efficiency report")
    metrics = report["arm_metrics"]
    projections = []
    for arm, comparator in names:
        a, b = metrics[arm], metrics[comparator]
        projections.append({"policy": arm, "against": comparator,
                            **break_even(a, b), "observed_equal_success_count": a["successes"] == b["successes"]})
    return {"source": "exploratory 60-task report", "projection_unit": "token cost per attempted task",
            "assumption": "Recurring costs and verified success rates stay fixed as task volume changes",
            "arms": {name: {"build_and_fit_tokens": row["build_tokens"], "verified": row["successes"],
                            "observed_tasks": row["count"], "recipient_tokens": row["usage"]["total_tokens"],
                            "recipient_tokens_per_task": row["usage"]["total_tokens"]/row["count"]
                            if row["usage"]["total_tokens"] is not None else None}
                     for name, row in metrics.items()}, "projections": projections}


def table(headers, rows):
    columns = "".join(f"<th scope='col'>{escape(str(h))}</th>" for h in headers)
    data = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f"<div class='scroll'><table><thead><tr>{columns}</tr></thead><tbody>{data}</tbody></table></div>"


def evidence_sections(history: Path) -> str:
    parts = []
    eligibility = history / "qwen-development-v2-eligibility"
    fitting = history / "qwen-development-v2-fit"
    if all((directory / "checkpoint.sqlite").is_file() for directory in (eligibility, fitting)):
        evidence, recipes, recipient, build, fit, cohort, *_ = fit_snapshot(eligibility, fitting)
        policies = policy_receipt(evidence, recipes, recipient, build + fit)
        rows = []
        pairs = []
        for recipe in recipes:
            matched = [r for r in evidence if r.strategy == recipe.id]
            accuracy = estimate(matched, "plain")
            marginal, full = (policies[recipe.id][key] for key in ("utility", "cost-aware"))
            lo, hi = accuracy.credible_interval_95
            rows.append((recipe.key, recipe.id, recipe.description, accuracy.pairs,
                         f"{accuracy.gains} / {accuracy.losses}", f"{lo:.3f} to {hi:.3f}",
                         f"{marginal['mean']:.3f} [{marginal['lower']:.3f}, {marginal['upper']:.3f}]",
                         "Suppressed" if marginal["suppressed"] else "Promoted" if marginal["promotion"] else "Abstain",
                         f"{full['mean']:.3f} [{full['lower']:.3f}, {full['upper']:.3f}]",
                         "Suppressed" if full["suppressed"] else "Promoted" if full["promotion"] else "Abstain"))
            pairs.extend((r.task, r.seed, recipe.key, r.treatment, r.plain, r.control,
                          r.treatment_tokens, r.plain_tokens, r.control_tokens) for r in matched)
        parts.append(
            "<section id='memory'><h2>Strategy memory and recorded fit</h2>"
            "<p>Exploratory V2 evidence. Accuracy intervals refer to the treatment win probability among discordant pairs. "
            "Utility intervals describe the posterior mean. Cost-aware values include the recorded setup over 60 tasks.</p>"
            f"<p>Fit receipt <code>{escape(cohort)}</code><br>Recipient <code>qwen/qwen3.8-27b</code></p>"
            + table(("Recipe", "Strategy ID", "Reviewed procedure", "Pairs", "Gains / losses", "Accuracy 95% interval",
                     "Utility [95% interval]", "Utility decision", "Full-cost utility [95% interval]",
                     "Cost-aware decision"), rows)
            + "<details><summary>Paired observations</summary>"
            + table(("Task ID", "Seed", "Recipe", "Hint verified", "Plain verified", "Control verified", "Hint tokens",
                     "Plain tokens", "Control tokens"), pairs) + "</details></section>"
        )
    if (history / "efficiency-v1-evaluation" / "analysis.json").is_file():
        costs = cost_analysis(history)
        parts.append("<section><h2>Amortized token cost</h2><p>Projections assume the observed marginal task costs remain fixed.</p>"
                     + table(("Policy", "Reference", "Extra setup", "Recurring tokens saved per attempt", "Break-even attempts"),
                             [(p["policy"], p["against"], p["incremental_setup_tokens"],
                               round(p["recurring_savings_per_task"], 2) if p["recurring_savings_per_task"] is not None else "Unknown",
                               p["break_even_tasks"] if p["break_even_tasks"] is not None else
                               "None" if p["status"] == "no_finite_break_even" else p["status"].replace("_", " "))
                              for p in costs["projections"]]) + "</section>")

    examples = []
    for scenario in ("helpful", "costly", "harmful", "sparse"):
        outcome = submit(DEMO, policy="cost-aware", scenario=scenario)
        examples.append((scenario, outcome["decision"], outcome["final"]["answer"], outcome["final"]["verified"]))
    parts.append(
        "<section id='demo'><h2>Offline demonstration · synthetic evidence</h2>"
        + table(("Scenario", "Decision", "Scripted outcome", "Verified"), examples)
        + "</section>"
    )
    live_demo = history / "product-live-demo.json"
    if live_demo.is_file():
        receipt = json.loads(live_demo.read_text())
        if receipt.get("source") == "Groq Free submission":
            outcome = receipt["final"]
            measured = outcome["token_usage"]["total_tokens"]
            parts.append("<section><h2>Live submission demonstration</h2><p>One functional smoke test.</p>"
                         + table(("Model", "Decision", "Answer", "Verified", "Measured tokens"),
                                 [(receipt["model"], receipt["decision"], outcome["answer"], outcome["verified"],
                                   measured if measured is not None else "Unknown")]) + "</section>")
    parts.append("<section><h2>Experimental history</h2>"
                 + table(("Campaign", "Recorded result"), (
                     ("V1", "Qualification did not pass. The later Qwen screen verified 30/36 and missed the registered ceiling and Python coverage."),
                     ("V2", "Capability 36/36. The 36-block fit tied plain and similarity, so directional activation did not pass."),
                     ("V3", "Challenge development verified 4/12. Coverage and token completeness gates did not pass."),
                     ("Efficiency and transfer", "Exploratory holdbacks. Cost-aware abstained on all 60 tasks. Transfer had incomplete usage."),
                 ))
                 + "<h3>Limitations</h3><p>Independent confirmatory custody and evaluator review are pending. "
                   "Budget and prompt limits affect reported performance. Missing provider usage keeps full costs unknown. "
                   "The observed alias may resolve to a provider-managed revision. These data describe the recorded panels.</p></section>")
    return "".join(parts)
