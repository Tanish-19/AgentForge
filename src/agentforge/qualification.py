"""Predeclared validation-only screen and qualification decision."""

from collections import Counter
from dataclasses import asdict
from pathlib import Path
import json

from . import BASELINE_COMMIT
from .budget import Budget
from .dataset import source_digest
from .diagnostics import BUDGET_FAILURES, INFRA_FAILURES
from .tasks import Task
from .groq_free import PACING_POLICY, RETRY_POLICY

PLAN = "pilot-36-v1"
PROFILES = frozenset({"calibrated", "text-code", "text-code-v2", "text-code-v3"})
PILOT_SEAL = "79b8382c7446d0788568f6dd619acf1ecbe1389b1119867066c230deba8b3f4d"
CONTEXT_REQUIRED = 2048


def sample(tasks: list[Task]) -> list[Task]:
    counts: Counter = Counter()
    selected = []
    for task in tasks:
        if task.split != "validation":
            raise ValueError("Qualification accepts validation tasks only")
        key = task.family, task.seed
        if counts[key] < 2:
            counts[key] += 1
            selected.append(task)
    if len({t.family for t in selected}) != 6 or len({t.seed for t in selected}) != 3 or len(selected) != 36:
        raise ValueError("Qualification requires two validation tasks per family and seed")
    return selected


def assess(rows: list[dict], task_ids: list[str], *, local_context: int | None = None) -> dict:
    complete = len(task_ids) == 36 and [row["task_id"] for row in rows] == task_ids
    successes = sum(row["success"] for row in rows)
    families = {row["family"] for row in rows if row["success"]}
    requests = [request for row in rows for request in row["trace"]["requests"]]
    measured = bool(requests) and all(r["token_source"] == "measured" and
                                     r.get("input_tokens") is not None and r.get("output_tokens") is not None
                                     for r in requests)
    failed = [row["task_id"] for row in rows if row.get("failure_category") in BUDGET_FAILURES | INFRA_FAILURES]
    truncation_risk = any(
        r.get("finish_reason") == "length" or
        (local_context is not None and r.get("input_tokens") is not None and
         r["input_tokens"] + (r.get("output_tokens") or 0) >= local_context)
        for r in requests
    )
    return {"plan": PLAN, "complete": complete, "successes": successes,
            "successful_families": len(families), "measured_usage": measured,
            "provider_or_budget_failures": failed, "truncation_evidence": truncation_risk,
            "qualified": complete and 15 <= successes <= 29 and len(families) == 6 and
                         measured and not failed and not truncation_risk}


def verify_run(path: Path, tasks: list[Task], *, recipient: dict, model_seed: int, budget: Budget) -> dict:
    run = json.loads((path / "run.json").read_text())
    rows = [json.loads(line) for line in (path / "trials.jsonl").read_text().splitlines()]
    expected = {"split": "validation", "qualification_plan": PLAN, "run_kind": "live",
                "dataset_manifest_sha256": PILOT_SEAL, "model_seed": model_seed, "budget": asdict(budget),
                "execution_profile": "calibrated", "upstream_commit": BASELINE_COMMIT,
                "runner_sha256": source_digest("runner.py"), "budget_sha256": source_digest("budget.py"),
                "verifier_sha256": source_digest("verifiers.py"), **recipient}
    if expected["execution_profile"] not in PROFILES:
        raise ValueError("Unsupported qualification execution profile")
    if expected["execution_profile"] != "calibrated":
        expected["code_execution_sha256"] = source_digest("guarded_python.py")
    ids = [task.id for task in sample(tasks)]
    decision = assess(rows, ids, local_context=run.get("local_context"))
    if any(run.get(key) != value for key, value in expected.items()) or run.get("task_ids") != ids:
        raise ValueError("Qualification run does not match the sealed screen and recipient")
    if run["provider"] == "groq" and run.get("groq_runner_policy") != {
            "pacing": PACING_POLICY, "retry": RETRY_POLICY, "sha256": source_digest("groq_free.py")}:
        raise ValueError("Groq qualification retry or pacing policy does not match")
    if not decision["qualified"]:
        raise ValueError("The selected model profile did not qualify")
    if run["provider"] == "ollama":
        if run.get("local_context") != CONTEXT_REQUIRED:
            raise ValueError("Local qualification context differs from the registered profile")
        from .local_guard import verify_guard
        verify_guard(path, run.get("local_context"))
    return decision
