"""Save and verify reproducible, immutable-by-default dataset releases."""

import json
from dataclasses import asdict
from pathlib import Path

from .tasks import ASSIGNMENTS, BANDS, SPLITS, SUITE, Task, digest, generate, json_text


def source_digest(module: str) -> str:
    return digest(Path(__file__).with_name(module).read_bytes())


def freeze(path: Path, seeds: tuple[int, ...], per_template: int) -> str:
    shards = {split: generate(split, seeds, per_template) for split in SPLITS}
    check_shards(shards)
    path.mkdir(parents=True, exist_ok=False)
    manifest = {
        "suite": SUITE,
        "seeds": list(seeds),
        "per_template_per_seed": per_template,
        "generator_sha256": source_digest("tasks.py"),
        "verifier_sha256": source_digest("verifiers.py"),
        "splits": {},
    }
    for split, tasks in shards.items():
        content = "".join(json_text(asdict(task)) + "\n" for task in tasks).encode()
        (path / f"{split}.jsonl").write_bytes(content)
        manifest["splits"][split] = {
            "count": len(tasks),
            "sha256": digest(content),
            "templates": list(ASSIGNMENTS[split]),
            "parameter_band": list(BANDS[split]),
        }
    manifest_bytes = (json_text(manifest) + "\n").encode()
    (path / "manifest.json").write_bytes(manifest_bytes)
    seal = digest(manifest_bytes)
    (path / "FROZEN.sha256").write_text(seal + "\n", encoding="ascii")
    return seal


def check_shards(shards: dict[str, list[Task]]) -> None:
    fixtures: dict[str, str] = {}
    ids: set[str] = set()
    for split, tasks in shards.items():
        for task in tasks:
            if task.split != split or task.template not in ASSIGNMENTS[split]:
                raise ValueError(f"Invalid split or template for task {task.id}")
            if task.id in ids:
                raise ValueError(f"Duplicate task ID {task.id}")
            ids.add(task.id)
            previous = fixtures.setdefault(task.fixture, split)
            if previous != split:
                raise ValueError(f"Fixture shared by {previous} and {split}")


def load(path: Path, expected_seal: str | None = None, *, validation_only: bool = False) -> tuple[str, dict[str, list[Task]]]:
    manifest_bytes = (path / "manifest.json").read_bytes()
    seal = digest(manifest_bytes)
    if seal != (path / "FROZEN.sha256").read_text(encoding="ascii").strip():
        raise ValueError("Dataset manifest seal mismatch")
    if expected_seal is not None and seal != expected_seal:
        raise ValueError("Dataset does not match the externally supplied manifest hash")
    manifest = json.loads(manifest_bytes)
    if manifest["suite"] != SUITE or set(manifest["splits"]) != set(SPLITS):
        raise ValueError("Unsupported dataset manifest")
    if manifest["verifier_sha256"] != source_digest("verifiers.py"):
        raise ValueError("Verifier source differs from the frozen manifest")
    shards = {}
    for split in ("validation",) if validation_only else SPLITS:
        entry = manifest["splits"][split]
        content = (path / f"{split}.jsonl").read_bytes()
        if digest(content) != entry["sha256"]:
            raise ValueError(f"Dataset shard hash mismatch for {split}")
        tasks = [Task(**json.loads(line)) for line in content.splitlines()]
        if len(tasks) != entry["count"]:
            raise ValueError(f"Dataset task count mismatch for {split}")
        shards[split] = tasks
    check_shards(shards)
    return seal, shards
