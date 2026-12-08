"""Versioned, validation-only Qwen study with resumable per-arm receipts."""

from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import random
from uuid import uuid4

from .budget import Budget
from .checkpoint import open_checkpoint
from .dataset import load, source_digest
from .diagnostics import BUDGET_FAILURES, INFRA_FAILURES
from .groq_free import pace
from .qualification import PILOT_SEAL
from .results import score, summarize
from .runner import execute
from .tasks import ASSIGNMENTS, BANDS, REGISTRY, Task, build_fixture, digest, json_text

DESIGN = "qwen-development-v2"
PROFILE = "text-code-v4"
MODEL = "qwen/qwen3.8-27b"
REVISION = "groq-catalog-2026-12-07"
PANELS = {
    "eligibility": ((401, 409, 419), 2),
    "fit": ((503, 509, 521), 2),
    "evaluation": ((601, 607, 613), 5),
}


def panels(pilot: Path) -> dict[str, list[Task]]:
    _, source = load(pilot, PILOT_SEAL, validation_only=True)
    seen = {task.fixture for task in source["validation"]}
    result = {}
    for phase, (seeds, count) in PANELS.items():
        tasks = []
        for seed in seeds:
            for i in range(count):
                for template in ASSIGNMENTS["validation"]:
                    task_id = digest(json_text([DESIGN, phase, seed, i, template]).encode())[:24]
                    rng = random.Random(int(task_id, 16))
                    for _ in range(1000):
                        fixture = build_fixture(template, rng, BANDS["validation"])
                        if fixture not in seen:
                            break
                    else:
                        raise ValueError("Could not generate a unique development fixture")
                    seen.add(fixture)
                    definition = REGISTRY[template]
                    tasks.append(Task(task_id, "validation", seed, i, definition.family, template,
                                      definition.instruction, fixture))
        result[phase] = tasks
    return result


def eligibility(rows: list[dict], tasks: list[Task]) -> dict:
    counts = Counter(row["family"] for row in rows if row["success"])
    complete = len(tasks) == 36 and [row["task_id"] for row in rows] == [t.id for t in tasks]
    requests = [q for row in rows for q in row["trace"]["requests"]]
    measured = bool(requests) and all(q.get("token_source") == "measured" and q.get("input_tokens") is not None
                                     and q.get("output_tokens") is not None for q in requests)
    truncations = sum(q.get("finish_reason") == "length" for q in requests)
    failures = sum(r["failure_category"] in BUDGET_FAILURES | INFRA_FAILURES for r in rows)
    eligible = (complete and sum(counts.values()) >= 24 and len(counts) == 6 and min(counts.values()) >= 3
                and measured and truncations == 0 and failures == 0)
    return {"eligible": eligible, "complete": complete, "measured": measured, "truncations": truncations,
            "infra_or_budget_failures": failures, "successes": sum(counts.values()), "by_family": dict(counts)}


def registration(path: Path, pilot: Path) -> dict:
    tasks = panels(pilot)
    manifest = {"design": DESIGN, "protocol_sha256": digest(path.read_bytes()), "model": MODEL,
                "revision_label": REVISION, "profile": PROFILE, "budget": asdict(Budget()),
                "model_seed": 11, "reasoning_effort": "none", "temperature": 0,
                "panels": {stage: {"tasks": [t.id for t in items], "sha256": digest(json_text(
                    [asdict(t) for t in items]).encode())} for stage, items in tasks.items()},
                "sources": {name: source_digest(name) for name in ("tasks.py", "runner.py", "guarded_python.py",
                            "budget.py", "verifiers.py", "providers.py", "groq_free.py", "study_v2.py")}}
    return manifest


def run_phase(output: Path, manifest: dict, tasks: list[Task], plan: list[dict], model, *,
              key: str, resume: bool = False, token_source: str = "measured",
              pace_requests=pace) -> list[dict]:
    """Run the exact schedule. A started uncommitted arm becomes an unknown-usage interruption."""
    if resume:
        if not (output / "checkpoint.sqlite").is_file():
            raise ValueError("No checkpoint at the resume path")
    else:
        output.mkdir(parents=True, exist_ok=False)
    by_id = {task.id: task for task in tasks}
    schedule = [entry["task_id"] + ":" + entry["arm"] for entry in plan]
    if len(schedule) != len(set(schedule)) or any(entry["task_id"] not in by_id for entry in plan):
        raise ValueError("The scheduled arm identifiers must be unique and use registered fixtures")
    with open_checkpoint(output) as checkpoint:
        run = checkpoint.open_run({**manifest, "plan": plan, "token_source": token_source, "run_id": uuid4().hex},
                                  resume=resume)
        checkpoint.publish("run.json", json_text(run) + "\n")
        saved = checkpoint.rows()
        rows = []
        for entry, identity in zip(plan, schedule):
            task = by_id[entry["task_id"]]
            if identity in saved and saved[identity] is not None:
                rows.append(saved[identity])
                continue
            if identity in saved:
                attempt = {"task_id": task.id, "family": task.family, "template": task.template, "split": task.split,
                           "dataset_seed": task.seed, "candidate": None, "engine_state": "interrupted",
                           "failure_category": "execution_error", "elapsed_seconds": None, "model_calls": 0,
                           "tool_calls": 0, "provider_retries": 0, "corrective_retries": 0, "error_followup_steps": 0,
                           "trace": {"requests": [{"token_source": "unavailable", "input_tokens": None,
                                                    "output_tokens": None}], "actions": [], "dispatched_tools": []}}
            else:
                pace_requests(rows)
                checkpoint.begin(identity)
                attempt = execute(task, model, Budget(), profile=PROFILE, strategy_hint=entry["hint"],
                                  output_parameter="max_completion_tokens", secret=key, token_source=token_source)
            row = {**score(task, attempt), **entry}
            row.pop("hint")
            checkpoint.commit(identity, row)
            rows.append(row)
            checkpoint.publish("trials.jsonl", "".join(json_text(r) + "\n" for r in rows))
            if run["phase"] == "eligibility":
                checkpoint.publish("eligibility.json", json_text(eligibility(rows, tasks)) + "\n")
            if any(q.get("http_status") in {400, 401, 402, 403, 404} and not q.get("model_output_rejected")
                   for q in row["trace"]["requests"]):
                raise ValueError("Groq request rejected. The arm receipt was preserved.")
        checkpoint.publish("trials.jsonl", "".join(json_text(r) + "\n" for r in rows))
        if run["phase"] == "eligibility":
            checkpoint.publish("eligibility.json", json_text(eligibility(rows, tasks)) + "\n")
            if all(row["elapsed_seconds"] is not None for row in rows):
                checkpoint.publish("summary.json", json_text(summarize(rows)) + "\n")
    return rows
