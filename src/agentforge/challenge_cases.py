"""Procedurally generated challenge fixtures with independent typed oracles."""

import ast
import csv
from dataclasses import asdict
import io
import json
import random

from .strategies import Recipe
from .tasks import Task, digest, json_text

DESIGN = "agentforge-challenge-v3"
FAMILIES = ("csv", "cleaning", "numeric", "transform", "json", "python")
SPECS = {
    "learning": ((701, 709), 1),
    "development": ((809, 811), 1),
    "fit": ((907, 911, 919), 2),
    "evaluation": ((1009, 1013, 1019), 5),
}
PARAMETERS = (
    ("north", "A", 2, 3, 2),
    ("south", "B", 1, 5, 3),
    ("east", "C", 3, 2, 2),
    ("west", "D", 2, 4, 3),
)
OPERATIONS = {
    "csv": ("inventory_credit", "inventory_debit", "inventory_audit", "inventory_recount"),
    "cleaning": ("priority_labels", "licensed_labels", "approved_labels", "reviewed_labels"),
    "numeric": ("reserve_shortfalls", "reserve_excesses", "reserve_reconcile", "reserve_forecast"),
    "transform": ("route_margin", "route_deficit", "route_rebalance", "route_priority"),
    "json": ("catalog_orders", "catalog_returns", "catalog_release", "catalog_dispatch"),
    "python": ("loop_stride_gain", "loop_stride_loss", "loop_branch_total", "loop_branch_shortfall"),
}
RECIPES = {family: Recipe(f"challenge_v3_{family}", family, text, "Transferable same-family procedure.",
                          "Use the current task rules and its current input.")
           for family, text in {
    "csv": "Use the CSV header to identify columns. Filter records before grouping, aggregate signed values for each key, then apply the group threshold and sort.",
    "cleaning": "Normalize labels before comparison. Prepare the exclusion set first, then track seen labels across batches and append each eligible label only once.",
    "numeric": "Compute each row's signed balance separately. Compare against the threshold before ranking, select the requested count, then sum only those balances.",
    "transform": "Build a lookup with the reference table. Join on the key before computing scores, discard ineligible records, and use the stated tie break when sorting.",
    "json": "Read the exact nested path and build the lookup first. At each level check its status, then aggregate only joined records that pass every filter.",
    "python": "Trace iterations in order. Resolve the slice before the loop, follow one branch per element, and carry forward the updated accumulator and relevant index.",
}.items()}


def make_case(family: str, variant: int, rng: random.Random) -> tuple[str, str]:
    region, group, step, threshold, count = PARAMETERS[variant]
    reverse = variant in {1, 3}
    first, second = ("debit", "credit") if reverse else ("credit", "debit")
    labels = list("abcdef")
    prefix = str(rng.randrange(100, 999))
    keys = [f"{prefix}{key}" for key in labels]
    if family == "csv":
        city = [region, "other"]
        rows = [(key, city[i % 2], rng.randrange(2, 20), rng.randrange(0, 9), str(i % 4 != 0).lower())
                for i, key in enumerate(rng.choices(keys, k=16))]
        stream = io.StringIO()
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("sku", "zone", "credit", "debit", "active"))
        writer.writerows(rows)
        return (f"Audit this CSV for zone {region}. Among active rows only, aggregate {first} minus {second} per sku. "
                f"Return the sorted JSON list of SKUs whose aggregate is at least {threshold}.",
                stream.getvalue())
    if family == "cleaning":
        raw = [f" {key.upper()} " if i % 2 else key for i, key in enumerate(rng.choices(keys, k=18))]
        data = {"deny": [keys[-1].upper()], "batches": [{"group": group if i != 1 else "other",
                 "labels": raw[i * 6:(i + 1) * 6]} for i in range(3)]}
        order = "sorted order" if reverse else "first occurrence order across batches"
        instruction = (f"Return a JSON list of unique labels from batches with group {group}, in {order}. "
                       "Strip and lowercase both labels and deny entries before excluding any label in deny. "
                       "The root object has deny and batches. Each batch has group and labels.")
    elif family == "numeric":
        data = [[rng.randrange(1, 42), rng.randrange(1, 37), i % 3 != 0] for i in range(12)]
        side = "second minus first" if reverse else "first minus second"
        instruction = (f"Rows are [first, second, open]. For open rows, compute {side}. Keep balances above "
                       f"{threshold}. Return the integer sum of the largest {count} kept balances, or all if fewer.")
    elif family == "transform":
        data = {"left": [[key, rng.randrange(2, 23)] for key in keys],
                "right": [[key, rng.randrange(1, 15)] for key in keys[1:]]}
        rng.shuffle(data["left"])
        rng.shuffle(data["right"])
        side = "right minus left" if reverse else "left minus right"
        instruction = (f"Join the left and right tables on key. Rows are [key, value]. Compute {side} for "
                       f"matched keys, keep scores at least {threshold}, and return a JSON list of keys "
                       "ordered by descending score, breaking ties by ascending key.")
    elif family == "json":
        data = {"info": {"catalog": {key: rng.randrange(3, 18) for key in keys[:-1]}},
                "payload": {"sites": [{"open": i != 1, "events": [{"key": rng.choice(keys),
                "ready": rng.choice([True, False]), "offset": rng.randrange(1, 20)}
                for _ in range(6)]} for i in range(3)]}}
        side = "offset minus catalog price" if reverse else "catalog price minus offset"
        instruction = (f"From payload.sites take only open sites and their ready events. Join event key to "
                       f"info.catalog, skipping unknown keys. For each joined event compute {side}; "
                       f"sum only values at least {threshold}. Return an integer.")
    else:
        values = [rng.randrange(-12, 18) for _ in range(14)]
        operation = "total -= value" if reverse else "total += value"
        snippet = (f"values = {values!r}\ntotal = {threshold}\n"
                   f"for i, value in enumerate(values[1::{count}]):\n"
                   f"    if value >= {step}:\n        {operation}\n"
                   "    else:\n        total += i - value\nprint(total)")
        return "Determine the exact integer printed by this Python 3 snippet.", snippet
    return instruction, json_text(data)


