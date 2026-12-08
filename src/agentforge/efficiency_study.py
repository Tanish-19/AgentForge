"""Frozen efficiency and donor-transfer schedules over unused V2 fixtures."""

from collections import Counter
from dataclasses import asdict
from html import escape
import json
from pathlib import Path
import random
from time import monotonic

from .dataset import source_digest
from .memory import strategy_identity
from .providers import ModelProfile
from .results import token_totals
from .strategies import relevance
from .study_v2 import MODEL, PROFILE, REVISION, run_phase
from .study_v2_evaluation import evaluation_report, fit_inputs, inputs, projected, read_phase, saved_timing
from .tasks import digest, json_text
from .utility import HORIZON, LAMBDA, exact_upper, utility

ARMS = ("plain", "similarity", "neutral", "irrelevant", "utility", "cost-aware")
TRANSFER_ARMS = ("plain", "similarity", "neutral", "irrelevant")
RECIPIENT = "openai/gpt-oss-20b"
PROTOCOL = Path("EFFICIENCY_EVALUATION_PROTOCOL.md")
REGISTRATION = Path("benchmarks/efficiency-v1/registration.json")
NEUTRAL = (
    "This text accompanies the current request.",
    "The task statement and its input are provided.",
    "The supplied fixture belongs to this task.",
    "This note contains ordinary descriptive text.",
)


def neutral_text(hint: str) -> str:
    target = len(hint.encode())
    candidates = ((" ".join(NEUTRAL[:i]) + " " + suffix).strip()
                  for i in range(1, len(NEUTRAL) + 1)
                  for suffix in ("", "End of note.", "This is the end of the note."))
    return min(candidates, key=lambda text: (abs(len(text.encode()) - target), text))


def split_panel(tasks):
    main, transfer = [], []
    for family in sorted({task.family for task in tasks}):
        ranked = sorted((task for task in tasks if task.family == family),
                        key=lambda task: digest(f"utility-efficiency-v1:{task.id}".encode()))
        main.extend(ranked[:10])
        transfer.extend(ranked[10:12])
    if len(main) != 60 or len(transfer) != 12:
        raise ValueError("Unexpected V2 evaluation panel size")
    return main, transfer


def fit_snapshot(eligibility_dir: Path, fit_dir: Path):
    manifest, panels = inputs()
    identity = strategy_identity("groq", MODEL, REVISION, PROFILE)
    state, recipes, schedule, capability_tokens = fit_inputs(manifest, panels, eligibility_dir, identity=identity)
    rows, cohort = read_phase(fit_dir, state, panels["fit"], phase="fit", expected=schedule)
    evidence = projected(rows, identity)
    evaluation, transfer = split_panel(panels["evaluation"])
    if {row.task for row in evidence} & {task.id for task in [*evaluation, *transfer]}:
        raise ValueError("Evaluation overlaps fit evidence")
    costs = token_totals(rows)["total_tokens"]
    if costs is None or capability_tokens is None:
        raise ValueError("Historical fit/build usage is incomplete")
    return evidence, recipes, identity, capability_tokens, costs, cohort, evaluation, transfer


def policy_receipt(evidence, recipes, recipient, build):
    receipt = {}
    for recipe in recipes:
        stratum = (recipe.id, recipe.family, recipient)
        receipt[recipe.id] = {
            "utility": asdict(utility(evidence, stratum)),
            "cost-aware": asdict(utility(evidence, stratum, overhead=build / HORIZON)),
            "sensitivity": {str(weight): asdict(utility(evidence, stratum, weight=weight))
                            for weight in (0.0, 0.10, 0.50)},
            "zero_center_sensitivity": asdict(utility(evidence, stratum, pooling=False)),
        }
    return receipt


def registration(snapshot) -> dict:
    evidence, recipes, identity, build, fit, cohort, evaluation, transfer = snapshot
    return {"protocol_sha256": digest(PROTOCOL.read_bytes()), "fit_receipt_sha256": cohort,
            "evidence_sha256": digest(json_text([asdict(row) for row in evidence]).encode()),
            "recipe_pool_sha256": digest(json_text([asdict(recipe) for recipe in recipes]).encode()),
            "capability_build_tokens": build, "fit_tokens": fit, "identity": identity,
            "development_evaluation_tasks": [task.id for task in evaluation],
            "development_transfer_tasks": [task.id for task in transfer],
            "lambda": LAMBDA, "profile": PROFILE, "provider": "groq", "authorized_spend_usd": 0,
            "evaluation_model": MODEL, "transfer_model": RECIPIENT,
            "sources": {name: source_digest(name) for name in
                        ("utility.py", "efficiency_study.py", "runner.py", "verifiers.py", "guarded_python.py",
                         "providers.py", "study_v2.py", "study_v2_evaluation.py", "reliability.py",
                         "strategies.py", "checkpoint.py", "groq_free.py", "budget.py", "results.py")}}


