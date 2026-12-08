"""Deterministic selection over the same reviewed candidate pool."""

from dataclasses import dataclass
from math import isfinite
from statistics import mean

from .reliability import COMPARATORS, ReliabilityStore, estimate
from .strategies import Recipe, relevance

MODES = ("plain", "similarity", "reliability", "cost-aware")

@dataclass(frozen=True)
class SelectionPolicy:
    mode: str = "similarity"
    context_limit: int = 256
    token_penalty: float = 0.001
    retrieval_tokens: int = 0
    extraction_tokens: int | None = None
    extraction_horizon: int = 1

    def __post_init__(self):
        if (self.mode not in MODES or not isfinite(self.token_penalty) or self.token_penalty < 0
                or type(self.context_limit) is not int or self.context_limit < 1
                or type(self.retrieval_tokens) is not int or self.retrieval_tokens < 0
                or type(self.extraction_horizon) is not int or self.extraction_horizon < 1
                or (self.extraction_tokens is not None and
                    (type(self.extraction_tokens) is not int or self.extraction_tokens < 0))):
            raise ValueError("Invalid strategy selection policy")


@dataclass(frozen=True)
class Selection:
    recipe: Recipe
    relevance: float
    context_estimate: int
    conservative_lift: float | None
    incremental_token_estimate: float | None
    utility: float


def select(query: str, recipes: list[Recipe], *, family: str, recipient: str,
           policy: SelectionPolicy, store: ReliabilityStore | None = None) -> Selection | None:
    if policy.mode == "plain":
        return None
    weighted = policy.mode in {"reliability", "cost-aware"}
    if weighted and store is None:
        raise ValueError("Weighted selection requires a scoped reliability snapshot")
    ranked = []
    for recipe in recipes:
        if recipe.family != family:
            continue
        similarity = relevance(query, recipe)
        # This UTF-8 byte estimate is conservative for the short ASCII recipe catalog.
        context = (len(("\n\nOptional reusable procedure: " + recipe.description).encode()) + 2) // 3
        if similarity == 0 or context > policy.context_limit:
            continue
        lift, cost, utility = None, None, similarity
        if weighted:
            history = store.rows(recipe.id, family, recipient)
            estimates = [estimate(history, comparator) for comparator in COMPARATORS]
            if any(not item.supported for item in estimates) or all(item.harmful for item in estimates):
                continue
            lift = min(item.conservative_lift for item in estimates)
            utility *= lift
            if policy.mode == "cost-aware":
                if policy.extraction_tokens is None:
                    continue
                observed = mean(row.treatment_tokens - row.plain_tokens for row in history)
                cost = (max(context, observed) + policy.retrieval_tokens
                        + policy.extraction_tokens / policy.extraction_horizon)
                utility -= policy.token_penalty * cost
        if utility > 0:
            ranked.append(Selection(recipe, similarity, context, lift, cost, utility))
    return min(ranked, key=lambda choice: (-choice.utility, choice.recipe.id), default=None)
