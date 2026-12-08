"""User submissions and evidence inspection outside the experiment runners."""

from dataclasses import asdict
import json
from pathlib import Path

from smolagents.models import ChatMessage, MessageRole, Model
from smolagents.monitoring import TokenUsage

from .budget import Budget
from .efficiency_study import fit_snapshot
from .groq_free import CANDIDATES
from .memory import strategy_identity
from .providers import ModelProfile
from .reliability import COMPARATORS, PairedEvidence, estimate
from .results import score
from .runner import execute, require_baseline
from .strategies import CATALOG
from .study_v2 import MODEL, PROFILE, REVISION
from .tasks import REGISTRY, Task, digest, json_text
from .utility import HORIZON, utility

OFFLINE = "scripted"
POLICIES = ("plain", "similarity", "utility", "cost-aware")
SCENARIOS = ("helpful", "costly", "harmful", "sparse")
PROGRAMS = {
    "numeric_sum": "sum(data)",
    "numeric_span": "max(data) - min(data)",
    "transform_sort": "sorted(data)",
    "clean_unique": "list(dict.fromkeys(data))",
    "json_count": "sum([1 for item in data['items'] if item['active'] is True])",
    "json_select": "[item['id'] for item in data['items'] if item['active'] is True]",
}
DEMO = {"operation": "json_count", "data": {"items": [
    {"active": True}, {"active": False}, {"active": True},
]}}


def bounded_int(value):
    return type(value) is int and -100_000 <= value <= 100_000


def task_for(payload: dict) -> Task:
    if not isinstance(payload, dict) or set(payload) != {"operation", "data"}:
        raise ValueError("Expected an object with operation and data")
    operation, data = payload["operation"], payload["data"]
    if not isinstance(operation, str) or operation not in PROGRAMS:
        raise ValueError(f"Supported operations are {', '.join(PROGRAMS)}")
    if operation.startswith("json_"):
        items = data.get("items") if type(data) is dict and set(data) == {"items"} else None
        keys = {"active", "id"} if operation == "json_select" else {"active"}
        valid = (type(items) is list and len(items) <= 64 and all(
            type(item) is dict and set(item) == keys and type(item["active"]) is bool
            and ("id" not in keys or bounded_int(item["id"])) for item in items))
    elif operation == "clean_unique":
        valid = type(data) is list and len(data) <= 64 and all(type(v) is str and len(v) <= 128 for v in data)
    else:
        minimum = 2 if operation == "numeric_span" else 0
        valid = type(data) is list and minimum <= len(data) <= 64 and all(bounded_int(v) for v in data)
    if not valid:
        raise ValueError("Data does not match the operation's documented schema")
    fixture = json_text(data)
    if len(fixture.encode()) > 4096:
        raise ValueError("Encoded fixture exceeds 4096 bytes")
    definition = REGISTRY[operation]
    identity = digest(json_text(["submission", operation, data]).encode())[:24]
    return Task(identity, "submission", 0, 0, definition.family, operation, definition.instruction, fixture)


def read_submission(path: Path) -> dict:
    with path.open("rb") as handle:
        content = handle.read(8193)
    if len(content) > 8192:
        raise ValueError("Submission file exceeds 8192 bytes")
    return json.loads(content)


class ScriptedModel(Model):
    """Execute a fixed expression through the same restricted CodeAgent."""

    def __init__(self, operation: str):
        super().__init__(model_id=OFFLINE)
        self.code = PROGRAMS[operation]

    def generate(self, messages, **kwargs):
        return ChatMessage(role=MessageRole.ASSISTANT,
                           content=f"<code>\ndata = read_fixture()\nfinal_answer({self.code})\n</code>",
                           token_usage=TokenUsage(input_tokens=32, output_tokens=16))


def synthetic_pairs(operation: str, scenario: str) -> list[PairedEvidence]:
    if scenario not in SCENARIOS:
        raise ValueError(f"Choose a synthetic scenario from {', '.join(SCENARIOS)}")
    recipe = CATALOG[operation]
    count = 6 if scenario == "sparse" else 60
    return [PairedEvidence(f"synthetic-{scenario}-{i}", i % 3, recipe.id, recipe.family, OFFLINE,
                           not (scenario == "harmful" and i < 20), True, True,
                           180 if scenario == "costly" else 60, 100, 100) for i in range(count)]


