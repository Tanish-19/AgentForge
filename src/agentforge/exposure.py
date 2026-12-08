"""Read-only strategy planning and matched, counterbalanced exposure collection."""

from collections import Counter
from dataclasses import asdict
import itertools
import fcntl
import json
from pathlib import Path
import random
import sqlite3
from uuid import uuid4

from .budget import Budget
from .diagnostics import BUDGET_FAILURES, INFRA_FAILURES
from .results import score
from .runner import execute
from .strategies import RECIPES, Recipe, words
from .tasks import Task, digest, json_text

ARMS = ("plain", "similarity", "shuffled_irrelevant")
DESIGN = "validation-exposure-v1"
MAX_LENGTH_DIFFERENCE = 24


def _size(recipe: Recipe) -> int:
    return len(recipe.description.encode())


def plan_exposures(tasks: list[Task], snapshot: dict, identity: str, *, order_seed: int) -> dict:
    if snapshot.get("scope") != "demo" or any(task.split != "validation" for task in tasks):
        raise ValueError("The exposure pilot requires an isolated demo snapshot and validation tasks")
    if len({task.id for task in tasks}) != len(tasks):
        raise ValueError("Exposure targets must be unique")
    recipes: dict[str, Recipe] = {}
    source_task_ids = set()
    provenance: dict[str, list[dict]] = {}
    for entry in snapshot["strategies"]:
        recipe = RECIPES.get(entry["recipe_key"])
        if recipe is None or entry["id"] != recipe.id:
            continue
        successful_sources = [row for row in entry["evidence"] if row["role"] == "source" and
                              row["success"] == 1 and row["model"] == identity and row["split"] == "validation"]
        if successful_sources:
            source_task_ids.update(row["task_id"] for row in successful_sources)
            recipes[recipe.id] = recipe
            provenance[recipe.id] = sorted(
                [{"task_id": row["task_id"], "execution_id": row.get("id")} for row in successful_sources],
                key=lambda row: (row["task_id"], row["execution_id"] or ""),
            )

    rng = random.Random(order_seed)
    tasks = sorted(tasks, key=lambda task: task.id)
    rng.shuffle(tasks)
    schedules = list(itertools.permutations(ARMS))
    rng.shuffle(schedules)
    blocks, excluded = [], []
    for task in tasks:
        reason = None
        if task.id in source_task_ids:
            reason = "source_fixture"
        else:
            terms = words(task.instruction)
            matches = []
            for recipe in recipes.values():
                if recipe.family != task.family or recipe.key not in {task.template, f"{task.family}_bare_answer"}:
                    continue
                vocabulary = words(f"{recipe.family} {recipe.description} {recipe.applicability}")
                if overlap := terms & vocabulary:
                    matches.append((len(overlap) / len(terms | vocabulary), recipe))
            if not matches:
                reason = "no_verified_applicable_strategy"
            else:
                treatment = min(matches, key=lambda match: (-match[0], match[1].id))[1]
                alternatives = [recipe for recipe in recipes.values() if recipe.family != task.family and
                                abs(_size(recipe) - _size(treatment)) <= MAX_LENGTH_DIFFERENCE]
                if not alternatives:
                    reason = "no_length_matched_irrelevant_control"
        if reason:
            excluded.append({"task_id": task.id, "family": task.family, "reason": reason})
            continue
        control = rng.choice(sorted(alternatives, key=lambda recipe: recipe.id))
        order = schedules[len(blocks) % len(schedules)]
        blocks.append({
            "task_id": task.id, "family": task.family, "template": task.template, "dataset_seed": task.seed,
            "order": list(order), "strategies": {"plain": None, "similarity": treatment.key,
                                                "shuffled_irrelevant": control.key},
        })
    return {"design": DESIGN, "order_seed": order_seed, "recipient_identity": identity,
            "snapshot_sha256": digest(json_text(snapshot).encode()), "max_hint_bytes_difference": MAX_LENGTH_DIFFERENCE,
            "blocks": blocks, "excluded": excluded, "verified_sources": provenance}


def _record(task: Task, block: dict, arm: str, row: dict, model_seed: int) -> dict:
    key = block["strategies"][arm]
    recipe = RECIPES[key] if key else None
    received = bool(recipe and any("finish_reason" in request or request.get("token_source") in {"measured", "scripted"}
                                   for request in row["trace"]["requests"]))
    status = ("response_observed" if received else
              "attempted" if recipe and row["model_calls"] else
              "not_dispatched" if recipe else "absent")
    tokens = row["tokens"]
    return {
        "task_id": task.id, "family": task.family, "template": task.template, "dataset_seed": task.seed,
        "model_seed": model_seed, "arm": arm, "order_position": block["order"].index(arm),
        "strategy_id": recipe.id if recipe else None, "strategy_key": key,
        "applicability": recipe.applicability if recipe else None,
        "applicable_for_task": arm == "similarity" if recipe else None,
        "hint_bytes": _size(recipe) if recipe else 0, "supply_status": status,
        "application_status": "unobservable" if status in {"response_observed", "attempted"} else "not_applicable",
        "verified_success": row["success"], "failure_category": row["failure_category"],
        "observations": row["diagnosis"]["observations"], "input_tokens": tokens["total_input_tokens"],
        "output_tokens": tokens["total_output_tokens"], "measured_tokens": tokens["total_tokens"],
        "token_sources": tokens["requests_by_token_source"], "elapsed_seconds": row["elapsed_seconds"],
        "model_calls": row["model_calls"], "tool_calls": row["tool_calls"],
    }


