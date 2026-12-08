"""Independent scoring and metrics derived from durable run records."""

from dataclasses import asdict
import math
from collections import Counter, defaultdict
from statistics import median

from .diagnostics import diagnose
from .tasks import Task
from .verifiers import verify


def formatting_probe(task: Task, candidate: object) -> bool:
    """Identify common formatting-only rejections without changing the score."""
    if isinstance(candidate, dict):
        for key in ("content", "value"):
            if key in candidate and set(candidate) <= {"type", "content", "value"}:
                if verify(task, candidate[key]):
                    return True
    if isinstance(candidate, str) and "=" in candidate:
        return verify(task, candidate.rsplit("=", 1)[-1].strip())
    return False


def score(task: Task, attempt: dict) -> dict:
    if task.id != attempt["task_id"]:
        raise ValueError("Cannot score a candidate against a different task")
    correct = verify(task, attempt["candidate"])
    category = attempt["failure_category"]
    if category is None and not correct:
        category = "incorrect_answer"
    success = correct and category is None
    row = {**attempt, "objective_correct": correct, "success": success,
           "failure_category": category, "tokens": token_totals([attempt]),
           "formatting_only": category == "incorrect_answer" and formatting_probe(task, attempt["candidate"])}
    if "actions" in row["trace"]:
        row["diagnosis"] = asdict(diagnose(row))
    return row


def token_totals(rows: list[dict]) -> dict:
    requests = [request for row in rows for request in row["trace"]["requests"]]
    measured = [request for request in requests if request["token_source"] == "measured"]
    sources = Counter(request["token_source"] for request in requests)
    incoming = sum(request["input_tokens"] for request in measured)
    outgoing = sum(request["output_tokens"] for request in measured)
    complete = len(measured) == len(requests)
    return {
        "requests_by_token_source": dict(sources),
        "measured_input_subtotal": incoming,
        "measured_output_subtotal": outgoing,
        "total_input_tokens": incoming if complete else None,
        "total_output_tokens": outgoing if complete else None,
        "total_tokens": incoming + outgoing if complete else None,
    }


def summarize(evaluation: list[dict], learning: list[dict] | None = None) -> dict:
    learning_tokens = token_totals(learning or [])
    evaluation_tokens = token_totals(evaluation)
    successes = sum(row["success"] for row in evaluation)
    n = len(evaluation)
    rate = successes / n if n else None
    interval = None
    if n:
        z = 1.959963984540054
        denominator = 1 + z * z / n
        center = (rate + z * z / (2 * n)) / denominator
        half = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / denominator
        interval = [max(0.0, center - half), min(1.0, center + half)]
    learning_total, evaluation_total = learning_tokens["total_tokens"], evaluation_tokens["total_tokens"]
    combined = learning_total + evaluation_total if None not in (learning_total, evaluation_total) else None
    durations = sorted(row["elapsed_seconds"] for row in evaluation)
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in evaluation:
        groups[row["family"]].append(row)
    failures = Counter(row["task_id"] for row in evaluation if not row["success"])
    return {
        "trials": n, "successes": successes, "success_rate": rate, "success_wilson_95_descriptive": interval,
        "objective_correct_including_fallback": sum(row["objective_correct"] for row in evaluation),
        "failure_categories": dict(Counter(row["failure_category"] for row in evaluation if not row["success"])),
        "repeated_failure_task_ids": sorted(task_id for task_id, count in failures.items() if count > 1),
        "by_family": {name: {"trials": len(rows), "successes": sum(row["success"] for row in rows)}
                      for name, rows in sorted(groups.items())},
        "p50_seconds": median(durations) if durations else None,
        "p95_seconds": durations[math.ceil(0.95 * n) - 1] if n else None,
        "model_calls": sum(row["model_calls"] for row in evaluation),
        "tool_calls": sum(row["tool_calls"] for row in evaluation),
        "provider_retries": sum(row["provider_retries"] for row in evaluation),
        "corrective_retries": sum(row["corrective_retries"] for row in evaluation),
        "error_followup_steps": sum(row["error_followup_steps"] for row in evaluation),
        "learning_tokens": learning_tokens, "evaluation_tokens": evaluation_tokens,
        "combined_tokens": combined,
        "evaluation_tokens_per_success": evaluation_total / successes if successes and evaluation_total is not None else None,
        "combined_tokens_per_success": combined / successes if successes and combined is not None else None,
    }


def combine_runs(runs: list[tuple[dict, list[dict]]]) -> dict:
    """Recalculate metrics across compatible runs while retaining seed breakdowns."""
    if not runs:
        raise ValueError("Provide at least one completed run")
    common_fields = (
        "arm", "dataset_manifest_sha256", "split", "provider", "model", "model_metadata",
        "budget", "verifier_sha256", "runner_sha256", "budget_sha256", "temperature",
        "reasoning_effort", "run_kind", "learning_phase", "upstream_commit", "lockfile_sha256",
        "output_limit_parameter", "versions", "system", "python",
    )
    first = runs[0][0]
    by_seed = defaultdict(list)
    seen = set()
    for manifest, rows in runs:
        optional = ("selection_policy", "reliability_cohort", "reliability_snapshot_sha256")
        if (manifest.get("execution_profile", "legacy") != first.get("execution_profile", "legacy")
                or any(manifest.get(key) != first.get(key) for key in optional)
                or any(manifest[key] != first[key] for key in common_fields)):
            raise ValueError("Runs differ in model, data, budget or execution profile")
        if [row["task_id"] for row in rows] != manifest["task_ids"]:
            raise ValueError("Trial log is incomplete or differs from its run plan")
        seed = manifest["model_seed"]
        for row in rows:
            key = (seed, row["task_id"])
            if key in seen:
                raise ValueError("Duplicate model-seed/task trial")
            seen.add(key)
        by_seed[seed].extend(rows)
    combined = summarize([row for rows in by_seed.values() for row in rows])
    # A pooled binomial interval would treat repeated tasks as independent.
    combined["success_wilson_95_descriptive"] = None
    return {**combined, "by_model_seed": {str(seed): summarize(rows) for seed, rows in sorted(by_seed.items())}}
