"""Collect only tagged action text and metered observations for four Free-plan probes."""

import argparse
import json
from pathlib import Path
import re

from agentforge.budget import Budget
from agentforge.dataset import load
from agentforge.groq_free import pace
from agentforge.providers import ModelProfile
from agentforge.qualification import PILOT_SEAL, sample
from agentforge.results import score
from agentforge.runner import execute, require_baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--v3", action="store_true", help="Only run the two registered schema-hint diagnostics.")
    args = parser.parse_args()
    require_baseline(Path("smolagents"))
    _, splits = load(Path("benchmarks/pilot-v1"), PILOT_SEAL, validation_only=True)
    tasks = sample(splits["validation"])
    config = ModelProfile.resolve("groq", "qwen/qwen3.8-27b", None, "groq-catalog-2026-12-07")
    paced = []
    with args.output.open("x") as output:
        for profile in (("text-code-v3",) if args.v3 else ("text-code", "text-code-v2")):
            model, key = config.client(11, allow_external=True, profile=profile)
            generate = model.generate
            actions = []

            def inspect(*args, **kwargs):
                message = generate(*args, **kwargs)
                content = message.content if isinstance(message.content, str) else ""
                action = re.search(r"<code>(.*?)(?:</code>|$)", content, re.DOTALL)
                actions.append({"tagged_python": action[1][:4096].replace(key, "[REDACTED]") if action else None,
                                "closed_tag": bool(action and action[0].endswith("</code>")),
                                "content_characters": len(content)})
                return message

            model.generate = inspect
            try:
                for family in ("csv", "json"):
                    task = next(t for t in tasks if t.family == family)
                    actions.clear()
                    pace(paced)
                    row = score(task, execute(task, model, Budget(), profile=profile,
                                              output_parameter=config.output_parameter, secret=key))
                    paced.append(row)
                    row.pop("candidate")
                    row.update(profile=profile, reasoning_effort=config.reasoning_effort(profile),
                               generated_actions=actions)
                    output.write(json.dumps(row) + "\n")
                    output.flush()
                    print(profile, family, row["success"], row["failure_category"], flush=True)
                    if any(q.get("http_status") in {401, 402, 403, 404} for q in row["trace"]["requests"]):
                        return
            finally:
                model.client.close()


if __name__ == "__main__":
    main()
