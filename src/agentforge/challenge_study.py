"""Free-plan challenge study, with gated phases and immutable arm checkpoints."""

from collections import Counter
from dataclasses import asdict
import itertools
import json
from pathlib import Path
import random
from time import monotonic
from uuid import uuid4

from .budget import Budget
from .challenge_cases import DESIGN, RECIPES, panels, panel_hash, verify
from .checkpoint import open_checkpoint
from .dataset import source_digest
from .diagnostics import INFRA_FAILURES
from .groq_free import pace
from .reliability import ReliabilityStore
from .results import token_totals
from .runner import execute, require_baseline
from .selection import SelectionPolicy, select
from .study_v2 import MODEL, PROFILE, REVISION
from .study_v2_evaluation import EVAL_ARMS, FIT_ARMS, evaluation_report, projected, saved_timing
from .tasks import digest, json_text

PROTOCOL = Path("EXPERIMENTAL_PROTOCOL_V3.md")
REGISTRATION = Path("benchmarks/challenge-v3/registration.json")
RECEIPT_ADDENDUM = Path("benchmarks/challenge-v3/receipt-addendum.json")


def registration() -> dict:
    sources = ("challenge_cases.py", "challenge_study.py", "runner.py", "guarded_python.py", "budget.py",
               "providers.py", "groq_free.py", "checkpoint.py", "selection.py", "reliability.py",
               "study_v2.py", "study_v2_evaluation.py", "results.py", "strategies.py", "exposure.py", "tasks.py")
    return {"design": DESIGN, "model": MODEL, "profile": PROFILE, "revision_label": REVISION,
            "seed": 11, "reasoning_effort": "none", "budget": asdict(Budget()),
            "provider": "groq", "plan": "free_attested", "authorized_spend_usd": 0,
            "protocol": digest(PROTOCOL.read_bytes()),
            "panels": {k: {"count": len(v), "sha256": panel_hash(v)} for k, v in panels().items()},
            "sources": {k: source_digest(k) for k in sources}}


def registered() -> tuple[dict, dict]:
    manifest = registration()
    frozen = json.loads(REGISTRATION.read_text())
    if frozen != manifest and RECEIPT_ADDENDUM.is_file():
        name = "challenge_study.py"
        change = json.loads(RECEIPT_ADDENDUM.read_text())
        expected = {"registration_sha256": digest(REGISTRATION.read_bytes()),
                    "original_receipt_source": frozen["sources"][name],
                    "amended_receipt_source": manifest["sources"][name]}
        if change == expected:
            manifest["sources"][name] = frozen["sources"][name]
    if frozen != manifest:
        raise ValueError("Challenge source or protocol differs from the preregistration")
    require_baseline(Path("smolagents"))
    return manifest, panels()


def challenge_score(task, attempt):
    if task.id != attempt["task_id"]:
        raise ValueError("Challenge receipt names a different fixture")
    correct = verify(task, attempt["candidate"])
    category = attempt["failure_category"] or (None if correct else "incorrect_answer")
    return {**attempt, "objective_correct": correct, "success": correct and category is None,
            "failure_category": category, "tokens": token_totals([attempt])}


def plain_plan(tasks) -> list[dict]:
    return [{"task_id": task.id, "arm": "plain", "hint": "", "strategy_id": None,
             "hint_bytes": 0, "selection_seconds": 0.0} for task in tasks]


