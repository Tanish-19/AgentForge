"""Replay only the two known typed-native failures, retaining sanitized wire shapes."""

import argparse
import json
from pathlib import Path
from agentforge.budget import Budget
from agentforge.dataset import load
from agentforge.providers import ModelProfile
from agentforge.qualification import PILOT_SEAL, sample
from agentforge.runner import execute
from probe import failed_shape, quota


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "native-replays.jsonl")
    output = parser.parse_args().output
    _, shards = load(Path("benchmarks/pilot-v1"), PILOT_SEAL, validation_only=True)
    tasks = {task.family: task for task in sample(shards["validation"])[:6]}
    with output.open("x") as out:
        for model_id, family in (("qwen/qwen3.8-27b", "transform"), ("openai/gpt-oss-120b", "cleaning")):
            profile = ModelProfile.resolve("groq", model_id, None, "groq-catalog-2026-12-07")
            model, key = profile.client(11, allow_external=True)
            shapes, failures = [], []
            prepare, generate = model._prepare_completion_kwargs, model.generate

            def keep_shape(*args, **kwargs):
                payload = prepare(*args, **kwargs)
                shapes.append({
                    "message_roles": [message["role"] for message in payload["messages"]],
                    "content_shapes": [type(message.get("content")).__name__ for message in payload["messages"]],
                    "tools": payload.get("tools"),
                    "tool_choice": payload.get("tool_choice"),
                    "reasoning_effort": payload.get("reasoning_effort"),
                    "stop_count": len(payload.get("stop") or []),
                })
                return payload

            def inspect(*args, **kwargs):
                try:
                    return generate(*args, **kwargs)
                except Exception as error:
                    response = getattr(error, "response", None)
                    failures.append({"http_status": getattr(error, "status_code", None), **failed_shape(error),
                                     "quota": quota(response.headers) if response is not None else {}})
                    raise

            model._prepare_completion_kwargs = keep_shape
            model.generate = inspect
            row = execute(tasks[family], model, Budget(max_actions=2, max_model_calls=2), profile="calibrated",
                          output_parameter=profile.output_parameter, secret=key)
            out.write(json.dumps({"model": model_id, "family": family, "wire": shapes, "failures": failures,
                                  "requests": row["trace"]["requests"]}) + "\n")
            out.flush()
            print(model_id, family, [failure["http_status"] for failure in failures])


if __name__ == "__main__":
    main()