def collect(output: Path, plan: dict, tasks: list[Task], factory, budget: Budget, *,
            model: dict, model_seed: int, run_kind: str, output_parameter: str = "max_tokens",
            secret: str = "", checkpoint=None, resume: bool = False, profile: str = "calibrated") -> dict:
    """Execute a sealed plan. Each call to the agent creates fresh task state."""
    # Round-trip now to detach the execution plan from external mutable inputs.
    plan = json.loads(json_text(plan))
    task_map = {task.id: task for task in tasks if task.split == "validation"}
    if run_kind not in {"live", "scripted"} or plan.get("design") != DESIGN:
        raise ValueError("Unknown exposure design or execution kind")
    ids = set()
    for block in plan["blocks"]:
        task_id = block["task_id"]
        if task_id not in task_map or task_id in ids or sorted(block["order"]) != sorted(ARMS):
            raise ValueError("Invalid exposure block")
        ids.add(task_id)
        strategies = block["strategies"]
        treatment, control = RECIPES[strategies["similarity"]], RECIPES[strategies["shuffled_irrelevant"]]
        task = task_map[task_id]
        if (strategies["plain"] is not None or treatment.family != task.family or control.family == task.family
                or treatment.key not in {task.template, f"{task.family}_bare_answer"}
                or abs(_size(treatment) - _size(control)) > MAX_LENGTH_DIFFERENCE):
            raise ValueError("Invalid strategy match for an exposure block")
    if resume:
        if not (output / "exposures.sqlite").is_file():
            raise ValueError("No existing exposure checkpoint")
    else:
        output.mkdir(parents=True, exist_ok=False)
    study = {"experiment_id": uuid4().hex, "run_kind": run_kind, "model": model, "model_seed": model_seed,
             "budget": asdict(budget), "execution_profile": profile, "plan": plan}
    from .dataset import source_digest
    from .groq_free import pace

    study["collector_sha256"] = source_digest("exposure.py")
    study["output_limit_parameter"] = output_parameter
    rows, quota_rows = [], []
    groq = run_kind == "live" and model.get("provider") == "groq"
    with (output / "exposures.lock").open("a") as lease:
        try:
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another process is collecting this exposure run") from None
        db = sqlite3.connect(output / "exposures.sqlite")
        try:
            db.execute("PRAGMA foreign_keys = ON")
            if not resume:
                with db:
                    db.execute("PRAGMA user_version = 2")
                    db.execute("CREATE TABLE experiment (id TEXT PRIMARY KEY, manifest TEXT NOT NULL)")
                    db.execute("""CREATE TABLE observation (
                        experiment_id TEXT REFERENCES experiment(id), task_id TEXT NOT NULL, arm TEXT NOT NULL,
                        strategy_id TEXT, family TEXT NOT NULL, recipient_identity TEXT NOT NULL,
                        verified_success INTEGER NOT NULL, measured_tokens INTEGER, evidence TEXT NOT NULL,
                        PRIMARY KEY (experiment_id, task_id, arm))""")
                    db.execute("""CREATE TABLE arm_checkpoint (
                        task_id TEXT, arm TEXT, requests TEXT, PRIMARY KEY(task_id, arm))""")
                    db.execute("INSERT INTO experiment VALUES (?,?)", (study["experiment_id"], json_text(study)))
            else:
                if db.execute("PRAGMA user_version").fetchone()[0] != 2:
                    raise ValueError("The existing exposure database predates resumable arm checkpoints")
                stored = json.loads(db.execute("SELECT manifest FROM experiment").fetchone()[0])
                if {k: v for k, v in stored.items() if k != "experiment_id"} != {
                        k: v for k, v in study.items() if k != "experiment_id"}:
                    raise ValueError("Exposure plan, model, budget or snapshot differs from the checkpoint")
                study = stored
            (output / "plan.json").write_text(json_text(study) + "\n", encoding="utf-8")
            progress = {(task_id, arm): requests for task_id, arm, requests in
                        db.execute("SELECT task_id, arm, requests FROM arm_checkpoint")}
            completed = {(task_id, arm): json.loads(evidence) for task_id, arm, evidence in
                         db.execute("SELECT task_id, arm, evidence FROM observation")}
            for block in plan["blocks"]:
                task = task_map[block["task_id"]]
                for arm in block["order"]:
                    pair = (task.id, arm)
                    if pair in completed:
                        rows.append(completed[pair])
                        quota_rows.append({"trace": {"requests": json.loads(progress[pair])}})
                        continue
                    if checkpoint:
                        checkpoint()
                    key = block["strategies"][arm]
                    if pair in progress:
                        row = {"tokens": {"total_input_tokens": None, "total_output_tokens": None,
                                          "total_tokens": None, "requests_by_token_source": {"unavailable": 1}},
                               "success": False, "failure_category": "execution_error",
                               "diagnosis": {"observations": ["interrupted_in_flight"]},
                               "model_calls": None, "tool_calls": None, "elapsed_seconds": None,
                               "trace": {"requests": []}}
                    else:
                        if groq:
                            pace(quota_rows)
                        underlying = factory(task, arm)
                        with db:
                            db.execute("INSERT INTO arm_checkpoint VALUES (?,?,NULL)", pair)
                        hint = RECIPES[key].description if key else ""
                        row = score(task, execute(task, underlying, budget, token_source="measured" if run_kind == "live" else "scripted",
                                                  output_parameter=output_parameter, secret=secret,
                                                  profile=profile, strategy_hint=hint))
                    evidence = _record(task, block, arm, row, model_seed)
                    if pair in progress:
                        evidence["supply_status"] = "unknown_after_interruption" if key else "absent"
                        evidence["application_status"] = "unobservable" if key else "not_applicable"
                    with db:
                        db.execute("INSERT INTO observation VALUES (?,?,?,?,?,?,?,?,?)", (
                            study["experiment_id"], task.id, arm, evidence["strategy_id"], task.family,
                            plan["recipient_identity"], int(evidence["verified_success"]),
                            evidence["measured_tokens"], json_text(evidence)))
                        db.execute("UPDATE arm_checkpoint SET requests=? WHERE task_id=? AND arm=?",
                                   (json_text(row["trace"]["requests"]), *pair))
                    rows.append(evidence)
                    quota_rows.append({"trace": {"requests": row["trace"]["requests"]}})
                    if checkpoint:
                        checkpoint()
                    if groq and any(request.get("http_status") in {400, 401, 402, 403, 404}
                                    for request in row["trace"]["requests"] if not request.get("model_output_rejected")):
                        raise ValueError("Groq rejected the request. Exposure is checkpointed at the arm boundary.")
        finally:
            db.close()
            if rows or not resume:
                (output / "observations.jsonl").write_text(
                    "".join(json_text(row) + "\n" for row in rows), encoding="utf-8")
    result = summarize_exposures(rows, planned=len(plan["blocks"]), run_kind=run_kind)
    (output / "summary.json").write_text(json_text(result) + "\n", encoding="utf-8")
    return result


