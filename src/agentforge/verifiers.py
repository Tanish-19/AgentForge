"""Deterministic scorer. The agent receives only instructions and fixture data."""

import ast
import csv
import io
import json
import statistics

from .tasks import Task


VERIFIER_VERSION = "exact-json-v1"


def reference(task: Task) -> object:
    name, fixture = task.template, task.fixture
    if task.family == "csv":
        rows = list(csv.DictReader(io.StringIO(fixture)))
        match name:
            case "csv_sum":
                return sum(int(row["units"]) for row in rows)
            case "csv_filter_sum":
                return sum(int(row["units"]) for row in rows if row["group"] == "A")
            case "csv_weighted":
                return sum(int(row["units"]) * int(row["rate"]) for row in rows)
    if task.family == "python":
        # Parse the fixed procedural snippets as data and calculate their outputs.
        # The scorer never evaluates a Python expression or candidate as code.
        tree = ast.parse(fixture)
        match name:
            case "python_range_sum":
                expression = tree.body[0].value.args[0]
                start, end = (node.value for node in expression.left.args[0].args)
                return (start + end - 1) * (end - start) // 2 + expression.right.value
            case "python_stride" | "python_index":
                values = [node.value for node in tree.body[0].value.elts]
                if name == "python_stride":
                    return values[0] + values[2] + values[4]
                modulus = tree.body[1].value.args[0].right.value
                return (values[3] + values[0]) % modulus
    data = json.loads(fixture)
    match name:
        case "clean_trim":
            return [value.strip() for value in data]
        case "clean_unique":
            return list(dict.fromkeys(data))
        case "clean_normalize":
            return list(dict.fromkeys(value.strip().lower() for value in data))
        case "numeric_sum":
            return sum(data)
        case "numeric_span":
            low, *_, high = sorted(data)
            return high - low
        case "numeric_median":
            return statistics.median(data)
        case "transform_reverse":
            return list(reversed(data))
        case "transform_sort":
            return sorted(data)
        case "transform_pairs":
            return [second - first for first, second in data]
        case "json_field":
            return data["result"]["value"]
        case "json_count":
            return sum(item["active"] is True for item in data["items"])
        case "json_select":
            return [item["id"] for item in data["items"] if item["active"] is True]
        case _:
            raise ValueError(f"No verifier for {name}")


def same_value(candidate: object, expected: object) -> bool:
    if type(candidate) is not type(expected):
        return False
    if isinstance(expected, list):
        return len(candidate) == len(expected) and all(
            same_value(actual, target) for actual, target in zip(candidate, expected)
        )
    return candidate == expected


def verify(task: Task, candidate: object) -> bool:
    expected = reference(task)
    if isinstance(candidate, str):
        try:
            candidate = json.loads(candidate)
        except (ValueError, RecursionError):
            return False
    return same_value(candidate, expected)