def schedule(tasks, recipes, decisions, *, transfer=False):
    arms = TRANSFER_ARMS if transfer else ARMS
    rng = random.Random(854218 if transfer else 854217)
    tasks = sorted(tasks, key=lambda t: t.id)
    rng.shuffle(tasks)
    plan = []
    for task in tasks:
        start = monotonic()
        relevant = min((r for r in recipes if r.family == task.family and r.key == task.template),
                       key=lambda r: (-relevance(task.instruction, r), r.id))
        options = [r for r in recipes if r.family != task.family
                   and abs(len(r.description.encode()) - len(relevant.description.encode())) <= 24]
        wrong = rng.choice(sorted(options, key=lambda r: r.id))
        neutral = neutral_text(relevant.description)
        if abs(len(neutral.encode()) - len(relevant.description.encode())) > 24:
            raise ValueError("Could not match the neutral control")
        choices = {"plain": "", "similarity": relevant.description, "neutral": neutral, "irrelevant": wrong.description}
        time_lookup = monotonic() - start
        timing = {arm: time_lookup if arm != "plain" else 0.0 for arm in arms}
        timings = {}
        if not transfer:
            for arm in ("utility", "cost-aware"):
                start = monotonic()
                choices[arm] = relevant.description if decisions[relevant.id][arm]["promotion"] else ""
                timing[arm] += monotonic() - start
        by_prompt = {}
        order = list(arms)
        rng.shuffle(order)
        for arm in order:
            hint = choices[arm]
            if hint not in by_prompt:
                by_prompt[hint] = {"task_id": task.id, "arm": arm, "hint": hint, "logical_arms": [],
                                   "hint_bytes": len(hint.encode()),
                                   "strategy_id": relevant.id if hint == relevant.description else
                                                  wrong.id if hint == wrong.description else None}
                timings[hint] = {}
            by_prompt[hint]["logical_arms"].append(arm)
            timings[hint][arm] = timing[arm]
        for hint, execution in by_prompt.items():
            plan.append({**execution, "selection_seconds": timings[hint]})
    return plan


def model_capture(model, directory: Path, expected: str):
    """Record only request/response model IDs. Keep wire bodies and credentials out of artifacts."""
    def append(record):
        with (directory / "model-identifiers.jsonl").open("a", encoding="utf-8") as log:
            log.write(json_text(record) + "\n")

    def inspect_request(request):
        if request.url.path.endswith("/chat/completions"):
            sent = json.loads(request.content)["model"]
            if sent != expected:
                raise ValueError("Prepared request model differs from registration")
            append({"wire_request_model": sent})

    model.client._client.event_hooks["request"].append(inspect_request)
    generate = model.generate

    def inspect_response(*args, **kwargs):
        message = generate(*args, **kwargs)
        observed = getattr(getattr(message, "raw", None), "model", None)
        # Do not record unreviewed provider text.
        append({"provider_response_model": observed if observed == expected else None})
        return message

    model.generate = inspect_response


def execute_study(stage, output, snapshot, *, resume=False, allow_external=False):
    frozen = json.loads(REGISTRATION.read_text())
    if registration(snapshot) != frozen:
        raise ValueError("Efficiency protocol, fit or source differs from its registration")
    evidence, recipes, identity, build, fit, _, main, transfer_cases = snapshot
    transfer = stage == "transfer"
    model_id = RECIPIENT if transfer else MODEL
    tasks = transfer_cases if transfer else main
    decisions = {} if transfer else policy_receipt(evidence, recipes, identity, build + fit)
    plan = schedule(tasks, recipes, decisions, transfer=transfer)
    if resume:
        plan = saved_timing(output, plan, True)
    config = ModelProfile.resolve("groq", model_id, None, REVISION)
    model, _key = config.client(11, allow_external=allow_external, profile=PROFILE)
    try:
        if transfer:
            visible = sorted({model_id, MODEL} & {entry.id for entry in model.client.models.list(timeout=15).data})
            if visible != sorted({model_id, MODEL}):
                raise ValueError("Registered donor or recipient is not visible to the confirmed Free organization")
        model_capture(model, output, model_id)
        state = {**frozen, "phase": stage, "provider_model_metadata": config.metadata(profile=PROFILE),
                 "requested_model": model_id, "policies": decisions}
        physical = run_phase(output, state, tasks, plan, model, key=_key, resume=resume)
    finally:
        model.client.close()
    report = analyze(physical, build, fit, transfer=transfer)
    report["model"] = model_id
    report["policies"] = decisions
    (output / "analysis.json").write_text(json_text(report) + "\n", encoding="utf-8")
    html_report(output / "analysis.html", report)
    return report


