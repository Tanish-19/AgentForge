"""Crash-safe qualification checkpoints with a single active runner."""

from contextlib import contextmanager
import fcntl
import json
from pathlib import Path
import sqlite3

from .tasks import json_text


class QualificationCheckpoint:
    def __init__(self, path: Path):
        self.path = path
        self.db = sqlite3.connect(path / "checkpoint.sqlite")
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS manifest (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS trials (id TEXT PRIMARY KEY, row TEXT)")
            self.db.execute("PRAGMA user_version = 1")

    def open_run(self, manifest: dict, *, resume: bool) -> dict:
        receipt = self.db.execute("SELECT data FROM manifest WHERE id=1").fetchone()
        if not receipt and not resume:
            with self.db:
                self.db.execute("INSERT INTO manifest VALUES (1,?)", (json_text(manifest),))
            return manifest
        if not receipt or not resume:
            raise ValueError("Expected an existing matching qualification checkpoint for --resume")
        saved = json.loads(receipt[0])
        if {k: v for k,v in saved.items() if k != "run_id"} != {
                k: v for k,v in manifest.items() if k != "run_id"}:
            raise ValueError("Checkpoint settings, task order or implementation differ from this run")
        return saved

    def rows(self) -> dict[str, dict | None]:
        return {task_id: json.loads(row) if row is not None else None
                for task_id, row in self.db.execute("SELECT id,row FROM trials")}

    def begin(self, task_id: str) -> None:
        with self.db:
            self.db.execute("INSERT INTO trials VALUES (?,NULL)", (task_id,))

    def commit(self, task_id: str, outcome: dict) -> None:
        with self.db:
            changed = self.db.execute("UPDATE trials SET row=? WHERE id=? AND row IS NULL",
                                      (json_text(outcome), task_id)).rowcount
            if changed != 1:
                raise ValueError("Task already has an outcome or was never started")

    def publish(self, name: str, content: str) -> None:
        temp = self.path / f".{name}.checkpoint-temp"
        temp.write_text(content, encoding="utf-8")
        temp.replace(self.path / name)


@contextmanager
def open_checkpoint(path: Path):
    with (path / "checkpoint.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another process is running this qualification") from None
        state = QualificationCheckpoint(path)
        try:
            yield state
        finally:
            state.db.close()