def execute_phase(output, manifest, tasks, schedule, model, *, key, resume=False, prior=(),
                  token_source="measured", pace_requests=pace):
    if resume:
        if not (output / "checkpoint.sqlite").is_file():
            raise ValueError("No matching challenge checkpoint")
        schedule = saved_timing(output, schedule, True)
    else:
        output.mkdir(parents=True, exist_ok=False)
    task_map = {task.id: task for task in tasks}
    identities = [(entry["task_id"], entry["arm"]) for entry in schedule]
    if len(set(identities)) != len(schedule) or any(task_id not in task_map for task_id, _ in identities):
        raise ValueError("Invalid challenge schedule")
    with open_checkpoint(output) as checkpoint:
        run = checkpoint.open_run({**manifest, "plan": schedule, "run_id": uuid4().hex, "token_source": token_source},
                                  resume=resume)
        checkpoint.publish("run.json", json_text(run) + "\n")
        saved = checkpoint.rows()
        rows = []
        for entry, (task_id, arm) in zip(schedule, identities):
            name = f"{task_id}:{arm}"
            task = task_map[task_id]
            if name in saved and saved[name] is not None:
                rows.append(saved[name])
                continue
            if name in saved:
                attempt = {"task_id": task.id, "family": task.family, "template": task.template, "split": task.split,
                           "dataset_seed": task.seed, "candidate": None, "engine_state": "interrupted",
                           "failure_category": "execution_error", "elapsed_seconds": None,
                           "trace": {"requests": [{"token_source": "unavailable", "input_tokens": None,
                                                    "output_tokens": None}], "actions": [], "dispatched_tools": []}}
            else:
                pace_requests([*prior, *rows])
                checkpoint.begin(name)
                attempt = execute(task, model, Budget(), profile=PROFILE, strategy_hint=entry["hint"],
                                  output_parameter="max_completion_tokens", secret=key, token_source=token_source)
            row = {**challenge_score(task, attempt), **entry}
            row.pop("hint")
            checkpoint.commit(name, row)
            rows.append(row)
            checkpoint.publish("trials.jsonl", "".join(json_text(item) + "\n" for item in rows))
            if any(q.get("http_status") in {400, 401, 402, 403, 404} and not q.get("model_output_rejected")
                   for q in row["trace"]["requests"]):
                raise ValueError("Incompatible Groq response. The arm receipt was preserved.")
        checkpoint.publish("trials.jsonl", "".join(json_text(item) + "\n" for item in rows))
        return rows


def difficulty(rows: list[dict]) -> dict:
    correct = Counter(r["family"] for r in rows if r["success"])
    failures = Counter(r["failure_category"] for r in rows if not r["success"])
    usage = token_totals(rows)
    gate = (len(rows) == 12 and sum(correct.values()) >= 4 and len(correct) >= 3
            and usage["total_tokens"] is not None and not any(failures[c] for c in INFRA_FAILURES))
    return {"eligible": gate, "completed": len(rows), "successes": sum(correct.values()),
            "by_family": dict(correct), "failures": dict(failures), "usage": usage,
            "truncations": sum(q.get("finish_reason") == "length" for r in rows for q in r["trace"]["requests"])}


def extract_pool(rows):
    families = {r["family"] for r in rows if r["success"] and r["tokens"]["total_tokens"] is not None
                and r["tokens"]["requests_by_token_source"].keys() == {"measured"}
                and not any(q.get("finish_reason") == "length" for q in r["trace"]["requests"])}
    return {family: RECIPES[family] for family in sorted(families)}


def matched_plan(tasks, pool, identity, *, store=None, build_tokens=None):
    arms = FIT_ARMS if store is None else EVAL_ARMS
    rng = random.Random(91321 if store is None else 91322)
    tasks = sorted(tasks, key=lambda task: task.id)
    rng.shuffle(tasks)
    orders = list(itertools.permutations(arms))
    rng.shuffle(orders)
    scheduled = []
    for i, task in enumerate(tasks):
        start = monotonic()
        related = pool.get(task.family)
        alternatives = [r for family, r in pool.items() if family != task.family and related is not None
                        and abs(len(r.description.encode()) - len(related.description.encode())) <= 24]
        if not alternatives:
            raise ValueError(f"Learning did not produce a verified recipe and matched control for {task.family}")
        control = rng.choice(alternatives)
        duration = monotonic() - start
        choices = {"plain": (None, 0.0), "similarity": (related, duration),
                   "shuffled_irrelevant": (control, duration)}
        if store is not None:
            for mode in ("reliability", "cost-aware"):
                start = monotonic()
                outcome = select(task.instruction, [related], family=task.family, recipient=identity,
                                 policy=SelectionPolicy(mode, extraction_tokens=build_tokens,
                                                        extraction_horizon=90), store=store)
                choices[mode] = (outcome.recipe if outcome else None, duration + monotonic() - start)
        for pos, arm in enumerate(orders[i % len(orders)]):
            recipe, elapsed = choices[arm]
            hint = recipe.description if recipe else ""
            scheduled.append({"task_id": task.id, "arm": arm, "order_position": pos,
                              "hint": hint, "hint_bytes": len(hint.encode()),
                              "strategy_id": recipe.id if recipe else None,
                              "recipe_family": recipe.family if recipe else None,
                              "selection_seconds": elapsed})
    return scheduled