def summarize_exposures(rows: list[dict], *, planned: int, run_kind: str) -> dict:
    blocks: dict[str, dict] = {}
    for row in rows:
        blocks.setdefault(row["task_id"], {})[row["arm"]] = row
    complete = [arms for arms in blocks.values() if set(arms) == set(ARMS)]
    by_strategy: dict[str, Counter] = {}
    controls = Counter()
    for block in complete:
        treatment = block["similarity"]
        exclusions = BUDGET_FAILURES | INFRA_FAILURES
        if any(block[arm]["failure_category"] in exclusions for arm in ("similarity", "plain")):
            key = "infrastructure_or_budget_pair"
        elif treatment["supply_status"] != "response_observed":
            key = "unobserved_supply"
        else:
            a, b = treatment["verified_success"], block["plain"]["verified_success"]
            key = "discordant_gain" if a and not b else "discordant_loss" if b and not a else "concordant"
        by_strategy.setdefault(treatment["strategy_id"], Counter())[key] += 1
        if any(block[arm]["failure_category"] in exclusions for arm in ("similarity", "shuffled_irrelevant")):
            controls["infrastructure_or_budget_pair"] += 1
        elif (block["shuffled_irrelevant"]["supply_status"] != "response_observed" or
                treatment["supply_status"] != "response_observed"):
            controls["unobserved_supply"] += 1
        else:
            a, b = treatment["verified_success"], block["shuffled_irrelevant"]["verified_success"]
            controls["similarity_only_success" if a and not b else
                     "control_only_success" if b and not a else "concordant"] += 1
    return {"run_kind": run_kind, "planned_blocks": planned, "complete_blocks": len(complete),
            "by_strategy": {key: {**counts, "evidential_status": "insufficient_for_effect_claim"}
                            for key, counts in by_strategy.items()},
            "matched_control_comparisons": dict(controls)}
