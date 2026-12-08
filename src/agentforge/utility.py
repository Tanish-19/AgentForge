"""Continuous paired utility with empirical partial pooling and a separate accuracy guard."""

from dataclasses import dataclass
from math import atan, comb, cos, exp, isfinite, lgamma, log, pi, sin, sqrt
from statistics import mean

from .reliability import PairedEvidence, estimate

LAMBDA = 0.25
HORIZON = 60
PRIOR_STRENGTH = 2
SHAPE = 3
SCALE = 0.04
MARGIN = 0.05


@dataclass(frozen=True)
class Estimate:
    pairs: int
    seeds: int
    mean: float
    lower: float
    upper: float
    positive_probability: float
    loss_upper: float
    prior_center: float
    promotion: bool
    suppressed: bool


def exact_upper(losses: int, n: int) -> float:
    if n == 0 or losses == n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(42):
        mid = (lo + hi) / 2
        cdf = sum(comb(n, k) * mid**k * (1-mid)**(n-k) for k in range(losses+1))
        if cdf > .05:
            lo = mid
        else:
            hi = mid
    return hi


def student_cdf(t: float, df: int) -> float:
    """Integral of integer-degrees Student-t via a cosine-power recurrence."""
    angle = atan(t / sqrt(df))
    base = angle if df % 2 else sin(angle)
    for k in range(2 if df % 2 else 3, df, 2):
        base = (sin(angle) * cos(angle)**(k - 1) + (k - 1) * base) / k
    normalizer = exp(lgamma((df + 1) / 2) - lgamma(df / 2)) / sqrt(pi)
    return max(0.0, min(1.0, .5 + normalizer * base))


def student_quantile(p: float, df: int) -> float:
    lo, hi = -100.0, 100.0
    for _ in range(45):
        mid = (lo + hi) / 2
        if student_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def value(row: PairedEvidence, weight: float, overhead: float | None) -> float | None:
    if overhead is None or row.treatment_tokens <= 0 or row.plain_tokens <= 0:
        return None
    return int(row.treatment) - int(row.plain) - weight * log((row.treatment_tokens + overhead) / row.plain_tokens)


def utility(rows: list[PairedEvidence], stratum: tuple[str, str, str], *, weight: float = LAMBDA,
            overhead: float | None = 0.0, pooling: bool = True) -> Estimate:
    if not isfinite(weight) or weight < 0 or overhead is not None and (not isfinite(overhead) or overhead < 0):
        raise ValueError("Utility costs must be finite and non-negative")
    strategy, family, recipient = stratum
    seen: dict[tuple[str, str], PairedEvidence] = {}
    for row in rows:
        key = row.recipient, row.task
        if key in seen and seen[key] != row:
            raise ValueError("Conflicting paired utility observations")
        seen[key] = row
    siblings = {}
    observed = []
    target = []
    for row in seen.values():
        if row.recipient != recipient or (outcome := value(row, weight, overhead)) is None:
            continue
        k = row.strategy, row.family
        if k == (strategy, family):
            target.append(row)
            observed.append(outcome)
        else:
            siblings.setdefault(k, []).append(outcome)
    related = [mean(v) for (_, f), v in siblings.items() if f == family]
    prior = .5 * mean(related or [mean(v) for v in siblings.values()] or [0.0]) if pooling else 0.0
    n = len(observed)
    average = mean(observed) if observed else prior
    strength = PRIOR_STRENGTH + n
    center = (PRIOR_STRENGTH * prior + n * average) / strength
    shape = SHAPE + n / 2
    scale = SCALE + sum((x-average)**2 for x in observed)/2 + PRIOR_STRENGTH*n*(average-prior)**2/(2*strength)
    sem = sqrt(scale / (shape * strength))
    df = int(2 * shape)
    q = student_quantile(.975, df) * sem
    positive = 1 - student_cdf(-center / sem, df)
    seeds = len({row.seed for row in target})
    loss = exact_upper(sum(row.plain and not row.treatment for row in target), n)
    supported = n >= 6 and seeds >= 3
    harm = all(estimate(target, arm).harmful for arm in ("plain", "shuffled_irrelevant"))
    suppressed = supported and (harm or positive <= .05)
    return Estimate(n, seeds, center, center-q, center+q, positive, loss, prior,
                    supported and positive >= .90 and loss < MARGIN and not suppressed, suppressed)
