"""Reviewed strategy recipes and deterministic extraction from safe outcome signals."""

from dataclasses import dataclass
import re

from .diagnostics import Diagnosis
from .tasks import REGISTRY, Task, digest


EXTRACTOR = "catalog-v1"


@dataclass(frozen=True)
class Recipe:
    key: str
    family: str
    description: str
    applicability: str
    limitations: str

    @property
    def id(self) -> str:
        return digest(f"{EXTRACTOR}:{self.key}".encode())[:24]


PROCEDURES = {
    "csv_sum": "Read the header, identify the requested numeric column and add its values across the data rows.",
    "csv_filter_sum": "Filter data rows by the requested group before adding the requested numeric column. Verify that each included row meets the predicate.",
    "csv_weighted": "Multiply the two requested columns within each data row, then add the row products.",
    "clean_trim": "Trim leading and trailing whitespace from each string independently and preserve input order.",
    "clean_unique": "Scan from left to right and append each string only on its first occurrence. Return the list in encounter order.",
    "clean_normalize": "Trim and lowercase each string before checking whether it is a duplicate. Preserve the first normalized occurrence.",
    "numeric_sum": "Add each integer exactly once and check the running total.",
    "numeric_span": "Identify both the smallest and largest values, then subtract the smallest from the largest.",
    "numeric_median": "Sort the values numerically and select the middle element for an odd-length list.",
    "transform_reverse": "Read the list from its last element to its first and preserve the values.",
    "transform_sort": "Sort by numeric value, then check adjacent values are nondecreasing and the element count is unchanged.",
    "transform_pairs": "For each pair separately, subtract the first element from the second and preserve pair order.",
    "json_field": "Follow the specified path one key at a time and return only the value at the final key.",
    "json_count": "Inspect the active boolean on each item. Count only items whose active flag is exactly true. Do not count inactive items or return their identifiers.",
    "json_select": "Filter items by the active boolean and collect their identifiers in source order.",
    "python_range_sum": "Apply Python's exclusive upper range bound, sum the included values and apply the trailing arithmetic.",
    "python_stride": "Write down the elements visited by the slice stride using zero-based positions. Sum only those selected elements.",
    "python_index": "Resolve negative indexing from the end, then apply the arithmetic and modulo in expression order.",
}
CATALOG = {
    key: Recipe(key, REGISTRY[key].family, procedure, "Tasks using the same operation and input contract.",
                "Recalculate on the current fixture. The recipe does not handle a changed operation or schema.")
    for key, procedure in PROCEDURES.items()
}
FORMAT_RECIPES = {
    f"{family}_bare_answer": Recipe(f"{family}_bare_answer", family,
        "Submit only the requested JSON value in the final tool's answer argument. Use the stated scalar or array type.",
        "Tasks requiring strict JSON final answers.", "Formatting cannot correct a wrong underlying value.")
    for family in {recipe.family for recipe in CATALOG.values()}
}
RECIPES = {**CATALOG, **FORMAT_RECIPES}


def extract(task: Task, verified_success: bool, diagnosis: Diagnosis) -> Recipe | None:
    """Choose reviewed procedural text. Free-form candidates never enter this interface."""
    recipe = CATALOG.get(task.template)
    if recipe is None or recipe.family != task.family:
        return None
    if verified_success or diagnosis.hypothesis == "reasoning_or_instruction_following":
        return recipe
    if diagnosis.hypothesis == "incorrect_output_formatting":
        return FORMAT_RECIPES[f"{task.family}_bare_answer"]
    return None


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z][a-z0-9]+", text.lower()))


def relevance(query: str, recipe: Recipe) -> float:
    terms = words(query)
    vocabulary = words(f"{recipe.family} {recipe.description} {recipe.applicability}")
    return len(terms & vocabulary) / len(terms | vocabulary) if terms and vocabulary else 0.0