def inspect(operation: str, policy: str, model: str, scenario: str, history: Path,
            horizon: int = HORIZON) -> dict:
    if operation not in PROGRAMS or policy not in POLICIES:
        raise ValueError("Choose a supported operation and policy")
    if model not in (OFFLINE, *CANDIDATES):
        raise ValueError("Choose scripted or an exact supported Groq model ID")
    if horizon < 1:
        raise ValueError("Horizon must be positive")
    recipe = CATALOG[operation]
    if model == OFFLINE:
        rows = synthetic_pairs(operation, scenario)
        source = f"synthetic/{scenario}"
        provenance = {"generator": "scenario-v1", "model_tokens_simulated": True}
        recipient, overhead = OFFLINE, 0.0
    else:
        recipient = strategy_identity("groq", model, REVISION, PROFILE)
        source, rows, overhead = "no matching live evidence", [], None
        provenance = {}
        if model == MODEL:
            capability = history / "qwen-development-v2-eligibility" / "checkpoint.sqlite"
            fitting = history / "qwen-development-v2-fit" / "checkpoint.sqlite"
            if capability.is_file() and fitting.is_file():
                evidence, recipes, _, build, fit, cohort, *_ = fit_snapshot(capability.parent, fitting.parent)
                if recipe in recipes:
                    rows = evidence
                    source = "exploratory/V2 fit"
                    overhead = (build + fit) / horizon
                    provenance = {"fit_receipt_sha256": cohort, "build_tokens": build, "fit_tokens": fit}

    stratum = (recipe.id, recipe.family, recipient)
    matching = [row for row in rows if (row.strategy, row.family, row.recipient) == stratum]
    accuracy = {arm: estimate(matching, arm) for arm in COMPARATORS}
    marginal = utility(rows, stratum)
    loaded = utility(rows, stratum, overhead=overhead)
    selected = marginal if policy == "utility" else loaded

    if policy == "plain":
        decision, reason = "plain", "Plain policy selected"
    elif policy == "similarity":
        decision, reason = "supply", "Exact operation match in the reviewed catalog"
    elif selected.suppressed:
        decision = "suppress"
        reason = ("Directional harm reached the threshold against both controls"
                  if all(item.harmful for item in accuracy.values())
                  else f"Posterior probability of negative utility is {1 - selected.positive_probability:.1%}")
    elif selected.promotion:
        decision, reason = "supply", "Positive utility and correctness safeguards passed"
    else:
        decision = "abstain"
        if not selected.pairs:
            reason = "No eligible paired evidence with required cost data for this recipient and operation"
        else:
            reason = (f"{selected.pairs} eligible pairs across {selected.seeds} seeds. "
                      f"Positive utility probability {selected.positive_probability:.1%}. "
                      f"Correctness loss upper bound {selected.loss_upper:.1%}.")

    return {"model": model, "policy": policy, "operation": operation, "decision": decision, "reason": reason,
            "strategy": {**asdict(recipe), "id": recipe.id, "supplied": decision == "supply",
                         "provenance": "reviewed catalog / exact operation match"},
            "evidence": {"source": source, "provenance": provenance, "matched_pairs": len(matching),
                         "accuracy": {k: {**asdict(v), "supported": v.supported} for k, v in accuracy.items()},
                         "utility": asdict(marginal), "cost_aware": asdict(loaded),
                         "amortization_horizon": horizon, "overhead_tokens_per_task": overhead}}


def submit(payload, *, model=OFFLINE, policy="utility", scenario="helpful", history=Path("runs"),
           horizon=HORIZON, allow_external=False) -> dict:
    task = task_for(payload)
    require_baseline(Path("smolagents"))
    report = inspect(task.template, policy, model, scenario, history, horizon)
    hint = report["strategy"]["description"] if report["strategy"]["supplied"] else ""
    if model == OFFLINE:
        row = execute(task, ScriptedModel(task.template), Budget(), profile=PROFILE,
                      token_source="scripted", strategy_hint=hint)
    else:
        config = ModelProfile.resolve("groq", model, None, REVISION)
        client, key = config.client(11, allow_external=allow_external, profile=PROFILE)
        echo = set()
        generate = client.generate

        def observe(*args, **kwargs):
            message = generate(*args, **kwargs)
            identity = getattr(getattr(message, "raw", None), "model", None)
            echo.add(identity if identity in CANDIDATES else "unavailable")
            return message

        client.generate = observe
        try:
            if key in task.fixture:
                raise ValueError("Submission contains the configured credential")
            row = execute(task, client, Budget(), profile=PROFILE, output_parameter=config.output_parameter,
                          secret=key, strategy_hint=hint)
        finally:
            client.client.close()
    scored = score(task, row)
    report.update(source="synthetic demonstration" if model == OFFLINE else "Groq Free submission",
                  final={"answer": scored["candidate"], "objective_correct": scored["objective_correct"],
                         "verified": scored["success"], "failure_category": scored["failure_category"],
                         "requests": scored["model_calls"], "tools": scored["trace"]["dispatched_tools"],
                         "token_usage": scored["tokens"]})
    if model == OFFLINE:
        requests = scored["trace"]["requests"]
        report["final"]["scripted_usage"] = {
            "input_tokens": sum(q["input_tokens"] for q in requests if q["token_source"] == "scripted"),
            "output_tokens": sum(q["output_tokens"] for q in requests if q["token_source"] == "scripted"),
        }
    else:
        report["final"]["seconds"] = scored["elapsed_seconds"]
        report["final"]["provider_model_echoes"] = sorted(echo)
    return report