def load_phase(path, state, tasks, expected):
    from contextlib import closing
    import sqlite3

    with closing(sqlite3.connect((path / "checkpoint.sqlite").resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        stored = json.loads(db.execute("SELECT data FROM manifest WHERE id=1").fetchone()[0])
        rows = {name: json.loads(row) if row else None for name, row in db.execute("SELECT id,row FROM trials")}
    task_map = {task.id: task for task in tasks}
    # The original checkpoint key 'plan' stores the arm schedule. Billing
    # attestation is bound by the registration and provider/spend fields.
    if (stored["token_source"] != "measured" or any(stored.get(k) != v for k, v in state.items()
                                                    if k != "plan" or v != "free_attested")
            or saved_timing(path, expected, True) != stored["plan"]):
        raise ValueError("Challenge receipts differ from the registered measured phase")
    ordered = []
    for entry in stored["plan"]:
        row = rows.get(f'{entry["task_id"]}:{entry["arm"]}')
        if (row is None or any(row.get(k) != v for k, v in entry.items() if k != "hint")
                or challenge_score(task_map[entry["task_id"]], row)["success"] != row["success"]
                or token_totals([row]) != row["tokens"]):
            raise ValueError("Missing or inconsistent challenge receipt")
        ordered.append(row)
    if len(ordered) != len(rows):
        raise ValueError("Unplanned checkpoint rows")
    return ordered, digest(json_text([stored, ordered]).encode())


def phase_inputs(phase, root, *, database=None):
    from .memory import strategy_identity

    manifest, tasks = registered()
    state = {**manifest, "phase": phase}
    if phase == "development":
        return state, tasks[phase], plain_plan(tasks[phase]), [], None
    development, dev_digest = load_phase(root / "development", {**manifest, "phase": "development"},
                                         tasks["development"], plain_plan(tasks["development"]))
    if not difficulty(development)["eligible"]:
        raise ValueError("Development difficulty or instrumentation stops live progression")
    state["development_sha256"] = dev_digest
    if phase == "learning":
        return state, tasks[phase], plain_plan(tasks[phase]), development, None
    learning_state = {**state, "phase": "learning"}
    learning, learned_digest = load_phase(root / "learning", learning_state,
                                          tasks["learning"], plain_plan(tasks["learning"]))
    start = monotonic()
    pool = extract_pool(learning)
    extraction_seconds = monotonic() - start
    state["learning_sha256"] = learned_digest
    state["pool"] = {k: asdict(v) for k, v in pool.items()}
    identity = strategy_identity("groq", MODEL, REVISION, PROFILE)
    fit_plan = matched_plan(tasks["fit"], pool, identity)
    if phase == "fit":
        return state, tasks[phase], fit_plan, [*development, *learning], None
    fit, cohort = load_phase(root / "fit", {**state, "phase": "fit"}, tasks["fit"], fit_plan)
    records = projected(fit, identity)
    learning_tokens = token_totals(learning)["total_tokens"]
    fit_tokens = token_totals(fit)["total_tokens"]
    build = learning_tokens + fit_tokens if learning_tokens is not None and fit_tokens is not None else None
    with ReliabilityStore(database, scope="live", cohort=cohort) as store:
        store._add(records)
        expected = digest(json_text(["live", cohort, [json_text(asdict(r)) for r in sorted(records, key=lambda r: (r.recipient,r.task))]]).encode())
        if store.fingerprint() != expected:
            raise ValueError("Challenge evidence database has out-of-cohort contents")
        schedule = matched_plan(tasks["evaluation"], pool, identity, store=store, build_tokens=build)
    activated = Counter(r["arm"] for r in schedule if r["arm"] in {"reliability", "cost-aware"} and r["strategy_id"])
    metrics = evaluation_report(fit, dict.fromkeys(FIT_ARMS, 0), arms=FIT_ARMS)
    info = {"fit": {**metrics, "design": DESIGN}, "cohort": cohort, "snapshot": expected, "eligible_pairs": len(records),
            "weighted_activation": dict(activated), "learning_tokens": learning_tokens, "fit_tokens": fit_tokens,
            "extraction_seconds": extraction_seconds, "recipient": identity}
    state.update(cohort=cohort, snapshot=expected, learning_tokens=learning_tokens, build_tokens=build)
    return state, tasks["evaluation"], schedule, [*development, *learning, *fit], info
