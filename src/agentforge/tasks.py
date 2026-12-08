"""Versioned benchmark task templates and their public input format."""

import csv
import io
import json
import random
from dataclasses import dataclass
from hashlib import sha256


SUITE = "agentforge-procedural-v1"
SPLITS = ("learning", "validation", "heldout")
BANDS = {"learning": (1, 9), "validation": (21, 39), "heldout": (61, 89)}


def json_text(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


@dataclass(frozen=True)
class Task:
    id: str
    split: str
    seed: int
    index: int
    family: str
    template: str
    instruction: str
    fixture: str


@dataclass(frozen=True)
class Template:
    family: str
    instruction: str


# Entries in each row belong exclusively to learning, validation and heldout.
TEMPLATES = {
    "csv": (
        ("csv_sum", "Sum the units column of the CSV. Return an integer."),
        ("csv_filter_sum", "Sum units for rows whose group is A in the CSV. Return an integer."),
        ("csv_weighted", "Sum units multiplied by rate for each CSV row. Return an integer."),
    ),
    "cleaning": (
        ("clean_trim", "Trim whitespace from every string in the JSON list. Keep order. Return a JSON list."),
        ("clean_unique", "Keep only the first occurrence of each string in the JSON list. Return a JSON list."),
        ("clean_normalize", "Trim each string, lowercase it, then keep only first occurrences. Return a JSON list."),
    ),
    "numeric": (
        ("numeric_sum", "Add all integers in the JSON list. Return an integer."),
        ("numeric_span", "Subtract the smallest integer from the largest integer in the JSON list. Return an integer."),
        ("numeric_median", "Find the middle integer after sorting the JSON list numerically. Return an integer."),
    ),
    "transform": (
        ("transform_reverse", "Reverse the order of the JSON list. Return a JSON list."),
        ("transform_sort", "Sort the JSON list numerically in ascending order. Return a JSON list."),
        ("transform_pairs", "For each pair in the JSON list, emit the second integer minus the first. Keep pair order. Return a JSON list."),
    ),
    "json": (
        ("json_field", "Return the integer stored at result.value in the JSON document."),
        ("json_count", "Count the objects in items whose active field is true. Return an integer."),
        ("json_select", "Return a JSON list of the id values for active items in source order."),
    ),
    "python": (
        ("python_range_sum", "Determine the exact integer printed by the Python 3 snippet."),
        ("python_stride", "Determine the exact integer printed by the Python 3 snippet."),
        ("python_index", "Determine the exact integer printed by the Python 3 snippet."),
    ),
}
REGISTRY = {name: Template(family, instruction)
            for family, entries in TEMPLATES.items() for name, instruction in entries}
ASSIGNMENTS = {
    split: tuple(entries[index][0] for entries in TEMPLATES.values())
    for index, split in enumerate(SPLITS)
}


def build_fixture(template: str, rng: random.Random, band: tuple[int, int]) -> str:
    values = rng.sample(range(band[0], band[1] + 1), 5)
    a, b, c, d, e = values
    match template:
        case "csv_sum" | "csv_filter_sum" | "csv_weighted":
            rows = [("group", "units", "rate"), ("A", a, 3), ("B", b, 2), ("A", c, 4)]
            buffer = io.StringIO()
            csv.writer(buffer, lineterminator="\n").writerows(rows)
            return buffer.getvalue()
        case "clean_trim":
            data = [f" ID{a} ", f" ID{b}", f"ID{c} "]
        case "clean_unique":
            data = [f"K{a}", f"K{b}", f"K{a}", f"K{c}", f"K{b}"]
        case "clean_normalize":
            data = [f" K{a} ", f"K{b}", f"k{a}", f" k{c} ", f"k{b} "]
        case "numeric_sum" | "numeric_span" | "numeric_median" | "transform_sort" | "transform_reverse":
            data = values
        case "transform_pairs":
            data = [[a, b], [c, d], [e, a]]
        case "json_field":
            data = {"result": {"value": a}, "value": b}
        case "json_count" | "json_select":
            data = {"items": [{"id": value, "active": rng.choice([True, False])} for value in values]}
        case "python_range_sum":
            return f"print(sum(range({a % 3}, {3 + b % 5})) + {c})"
        case "python_stride":
            return f"values = {values!r}\nprint(sum(values[::2]))"
        case "python_index":
            return f"values = {values!r}\nprint((values[-2] + values[0]) % {5 + b % 7})"
        case _:
            raise ValueError(f"Unknown template {template}")
    return json_text(data)


def generate(split: str, seeds: tuple[int, ...], per_template: int) -> list[Task]:
    if split not in SPLITS or not seeds or len(set(seeds)) != len(seeds) or per_template < 1:
        raise ValueError("A known split, unique seeds and a positive sample count are required")
    tasks = []
    seen = set()
    for seed in seeds:
        for index in range(per_template):
            for name in ASSIGNMENTS[split]:
                identity = [SUITE, split, seed, index, name]
                task_id = digest(json_text(identity).encode())[:24]
                template = REGISTRY[name]
                rng = random.Random(int(task_id, 16))
                for _ in range(1_000):
                    fixture = build_fixture(name, rng, BANDS[split])
                    if (name, fixture) not in seen:
                        break
                else:
                    raise ValueError(f"Template {name} could not provide another unique fixture")
                seen.add((name, fixture))
                tasks.append(Task(task_id, split, seed, index, template.family, name, template.instruction, fixture))
    return tasks
