"""Small Groq Free CodeAgent smoke, separate from qualification receipts."""

import argparse
import json
from pathlib import Path

from agentforge.budget import Budget
from agentforge.dataset import load
from agentforge.groq_free import pace
from agentforge.providers import ModelProfile
from agentforge.qualification import PILOT_SEAL, sample
from agentforge.results import score
from agentforge.runner import execute
from agentforge.tasks import Task


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    path = parser.parse_args().output
    profile = ModelProfile.resolve("groq", "openai/gpt-oss-20b", None, "groq-catalog-2026-12-07")
    model, key = profile.client(11, allow_external=True)
    _, shards = load(Path("benchmarks/pilot-v1"), PILOT_SEAL, validation_only=True)
    cases = [Task("synthetic-python", "validation", 0, 0, "numeric", "numeric_sum",
                  "Read the list, use Python to add its integers, and return an integer.", "[7, 8]")]
    cases += [task for task in sample(shards["validation"])[:6]
              if task.family in {"csv", "cleaning", "transform"}]
    rows = []
    with path.open("x") as out:
        for task in cases:
            pace(rows)
            attempt = execute(task, model, Budget(), token_source="measured", profile="text-code",
                              output_parameter=profile.output_parameter, secret=key)
            row = score(task, attempt)
            rows.append(row)
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(task.id, task.family, row["success"], row["failure_category"])
            if any(r.get("http_status") in {401, 402, 403, 429} for r in row["trace"]["requests"]):
                break


if __name__ == "__main__":
    main()
