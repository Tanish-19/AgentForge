"""Paired Beta-Bernoulli estimates and persistent, source-scoped evidence."""

from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import asdict, dataclass
from math import exp, fsum, lgamma, log, log1p
from pathlib import Path
import json
import sqlite3

from .diagnostics import BUDGET_FAILURES, INFRA_FAILURES
from .tasks import digest, json_text

COMPARATORS = ("plain", "shuffled_irrelevant")
THRESHOLD = 0.95


@dataclass(frozen=True)
class PairedEvidence:
    task: str
    seed: int
    strategy: str
    family: str
    recipient: str
    treatment: bool
    plain: bool
    control: bool
    treatment_tokens: int
    plain_tokens: int
    control_tokens: int

    def __post_init__(self):
        if (not all(isinstance(s, str) and s for s in (self.task, self.strategy, self.family, self.recipient))
                or type(self.seed) is not int):
            raise ValueError("Evidence requires distinct task provenance and a complete stratum")
        if any(type(v) is not bool for v in (self.treatment, self.plain, self.control)):
            raise ValueError("Paired outcomes must be verified Booleans")
        if any(type(v) is not int or v < 0 for v in
               (self.treatment_tokens, self.plain_tokens, self.control_tokens)):
            raise ValueError("Paired costs require complete non-negative measured usage")


def beta_cdf(x: float, a: int, b: int) -> float:
    """Evaluate an integer-shape Beta CDF using the binomial upper tail."""
    if x <= 0 or x >= 1:
        return float(x >= 1)
    n = a + b - 1
    base = lgamma(n + 1)
    lx, ly = log(x), log1p(-x)
    return min(1.0, fsum(exp(base - lgamma(k + 1) - lgamma(n - k + 1) + k * lx + (n - k) * ly)
                        for k in range(a, n + 1)))


def quantile(p: float, a: int, b: int) -> float:
    lower, upper = 0.0, 1.0
    for _ in range(40):
        midpoint = (lower + upper) / 2
        if beta_cdf(midpoint, a, b) < p:
            lower = midpoint
        else:
            upper = midpoint
    return (lower + upper) / 2


@dataclass(frozen=True)
class Estimate:
    pairs: int
    seeds: int
    gains: int
    losses: int
    both_success: int
    both_fail: int
    posterior_mean: float
    credible_interval_95: tuple[float, float]
    probability_harm: float

    @property
    def supported(self) -> bool:
        return self.pairs >= 6 and self.seeds >= 3 and self.gains + self.losses >= 4

    @property
    def harmful(self) -> bool:
        return self.supported and self.probability_harm >= THRESHOLD

    @property
    def conservative_lift(self) -> float:
        if not self.supported:
            return 0.0
        lower = self.credible_interval_95[0]
        return ((self.gains + self.losses) / self.pairs) * (2 * lower - 1)


def estimate(rows: list[PairedEvidence], comparator: str) -> Estimate:
    if comparator not in COMPARATORS:
        raise ValueError("Unknown paired comparator")
    if len({(row.strategy, row.family, row.recipient) for row in rows}) > 1:
        raise ValueError("A posterior requires one strategy, family and recipient")
    unique = {row.task: row for row in rows}
    if any(unique[row.task] != row for row in rows):
        raise ValueError("Conflicting observations for a single fixture")
    rows = list(unique.values())
    other = "plain" if comparator == "plain" else "control"
    outcomes = Counter((row.treatment, getattr(row, other)) for row in rows)
    gains, losses = outcomes[True, False], outcomes[False, True]
    a, b = 1 + gains, 1 + losses
    return Estimate(len(rows), len({row.seed for row in rows}), gains, losses,
                    outcomes[True, True], outcomes[False, False], a / (a + b),
                    (quantile(0.025, a, b), quantile(0.975, a, b)), beta_cdf(0.5, a, b))


def eligible_blocks(rows: list[dict], *, recipient: str, token_source: str) -> list[PairedEvidence]:
    """Project complete matched observations. Keep incomplete or failed blocks in their original receipts."""
    if token_source not in {"measured", "scripted"}:
        raise ValueError("Unexpected observation source")
    groups = defaultdict(dict)
    for row in rows:
        group = groups[row["task_id"]]
        arm = row["arm"]
        if arm in group or arm not in {"similarity", *COMPARATORS}:
            raise ValueError("Unexpected or repeated exposure arm")
        group[arm] = row
    evidence = []
    for task_id, arms in groups.items():
        if set(arms) != {"similarity", *COMPARATORS}:
            continue
        treatment, plain, control = (arms[arm] for arm in ("similarity", *COMPARATORS))
        block = (treatment, plain, control)
        for attr in ("family", "dataset_seed", "model_seed", "template"):
            if len({row[attr] for row in block}) != 1:
                raise ValueError("Matched arms disagree on fixture provenance")
        if (treatment["supply_status"] != "response_observed" or control["supply_status"] != "response_observed"
                or plain["supply_status"] != "absent" or plain["strategy_id"] is not None
                or not treatment["strategy_id"] or not control["strategy_id"]
                or treatment["strategy_id"] == control["strategy_id"]
                or treatment["applicable_for_task"] is not True or control["applicable_for_task"] is not False
                or any(row["failure_category"] in BUDGET_FAILURES | INFRA_FAILURES
                       or set(row["token_sources"]) != {token_source}
                       or row["token_sources"][token_source] <= 0
                       or row["measured_tokens"] is None for row in block)):
            continue
        evidence.append(PairedEvidence(task_id, treatment["dataset_seed"], treatment["strategy_id"],
                                       treatment["family"], recipient,
                                       *(row["verified_success"] for row in block),
                                       *(row["measured_tokens"] for row in block)))
    return evidence


