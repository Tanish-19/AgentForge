"""Frozen plans, live fit admission and paired analysis for development V2."""

from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import asdict
import itertools
import json
from math import ceil, comb
from pathlib import Path
import random
import sqlite3
from statistics import mean, median
from time import monotonic

from .dataset import source_digest
from .diagnostics import diagnose
from .exposure import ARMS, MAX_LENGTH_DIFFERENCE
from .reliability import COMPARATORS, ReliabilityStore, eligible_blocks, estimate
from .results import score, token_totals
from .runner import require_baseline
from .selection import SelectionPolicy, select
from .strategies import extract, relevance
from .study_v2 import DESIGN, eligibility, panels, registration
from .tasks import Task, digest, json_text

FIT_ARMS = ARMS
EVAL_ARMS = (*FIT_ARMS, "reliability", "cost-aware")


def inputs() -> tuple[dict, dict[str, list[Task]]]:
    pilot = Path("benchmarks/pilot-v1")
    manifest = registration(Path("EXPERIMENTAL_PROTOCOL_V2.md"), pilot)
    if manifest != json.loads(Path("benchmarks/development-v2/registration.json").read_text()):
        raise ValueError("V2 registration or pinned inputs differ")
    require_baseline(Path("smolagents"))
    return manifest, panels(pilot)


