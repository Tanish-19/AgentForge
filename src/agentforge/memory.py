"""SQLite strategy memory, storing only typed and bounded execution evidence."""

from contextlib import contextmanager
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
import re
import sqlite3

from .diagnostics import ACTION_ERRORS, BUDGET_FAILURES, INFRA_FAILURES, diagnose
from .strategies import EXTRACTOR, RECIPES, Recipe, extract, words
from .tasks import Task, digest, json_text

SCHEMA_VERSION = 1
TOOLS = {"read_fixture", "final_answer", "python_interpreter", "<unknown>"}
ERROR_TYPES = set(ACTION_ERRORS)
SPLIT_BY_SCOPE = {"research": "learning", "demo": "validation"}
SQL = (
    "CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    """CREATE TABLE strategy (
        id TEXT PRIMARY KEY, recipe_key TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL,
        extractor TEXT NOT NULL, description TEXT NOT NULL, family TEXT NOT NULL,
        applicability TEXT NOT NULL, limitations TEXT NOT NULL
    )""",
    """CREATE TABLE execution (
        id TEXT PRIMARY KEY, task_id TEXT NOT NULL, split TEXT NOT NULL,
        model TEXT NOT NULL, created_at TEXT NOT NULL, success INTEGER NOT NULL,
        trajectory TEXT NOT NULL, input_tokens INTEGER, output_tokens INTEGER,
        elapsed_ms INTEGER NOT NULL, model_calls INTEGER NOT NULL, tool_calls INTEGER NOT NULL,
        provider_retries INTEGER NOT NULL, corrective_retries INTEGER NOT NULL
    )""",
    """CREATE TABLE evidence (
        strategy_id TEXT NOT NULL REFERENCES strategy(id),
        execution_id TEXT NOT NULL REFERENCES execution(id),
        role TEXT NOT NULL CHECK(role IN ('source', 'exposure')),
        PRIMARY KEY (strategy_id, execution_id)
    )""",
    "CREATE INDEX evidence_by_execution ON evidence(execution_id)",
)
STATS = """
    SELECT s.*, COUNT(CASE WHEN x.success = 1 THEN 1 END) AS historical_successes,
           COUNT(CASE WHEN x.success = 0 THEN 1 END) AS historical_failures,
           COUNT(CASE WHEN e.role = 'exposure' THEN 1 END) AS usage_count,
           COUNT(x.input_tokens) AS measured_cost_count, SUM(x.input_tokens) AS input_tokens,
           SUM(x.output_tokens) AS output_tokens,
           CASE WHEN MAX(e.role = 'source' AND x.success = 1) THEN 'candidate'
                ELSE 'hypothesis' END AS verification_status
    FROM strategy s JOIN evidence e ON e.strategy_id = s.id
    JOIN execution x ON x.id = e.execution_id
"""


def model_identity(provider: str, model: str, revision: str | None) -> str:
    if provider == "ollama" and model in {"qwen3:0.6b", "qwen3:1.7b", "qwen3:4b"} and revision and re.fullmatch(r"[a-f0-9]{64}", revision):
        return f"{model}@{revision}"
    return "model-sha256:" + digest(json_text([provider, model, revision]).encode())


def strategy_identity(provider: str, model: str, revision: str | None, profile: str) -> str:
    if profile == "text-code":
        return "model-sha256:" + digest(json_text([provider, model, revision, profile]).encode())
    return model_identity(provider, model, revision)


def _count(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 1_000_000_000:
        raise ValueError("Invalid trajectory count")
    return value


def _capsule(row: dict) -> tuple[str, int | None, int | None]:
    diagnosis = diagnose(row)
    trace = row["trace"]
    events = []
    total_input = total_output = 0
    complete = True
    for request in trace["requests"]:
        measured = request.get("token_source") == "measured"
        if measured:
            total_input += _count(request["input_tokens"])
            total_output += _count(request["output_tokens"])
        complete &= measured
    for event in trace["actions"]:
        events.append({
            "step": _count(event["step"]),
            "tools": [name if name in TOOLS else "<unknown>" for name in event.get("tool_proposals", [])],
            "error": event.get("error_type") if event.get("error_type") in ERROR_TYPES else
                     "OtherError" if event.get("error_type") else None,
            "accepted": event.get("accepted_final") is True,
        })
    category = row.get("failure_category")
    safe_categories = BUDGET_FAILURES | INFRA_FAILURES | {
        "incorrect_answer", "invalid_model_action", "invalid_tool_arguments", "tool_execution_error",
        "data_quality", "code_error", "verifier_error",
    }
    data = {
        "actions": events, "observations": diagnosis.observations, "hypothesis": diagnosis.hypothesis,
        "category": category if category in safe_categories else "other" if category else None,
        "tools": [name if name in TOOLS else "<unknown>" for name in trace["dispatched_tools"]],
        "requests": ["action" if request.get("purpose") == "action" else "fallback" for request in trace["requests"]],
        "error_followup_steps": _count(row["error_followup_steps"]),
    }
    capsule = json_text(data)
    if len(capsule) > 32_768:
        raise ValueError("Trajectory exceeds evidence size limit")
    return capsule, total_input if complete else None, total_output if complete else None


class StrategyStore:
    def __init__(self, path: Path, *, scope: str | None = None):
        if scope is not None and scope not in SPLIT_BY_SCOPE:
            raise ValueError("Unknown memory scope")
        if scope is None and not path.is_file():
            raise ValueError("Strategy database does not exist")
        database = path if scope is not None else f"{path.resolve().as_uri()}?mode=ro"
        self.db = sqlite3.connect(database, uri=scope is None, timeout=5, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys = ON")
            with self.transaction() if scope is not None else nullcontext():
                version = self.db.execute("PRAGMA user_version").fetchone()[0]
                if version == 0 and scope:
                    for statement in SQL:
                        self.db.execute(statement)
                    self.db.execute("INSERT INTO metadata VALUES ('scope', ?)", (scope,))
                    self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                elif version != SCHEMA_VERSION:
                    raise ValueError(f"Unsupported strategy database schema {version}")
                self.scope = self.db.execute("SELECT value FROM metadata WHERE key = 'scope'").fetchone()[0]
                if self.scope not in SPLIT_BY_SCOPE or (scope and self.scope != scope):
                    raise ValueError("Strategy database scope mismatch")
            if scope is not None:
                self.db.execute("PRAGMA journal_mode = WAL")
        except BaseException:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.db.close()

    @contextmanager
    def transaction(self, *, write: bool = True):
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def record(self, task: Task, row: dict, *, model: str, applied: Recipe | None = None,
               learn: bool = True) -> str | None:
        if task.split != SPLIT_BY_SCOPE[self.scope]:
            raise ValueError("Task split is outside the memory write scope")
        execution_id = row["execution_id"]
        if (not re.fullmatch(r"[a-f0-9]{32}", execution_id) or not re.fullmatch(r"[a-f0-9]{24}", task.id)
                or task.id != row["task_id"]):
            raise ValueError("Invalid execution provenance")
        if not re.fullmatch(r"(?:qwen3:(?:0\.6b|1\.7b|4b)@|model-sha256:)[a-f0-9]{64}", model):
            raise ValueError("Invalid source model identity")
        result = row["success"]
        if type(result) is not bool:
            raise ValueError("Expected a verified outcome")
        recipe = applied or (extract(task, result, diagnose(row)) if learn else None)
        if recipe is not None and (RECIPES.get(recipe.key) != recipe or recipe.family != task.family):
            raise ValueError("Unreviewed or out-of-scope strategy")
        now = datetime.now(UTC).isoformat()
        capsule, incoming, outgoing = _capsule(row)
        values = (execution_id, task.id, task.split, model, now, int(result), capsule, incoming, outgoing,
                  _count(round(row["elapsed_seconds"] * 1000)), _count(row["model_calls"]),
                  _count(row["tool_calls"]), _count(row["provider_retries"]), _count(row["corrective_retries"]))
        with self.transaction():
            existing = self.db.execute("SELECT * FROM execution WHERE id=?", (execution_id,)).fetchone()
            if existing and tuple(existing)[:4] + tuple(existing)[5:] != values[:4] + values[5:]:
                raise ValueError("Execution ID already has different evidence")
            if not existing:
                self.db.execute("INSERT INTO execution VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", values)
            if recipe and applied is None:
                self.db.execute("INSERT INTO strategy VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
                                (recipe.id, recipe.key, now, EXTRACTOR, recipe.description, recipe.family,
                                 recipe.applicability, recipe.limitations))
            if recipe:
                role = "exposure" if applied else "source"
                link = self.db.execute(
                    "SELECT strategy_id, role FROM evidence WHERE execution_id=?", (execution_id,)
                ).fetchone()
                if link and tuple(link) != (recipe.id, role):
                    raise ValueError("Execution already linked to different strategy evidence")
                self.db.execute("INSERT INTO evidence VALUES (?,?,?) ON CONFLICT DO NOTHING",
                                (recipe.id, execution_id, role))
        return recipe.id if recipe else None

    def inspect(self) -> list[dict]:
        entries = [dict(row) for row in self.db.execute(STATS + " GROUP BY s.id ORDER BY s.id")]
        for entry in entries:
            entry["evidence"] = [dict(row) for row in self.db.execute(
                "SELECT x.*, e.role FROM execution x JOIN evidence e ON e.execution_id=x.id "
                "WHERE e.strategy_id=? ORDER BY x.created_at,x.id", (entry["id"],)
            )]
            sources = [event for event in entry["evidence"] if event["role"] == "source"]
            entry["source_model"] = sources[0]["model"]
            entry["source_execution_id"] = sources[0]["id"]
        return entries

    def export(self) -> dict:
        with self.transaction(write=False):
            return {"schema_version": SCHEMA_VERSION, "scope": self.scope, "strategies": self.inspect(),
                    "executions": [dict(row) for row in self.db.execute("SELECT * FROM execution ORDER BY created_at,id")]}

    def search(self, query: str, *, family: str | None = None, model: str | None = None,
               excluded_task: str | None = None, template: str | None = None) -> list[Recipe]:
        terms = words(query)
        matches = self.db.execute(
            """SELECT DISTINCT s.recipe_key FROM strategy s JOIN evidence e ON e.strategy_id=s.id
               JOIN execution x ON x.id=e.execution_id
               WHERE e.role='source' AND x.success=1 AND (? IS NULL OR s.family=?)
               AND (? IS NULL OR x.model=?) AND (? IS NULL OR x.task_id<>?)""",
            (family, family, model, model, excluded_task, excluded_task),
        )
        ranked = []
        for row in matches:
            recipe = RECIPES.get(row[0])
            if recipe is None or (template is not None and recipe.key not in {template, f"{family}_bare_answer"}):
                continue
            vocabulary = words(f"{recipe.family} {recipe.description} {recipe.applicability}")
            overlap = terms & vocabulary
            if overlap:
                ranked.append((len(overlap) / len(terms | vocabulary), recipe))
        return [recipe for _, recipe in sorted(ranked, key=lambda item: (-item[0], item[1].id))]