class ReliabilityStore:
    """Keep one source type and one frozen cohort per database."""

    def __init__(self, path: Path, *, scope: str, cohort: str, read_only: bool = False):
        if scope not in {"synthetic", "live"} or not cohort:
            raise ValueError("Specify an evidence source and cohort")
        self.scope, self.cohort = scope, cohort
        uri = path.resolve().as_uri() + ("?mode=ro" if read_only else "?mode=rwc")
        self.db = sqlite3.connect(uri, uri=True, isolation_level=None)
        try:
            self.db.execute("BEGIN" if read_only else "BEGIN IMMEDIATE")
            tables = {row[0] for row in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not tables and not read_only:
                self.db.execute("CREATE TABLE reliability_metadata (scope TEXT, cohort TEXT, version INTEGER)")
                self.db.execute("INSERT INTO reliability_metadata VALUES (?,?,1)", (scope, cohort))
                self.db.execute("""CREATE TABLE paired_evidence (
                    recipient TEXT, task TEXT, strategy TEXT, family TEXT, evidence TEXT NOT NULL,
                    PRIMARY KEY(recipient, task))""")
                self.db.execute("""CREATE TABLE suppression_event (
                    id INTEGER PRIMARY KEY, recipient TEXT, strategy TEXT, family TEXT,
                    suppressed INTEGER, details TEXT NOT NULL)""")
                self.db.execute("CREATE INDEX stratum ON paired_evidence(recipient,family,strategy)")
            elif (tables != {"reliability_metadata", "paired_evidence", "suppression_event"}
                  or self.db.execute("SELECT * FROM reliability_metadata").fetchall() != [(scope, cohort, 1)]):
                raise ValueError("Evidence database source, cohort or schema differs")
            if not read_only:
                self.db.commit()
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.db.close()

    def rows(self, strategy: str, family: str, recipient: str) -> list[PairedEvidence]:
        found = self.db.execute(
            "SELECT evidence FROM paired_evidence WHERE strategy=? AND family=? AND recipient=? ORDER BY task",
            (strategy, family, recipient))
        return [PairedEvidence(**json.loads(row[0])) for row in found]

    def fingerprint(self) -> str:
        evidence = [row[0] for row in self.db.execute(
            "SELECT evidence FROM paired_evidence ORDER BY recipient,task")]
        return digest(json_text([self.scope, self.cohort, evidence]).encode())

    def contains_recipient_task(self, recipient: str, task: str) -> bool:
        return self.db.execute("SELECT 1 FROM paired_evidence WHERE recipient=? AND task=?",
                               (recipient, task)).fetchone() is not None

    def suppression_history(self, strategy: str, family: str, recipient: str) -> list[dict]:
        events = self.db.execute("""SELECT id,suppressed,details FROM suppression_event
            WHERE strategy=? AND family=? AND recipient=? ORDER BY id""", (strategy, family, recipient))
        return [{"event": event, "suppressed": bool(suppressed), "comparisons": json.loads(details)}
                for event, suppressed, details in events]

    def add_synthetic(self, rows: list[PairedEvidence]) -> None:
        if self.scope != "synthetic":
            raise ValueError("Synthetic evidence requires a separate synthetic database")
        self._add(rows)

    def _add(self, rows: list[PairedEvidence]) -> None:
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            changed = set()
            for row in rows:
                encoded = json_text(asdict(row))
                existing = self.db.execute("SELECT evidence FROM paired_evidence WHERE recipient=? AND task=?",
                                           (row.recipient, row.task)).fetchone()
                if existing:
                    if existing[0] != encoded:
                        raise ValueError("Conflicting evidence for an existing fixture and recipient")
                    continue
                self.db.execute("INSERT INTO paired_evidence VALUES (?,?,?,?,?)",
                                (row.recipient, row.task, row.strategy, row.family, encoded))
                changed.add((row.strategy, row.family, row.recipient))
            for stratum in sorted(changed):
                history = self.rows(*stratum)
                estimates = [estimate(history, comparator) for comparator in COMPARATORS]
                suppressed = int(all(item.harmful for item in estimates))
                old = self.db.execute("""SELECT suppressed FROM suppression_event
                    WHERE strategy=? AND family=? AND recipient=? ORDER BY id DESC LIMIT 1""", stratum).fetchone()
                if suppressed != (old[0] if old else 0):
                    details = dict(zip(COMPARATORS, map(asdict, estimates)))
                    self.db.execute("INSERT INTO suppression_event(strategy,family,recipient,suppressed,details) VALUES (?,?,?,?,?)",
                                    (*stratum, suppressed, json_text(details)))

    def import_live(self, exposure: Path, qualification: Path, validation: list) -> int:
        """Import the existing collector's paired receipts after verifying qualification and cohort."""
        from .budget import Budget
        from .dataset import source_digest
        from .exposure import ARMS, DESIGN
        from .memory import strategy_identity
        from .qualification import sample, verify_run
        from .results import score, token_totals
        from .strategies import RECIPES

        if self.scope != "live":
            raise ValueError("Live evidence requires a separate live database")
        uri = (exposure / "exposures.sqlite").resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as source:
            source.execute("BEGIN")
            records = source.execute("SELECT id,manifest FROM experiment").fetchall()
            if len(records) != 1:
                raise ValueError("Expected a single exposure experiment")
            experiment_id, payload = records[0]
            study = json.loads(payload)
            model, plan = study["model"], study["plan"]
            if (study["run_kind"] != "live" or study["experiment_id"] != experiment_id
                    or study["collector_sha256"] != source_digest("exposure.py")
                    or plan["design"] != DESIGN or plan["snapshot_sha256"] != self.cohort
                    or study["budget"] != asdict(Budget()) or study["model_seed"] != 11):
                raise ValueError("Exposure source, implementation or study design differs")
            recipient = {k: model[k] for k in ("provider", "model", "model_metadata", "send_seed",
                                                "output_limit_parameter", "execution_profile")}
            metadata = model["model_metadata"]
            identity = strategy_identity(model["provider"], model["model"],
                                         metadata.get("digest") or metadata.get("revision"), model["execution_profile"])
            if (identity != plan["recipient_identity"] or study["execution_profile"] != model["execution_profile"]
                    or study["output_limit_parameter"] != model["output_limit_parameter"]
                    or model["qualification_receipt_sha256"] != digest((qualification / "run.json").read_bytes())
                    or model["qualification_trials_sha256"] != digest((qualification / "trials.jsonl").read_bytes())):
                raise ValueError("Exposure does not match its recipient qualification")
            verify_run(qualification, validation, recipient=recipient, model_seed=11, budget=Budget())
            qualification_tasks = {task.id: task for task in sample(validation)}
            for line in (qualification / "trials.jsonl").read_text().splitlines():
                trial = json.loads(line)
                if score(qualification_tasks[trial["task_id"]], trial)["success"] != trial["success"]:
                    raise ValueError("Qualification outcomes disagree with the objective scorer")
            qualification_ids = qualification_tasks.keys()
            fixtures = {task.id: task for task in validation if task.split == "validation" and task.id not in qualification_ids}
            blocks = {block["task_id"]: block for block in plan["blocks"]}
            if len(blocks) != len(plan["blocks"]) or not set(blocks) <= fixtures.keys():
                raise ValueError("Exposure plan contains duplicate or ineligible fixtures")
            rows = []
            for task_id, arm, recipient_id, payload, trace in source.execute("""
                SELECT o.task_id,o.arm,o.recipient_identity,o.evidence,a.requests
                FROM observation o LEFT JOIN arm_checkpoint a ON o.task_id=a.task_id AND o.arm=a.arm
                WHERE o.experiment_id=?""", (experiment_id,)):
                row = json.loads(payload)
                task, block = fixtures.get(task_id), blocks.get(task_id)
                if task is None or block is None or arm not in ARMS:
                    raise ValueError("Unexpected exposure observation")
                key = block["strategies"][arm]
                expected_recipe = RECIPES[key].id if key is not None else None
                if (row["task_id"] != task_id or row["arm"] != arm or identity != recipient_id
                        or row["dataset_seed"] != task.seed or row["model_seed"] != 11
                        or row["family"] != task.family or row["template"] != task.template
                        or row["strategy_id"] != expected_recipe
                        or row["order_position"] != block["order"].index(arm)):
                    raise ValueError("Exposure observation diverges from its plan")
                requests = json.loads(trace) if trace is not None else []
                if set(row["token_sources"]) == {"measured"}:
                    totals = token_totals([{"trace": {"requests": requests}}])
                    if (totals["total_tokens"] != row["measured_tokens"]
                            or totals["requests_by_token_source"] != row["token_sources"]):
                        raise ValueError("Exposure usage does not match request receipts")
                rows.append(row)
        eligible = eligible_blocks(rows, recipient=identity, token_source="measured")
        self._add(eligible)
        return len(eligible)