def panels() -> dict[str, list[Task]]:
    result = {}
    seen = set()
    for variant, (phase, (seeds, count)) in enumerate(SPECS.items()):
        tasks = []
        for seed in seeds:
            for index in range(count):
                for family in FAMILIES:
                    template = OPERATIONS[family][variant]
                    identity = digest(json_text([DESIGN, phase, seed, index, template]).encode())[:24]
                    instruction, fixture = make_case(family, variant, random.Random(int(identity, 16)))
                    fixture_key = (family, fixture)
                    if fixture_key in seen:
                        raise ValueError("Duplicate registered challenge input")
                    seen.add(fixture_key)
                    # The Task split is internal to the execution adapter. The panel owns the real study split.
                    tasks.append(Task(identity, "validation", seed, index, family, template, instruction, fixture))
        result[phase] = tasks
    return result


def oracle(task: Task) -> int | list[str]:
    """Compute a reference without running generated code or parsing the model prompt."""
    variant = OPERATIONS[task.family].index(task.template)
    region, group, step, threshold, count = PARAMETERS[variant]
    sign = -1 if variant in {1, 3} else 1
    if task.family == "csv":
        groups = {}
        for row in csv.DictReader(io.StringIO(task.fixture)):
            if row["zone"] == region and row["active"] == "true":
                sku = row["sku"]
                groups[sku] = groups.get(sku, 0) + sign * (int(row["credit"]) - int(row["debit"]))
        return sorted(sku for sku, balance in groups.items() if balance >= threshold)
    if task.family == "python":
        values = ast.literal_eval(task.fixture.splitlines()[0].partition("=")[2].strip())
        return threshold + sum(sign * n if n >= step else i - n
                               for i, n in enumerate(values[1::count]))
    data = json.loads(task.fixture)
    if task.family == "cleaning":
        deny = {value.strip().lower() for value in data["deny"]}
        labels = dict.fromkeys(label.strip().lower() for batch in data["batches"]
                               if batch["group"] == group for label in batch["labels"])
        kept = [label for label in labels if label not in deny]
        return kept if sign == 1 else sorted(kept)
    if task.family == "numeric":
        eligible = [sign * (a - b) for a, b, enabled in data if enabled and sign * (a - b) > threshold]
        return sum(sorted(eligible, reverse=True)[:count])
    if task.family == "transform":
        right = dict(data["right"])
        ranked = [(-sign * (left - right[key]), key) for key, left in data["left"]
                  if key in right and sign * (left - right[key]) >= threshold]
        return [key for _, key in sorted(ranked)]
    catalog = data["info"]["catalog"]
    values = [sign * (catalog[event["key"]] - event["offset"])
              for site in data["payload"]["sites"] if site["open"] for event in site["events"]
              if event["ready"] and event["key"] in catalog]
    return sum(value for value in values if value >= threshold)


def verify(task: Task, candidate: object) -> bool:
    expected = oracle(task)
    if type(expected) is int:
        return type(candidate) is int and candidate == expected
    return type(candidate) is list and all(type(v) is str for v in candidate) and candidate == expected


def panel_hash(tasks: list[Task]) -> str:
    return digest(json_text([asdict(task) for task in tasks]).encode())