def analyze(physical, build, fit, *, transfer=False, draws=10_000):
    arms = TRANSFER_ARMS if transfer else ARMS
    logical = [{**r, "arm": arm, "selection_seconds": r["selection_seconds"][arm]}
               for r in physical for arm in r["logical_arms"]]
    charges = {a: 0 if a in ("plain", "neutral") else build if a in ("similarity", "irrelevant") else build + fit
               for a in arms}
    payload = evaluation_report(logical, charges, draws=draws, arms=arms)
    main = payload["contrasts_vs_similarity"].get("cost-aware")
    if main:
        main["loss_upper_95"] = exact_upper(main["losses"], payload["pairs"])
        main["cost_upper_95"] = upper_ratio(logical, charges, draws)
    payload["exploratory_signal"] = bool(main and main["cost_ratio"] is not None and main["cost_ratio"] <= .90
                                         and main["cost_upper_95"] is not None and main["cost_upper_95"] < 1
                                         and main["loss_upper_95"] < .05)
    payload.update(design="efficiency-transfer-v1" if transfer else "efficiency-validation-v1",
                   physical_arms=len(physical), physical_usage=token_totals(physical),
                   logical_arms=len(logical))
    for arm, metrics in payload["arm_metrics"].items():
        rows = [r for r in logical if r["arm"] == arm]
        metrics.update(model_calls=sum(r["model_calls"] for r in rows),
                       retries=sum(r["provider_retries"] for r in rows),
                       tool_calls=sum(r["tool_calls"] for r in rows),
                       fixture_reads=sum("read_fixture" in r["trace"]["dispatched_tools"] for r in rows),
                       fixture_in_context=sum(r["family"] == "python" for r in rows),
                       hint_supplied=sum(r["hint_bytes"] > 0 for r in rows),
                       abstentions=sum(r["hint_bytes"] == 0 for r in rows) if arm in {"utility", "cost-aware"} else 0)
    if transfer:
        from .study_v2_evaluation import paired_groups
        blocks = paired_groups(logical, arms)
        pairs = Counter((block["similarity"]["success"], block["plain"]["success"]) for block in blocks)
        payload["donor_vs_recipient_plain"] = {"gains": pairs[True, False], "losses": pairs[False, True],
                                                "both_success": pairs[True, True], "both_fail": pairs[False, False]}
    return payload


def upper_ratio(rows, charges, draws):
    from collections import defaultdict
    from math import ceil
    from .study_v2_evaluation import paired_groups

    blocks = paired_groups(rows, ARMS)
    strata = defaultdict(list)
    for block in blocks:
        pair = tuple((block[arm]["success"], block[arm]["tokens"]["total_tokens"]) for arm in ("cost-aware", "similarity"))
        if any(tokens is None for _, tokens in pair):
            return None
        strata[block["similarity"]["family"]].append(pair)
    rng = random.Random(90210)
    estimates = []
    for _ in range(draws):
        sample = [p for k in sorted(strata) for p in rng.choices(strata[k], k=len(strata[k]))]
        costs = []
        for i, arm in enumerate(("cost-aware", "similarity")):
            success = sum(p[i][0] for p in sample)
            if not success:
                return None
            costs.append((sum(p[i][1] for p in sample) + charges[arm]) / success)
        estimates.append(costs[0] / costs[1])
    return sorted(estimates)[ceil(.95 * draws)-1]


def html_report(path: Path, report: dict) -> None:
    rows = []
    for arm, m in report["arm_metrics"].items():
        fields = (arm, f'{m["successes"]}/{m["count"]}', m["usage"]["total_tokens"], m["total_tokens"],
                  round(m["tokens_per_success"], 2) if m["tokens_per_success"] is not None else None,
                  m["abstentions"])
        rows.append("<tr>" + "".join(f"<td>{escape(str(v)) if v is not None else 'Unknown'}</td>" for v in fields) + "</tr>")
    path.write_text(
        "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<title>AgentForge exploratory analysis</title><style>body{font:16px system-ui;max-width:950px;margin:3rem auto;padding:0 1rem}"
        "table{border-collapse:collapse;width:100%}th,td{padding:.7rem;border-bottom:1px solid #bbb;text-align:left}pre{white-space:pre-wrap}</style>"
        "<main><h1>AgentForge exploratory analysis</h1>"
        f"<p>{escape(report['model'])} · {report['pairs']} paired fixtures · {report['physical_arms']} physical executions</p>"
        "<table><thead><tr><th>Arm</th><th>Verified</th><th>Recipient tokens</th><th>Full tokens</th>"
        "<th>Tokens per success</th><th>Abstentions</th></tr></thead><tbody>" + "".join(rows) +
        "</tbody></table><details><summary>Paired analysis and accounting</summary><pre>" +
        escape(json.dumps(report, indent=2)) + "</pre></details></main></html>\n", encoding="utf-8")