def read_phase(path: Path, manifest: dict, tasks: list[Task], *, phase: str,
               expected: list[dict]) -> tuple[list[dict], str]:
    """Validate live receipts against a reproducible schedule before fitting or reading results."""
    uri = (path / "checkpoint.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        (stored,) = db.execute("SELECT data FROM manifest WHERE id=1").fetchone()
        run = json.loads(stored)
        if (any(run.get(key) != value for key, value in manifest.items()) or run["phase"] != phase
                or run["token_source"] != "measured" or
                [{k: v for k, v in row.items() if k != "selection_seconds"} for row in run["plan"]] !=
                [{k: v for k, v in row.items() if k != "selection_seconds"} for row in expected]):
            raise ValueError("Receipt differs from the registered live phase and schedule")
        rows = {key: json.loads(data) if data is not None else None
                for key, data in db.execute("SELECT id,row FROM trials")}
    ids = [f"{arm['task_id']}:{arm['arm']}" for arm in expected]
    if set(rows) != set(ids) or any(row is None for row in rows.values()):
        raise ValueError("The registered phase has incomplete arm receipts")
    by_task = {task.id: task for task in tasks}
    ordered = []
    for entry, name in zip(run["plan"], ids):
        row = rows[name]
        task = by_task[entry["task_id"]]
        if (any(row.get(k) != v for k, v in entry.items() if k != "hint")
                or score(task, row)["success"] != row["success"] or token_totals([row]) != row["tokens"]):
            raise ValueError("Outcome or usage receipt differs from its task and schedule")
        ordered.append(row)
    return ordered, digest(json_text([run, ordered]).encode())


def verified_pool(tasks: list[Task], rows: list[dict]) -> list:
    by_id = {task.id: task for task in tasks}
    recipes = {r.key: r for row in rows if row["success"]
               if (r := extract(by_id[row["task_id"]], True, diagnose(row))) is not None}
    return [recipes[key] for key in sorted(recipes)]


def plan(tasks: list[Task], recipes: list, *, identity: str,
         store: ReliabilityStore | None = None, build_tokens: int | None = None,
         fixed_timing: bool = False) -> list[dict]:
    arms = FIT_ARMS if store is None else EVAL_ARMS
    rng = random.Random(812771 if store is None else 812772)
    tasks = sorted(tasks, key=lambda t: t.id)
    rng.shuffle(tasks)
    orders = list(itertools.permutations(arms))
    rng.shuffle(orders)
    scheduled = []
    for index, task in enumerate(tasks):
        started = monotonic()
        applicable = [r for r in recipes if r.family == task.family and r.key == task.template
                      and relevance(task.instruction, r) > 0]
        if not applicable:
            raise ValueError("The frozen pool cannot cover the scheduled task family")
        baseline = min(applicable, key=lambda r: (-relevance(task.instruction, r), r.id))
        options = [r for r in recipes if r.family != task.family and
                   abs(len(r.description.encode()) - len(baseline.description.encode())) <= MAX_LENGTH_DIFFERENCE]
        if not options:
            raise ValueError("The frozen pool has no length-matched irrelevant candidate")
        control = rng.choice(sorted(options, key=lambda r: r.id))
        base_seconds = monotonic() - started
        choices = {"plain": (None, 0.0), "similarity": (baseline, base_seconds),
                   "shuffled_irrelevant": (control, base_seconds)}
        if store is not None:
            for mode in ("reliability", "cost-aware"):
                started = monotonic()
                choice = select(task.instruction, applicable, family=task.family, recipient=identity,
                                policy=SelectionPolicy(mode, extraction_tokens=build_tokens, extraction_horizon=90),
                                store=store)
                choices[mode] = (choice.recipe if choice else None, base_seconds + monotonic() - started)
        for position, arm in enumerate(orders[index % len(orders)]):
            recipe, elapsed = choices[arm]
            scheduled.append({"task_id": task.id, "arm": arm, "order_position": position,
                              "strategy_key": recipe.key if recipe else None, "strategy_id": recipe.id if recipe else None,
                              "hint": recipe.description if recipe else "",
                              "hint_bytes": len(recipe.description.encode()) if recipe else 0,
                              "selection_seconds": 0.0 if fixed_timing else elapsed})
    return scheduled


def saved_timing(output: Path, schedule: list[dict], resume: bool) -> list[dict]:
    if not resume:
        return schedule
    uri = (output / "checkpoint.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        row = db.execute("SELECT data FROM manifest WHERE id=1").fetchone()
        if row is None:
            raise ValueError("No committed phase schedule to resume")
        original = json.loads(row[0])["plan"]
    def clean(items):
        return [{k: v for k, v in item.items() if k != "selection_seconds"} for item in items]
    if clean(original) != clean(schedule):
        raise ValueError("Reconstructed schedule differs from the frozen checkpoint")
    return original


def fit_inputs(manifest: dict, samples: dict, source: Path, *, identity: str) -> tuple[dict, list, list, int]:
    tasks = samples["eligibility"]
    expected = [{"task_id": task.id, "arm": "plain", "hint": ""} for task in tasks]
    rows, fingerprint = read_phase(source, manifest, tasks, phase="eligibility", expected=expected)
    if not eligibility(rows, tasks)["eligible"]:
        raise ValueError("The V2 recipient did not satisfy the registered capability gate")
    recipes = verified_pool(tasks, rows)
    schedule = plan(samples["fit"], recipes, identity=identity)
    state = {**manifest, "phase": "fit", "eligibility_sha256": fingerprint, "identity": identity,
             "recipe_keys": [r.key for r in recipes],
             "fit_sources": {n: source_digest(n) for n in ("study_v2_evaluation.py", "strategies.py",
                                                           "selection.py", "reliability.py")}}
    return state, recipes, schedule, token_totals(rows)["total_tokens"]


def projected(rows: list[dict], identity: str) -> list:
    observations = []
    for row in rows:
        arm = row["arm"]
        observed = any(q["token_source"] == "measured" for q in row["trace"]["requests"])
        observations.append({**row, "verified_success": row["success"], "model_seed": 11,
                             "supply_status": ("response_observed" if observed else "attempted")
                             if row["strategy_id"] else "absent",
                             "applicable_for_task": None if arm == "plain" else arm == "similarity",
                             "token_sources": row["tokens"]["requests_by_token_source"],
                             "measured_tokens": row["tokens"]["total_tokens"]})
    return eligible_blocks(observations, recipient=identity, token_source="measured")


def process_fit(manifest: dict, samples: dict, source: Path, fit: Path, database: Path, *, identity: str) -> dict:
    state, recipes, expected, build_tokens = fit_inputs(manifest, samples, source, identity=identity)
    rows, fit_digest = read_phase(fit, state, samples["fit"], phase="fit", expected=expected)
    records = projected(rows, identity)
    with ReliabilityStore(database, scope="live", cohort=fit_digest) as store:
        store._add(records)
        expected_snapshot = digest(json_text(["live", fit_digest, [
            json_text(asdict(row)) for row in sorted(records, key=lambda r: (r.recipient, r.task))
        ]]).encode())
        if store.fingerprint() != expected_snapshot:
            raise ValueError("Reliability database contains rows outside the sealed fit evidence")
        estimates = [
            {"strategy": r.key, "strategy_id": r.id, "family": r.family,
             "comparisons": {c: asdict(estimate(store.rows(r.id, r.family, identity), c)) for c in COMPARATORS}}
            for r in recipes
        ]
        all_tokens = token_totals(rows)["total_tokens"]
        total_build = all_tokens + build_tokens if all_tokens is not None else None
        schedule = plan(samples["evaluation"], recipes, identity=identity, store=store, build_tokens=total_build)
        activated = Counter(entry["arm"] for entry in schedule if entry["arm"] in {"reliability", "cost-aware"}
                            and entry["strategy_id"] is not None)
        return {"eligible_blocks": len(records), "fit_sha256": fit_digest, "snapshot_sha256": expected_snapshot,
                "capability_tokens": build_tokens, "fit_tokens": all_tokens, "build_tokens": total_build,
                "weighted_activation": dict(activated), "estimates": estimates, "schedule": schedule,
                "fit_analysis": evaluation_report(rows, dict.fromkeys(FIT_ARMS, 0), arms=FIT_ARMS)}


def paired_groups(rows: list[dict], arms: tuple[str, ...]) -> list[dict]:
    groups = defaultdict(dict)
    for row in rows:
        group = groups[row["task_id"]]
        if row["arm"] not in arms or row["arm"] in group or (
                group and next(iter(group.values()))["family"] != row["family"]):
            raise ValueError("Duplicate arm or mismatched comparison fixture")
        group[row["arm"]] = row
    if any(set(block) != set(arms) for block in groups.values()):
        raise ValueError("Comparison requires all planned arms")
    return list(groups.values())


def exact_loss_upper(losses: int, count: int) -> float:
    if not 0 <= losses <= count or count == 0:
        raise ValueError("Exact loss bound needs observed pairs")
    if losses == count:
        return 1.0
    lower, upper = 0.0, 1.0
    for _ in range(42):
        p = (lower + upper) / 2
        cdf = sum(comb(count, k) * p**k * (1-p)**(count-k) for k in range(losses + 1))
        if cdf > 0.025:
            lower = p
        else:
            upper = p
    return upper


def evaluation_report(rows: list[dict], build: dict[str, int | None], *, draws: int = 10_000,
                      arms: tuple[str, ...] = EVAL_ARMS) -> dict:
    blocks = paired_groups(rows, arms)
    if not blocks:
        raise ValueError("No paired blocks")
    baseline = "similarity"

    def metrics(sample, arm):
        group = [block[arm] for block in sample]
        success = sum(r["success"] for r in group)
        usage = token_totals(group)
        total = usage["total_tokens"]
        cost = total + build[arm] if total is not None and build[arm] is not None else None
        times = [r["elapsed_seconds"] + r.get("selection_seconds", 0)
                 for r in group if r["elapsed_seconds"] is not None]
        return {"successes": success, "count": len(group), "success_rate": success / len(group),
                "usage": usage, "build_tokens": build[arm], "total_tokens": cost,
                "tokens_per_success": cost / success if cost is not None and success else None,
                "mean_seconds": mean(times) if len(times) == len(group) else None,
                "p50_seconds": median(times) if times else None,
                "p95_seconds": sorted(times)[ceil(0.95 * len(times)) - 1] if times else None,
                "hints": sum(r.get("strategy_id") is not None for r in group),
                "mean_hint_bytes": mean(r.get("hint_bytes", 0) for r in group),
                "mean_selection_seconds": mean(r.get("selection_seconds", 0) for r in group)}

    def compare(a, b):
        a_cost, b_cost = a["tokens_per_success"], b["tokens_per_success"]
        a_time, b_time = a["mean_seconds"], b["mean_seconds"]
        return {"cost_ratio": a_cost / b_cost if a_cost is not None and b_cost else None,
                "success_difference": a["success_rate"] - b["success_rate"],
                "latency_difference": a_time - b_time if a_time is not None and b_time is not None else None}

    result = {arm: metrics(blocks, arm) for arm in arms}
    strata = defaultdict(list)
    for block in blocks:
        strata[block[baseline]["family"]].append(block)
    rng = random.Random(90210)
    fields = ("cost_ratio", "success_difference", "latency_difference")
    samples = {arm: {k: [] for k in fields} for arm in arms if arm != baseline}
    for _ in range(draws):
        sampled = [row for family in sorted(strata) for row in rng.choices(strata[family], k=len(strata[family]))]
        base = metrics(sampled, baseline)
        for arm, contrasts in samples.items():
            values = compare(metrics(sampled, arm), base)
            for field, value in values.items():
                if value is not None:
                    contrasts[field].append(value)

    def interval(values):
        values = sorted(values)
        n = len(values)
        return [values[int(0.025 * (n-1))], values[ceil(0.975 * (n-1))]] if n else None

    contrasts = {}
    for arm, bootstrap in samples.items():
        pairs = Counter((b[arm]["success"], b[baseline]["success"]) for b in blocks)
        contrasts[arm] = {
            **compare(result[arm], result[baseline]), "gains": pairs[True, False], "losses": pairs[False, True],
            "both_success": pairs[True, True], "both_fail": pairs[False, False],
            "loss_upper_97_5": exact_loss_upper(pairs[False, True], len(blocks)),
            "intervals_95": {k: interval(v) for k, v in bootstrap.items()},
            "undefined_draws": {k: draws-len(v) for k, v in bootstrap.items()},
        }
    main = contrasts.get("cost-aware")
    claim = bool(main and main["cost_ratio"] is not None and main["cost_ratio"] <= 0.9
                 and main["undefined_draws"]["cost_ratio"] == 0 and main["intervals_95"]["cost_ratio"][1] < 1
                 and main["loss_upper_97_5"] < 0.05 and len(blocks) == 90
                 and result["cost-aware"]["hints"] > 0)
    return {"design": DESIGN, "pairs": len(blocks), "arm_metrics": result, "contrasts_vs_similarity": contrasts,
            "exploratory_signal": claim, "bootstrap_draws": draws}
