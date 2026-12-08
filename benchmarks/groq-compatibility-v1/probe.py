"""Free-plan Groq compatibility probes. Never emits raw messages or failed generations."""

import argparse
import json
import re
from pathlib import Path
from time import monotonic

from agentforge.providers import ModelProfile

HERE = Path(__file__).resolve().parent
QUOTA = ("x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-limit-tokens",
         "x-ratelimit-remaining-tokens", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens", "retry-after")


def quota(headers):
    return {name: value for name in QUOTA if (value := headers.get(name))
            and re.fullmatch(r"[0-9.hms]{1,35}", value)}


def failed_shape(error):
    body = getattr(error, "body", None)
    details = body.get("error", body) if isinstance(body, dict) else {}
    details = details if isinstance(details, dict) else {}
    text = str(details.get("message", "")).lower()
    failed = details.get("failed_generation")
    code = details.get("code")
    shapes = []
    if isinstance(failed, str):
        for match in re.finditer(r'"answer"\s*:', failed):
            try:
                value, _ = json.JSONDecoder().raw_decode(failed[match.end():].lstrip())
            except (ValueError, RecursionError):
                continue
            shapes.append(type(value).__name__)
    return {"provider_code": code if code in {"tool_use_failed", "invalid_request_error", "rate_limit_exceeded"} else None,
            "failed_generation_present": isinstance(failed, str), "failed_answer_types": shapes[:8],
            "failed_generation_mentions_final_answer": isinstance(failed, str) and "final_answer" in failed,
            "schema_signal": "schema" in text, "parsing_signal": "pars" in text,
            "tool_choice_signal": "tool choice" in text}


def function(name, field, schema):
    properties = {field: schema}
    return [{"type": "function", "function": {"name": name, "description": "Return the requested value.",
            "parameters": {"type": "object", "properties": properties, "required": list(properties)}}}]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "provider-probes.jsonl")
    path = parser.parse_args().output
    if path.exists():
        raise SystemExit("Probe receipts already exist")
    model_id = "openai/gpt-oss-20b"
    profile = ModelProfile.resolve("groq", model_id, None, "groq-catalog-2026-12-07")
    wrapper, _ = profile.client(11, allow_external=True)
    client = wrapper.client
    structured = {"type": "json_schema", "json_schema": {"name": "smoke", "strict": True, "schema": {
        "type": "object", "properties": {"value": {"type": "integer"}},
        "required": ["value"], "additionalProperties": False}}}
    cases = [
        ("plain_text", "Reply with only the word ready.", {}, lambda msg: msg.content.strip().lower() == "ready"),
        ("structured_output", "Return an object whose value is the integer 5.",
         {"response_format": structured}, lambda msg: json.loads(msg.content) == {"value": 5}),
        ("simple_native_call", 'Call echo with value "ready".',
         {"tools": function("echo", "value", {"type": "string"}), "tool_choice": "required"},
         lambda msg: json.loads(msg.tool_calls[0].function.arguments) == {"value": "ready"}),
        ("native_schema_conflict", "Call final_answer with answer as the JSON integer 5, never a string.",
         {"tools": function("final_answer", "answer", {"type": "string"}), "tool_choice": "required"},
         lambda msg: json.loads(msg.tool_calls[0].function.arguments) == {"answer": 5}),
        ("native_matching_final", "Call final_answer with answer as the JSON integer 5.",
         {"tools": function("final_answer", "answer", {"type": "integer"}), "tool_choice": "required"},
         lambda msg: json.loads(msg.tool_calls[0].function.arguments) == {"answer": 5}),
    ]
    with path.open("x") as out:
        for label, prompt, options, check in cases:
            started = monotonic()
            row = {"probe": label, "model": model_id, "request": {"message_roles": ["user"],
                   "tools": options.get("tools"), "tool_choice": options.get("tool_choice"),
                   "response_format": options.get("response_format"), "reasoning_effort": "low",
                   "max_completion_tokens": 256, "seed": 11, "service_tier": "on_demand"}}
            try:
                response = client.chat.completions.with_raw_response.create(
                    model=model_id, messages=[{"role": "user", "content": prompt}], seed=11, temperature=0,
                    reasoning_effort="low", max_completion_tokens=256, extra_body={"service_tier": "on_demand"},
                    timeout=20, **options)
                completion = response.parse()
                row.update(status=200, quota=quota(response.headers),
                           finish_reason=completion.choices[0].finish_reason,
                           input_tokens=getattr(completion.usage, "prompt_tokens", None),
                           output_tokens=getattr(completion.usage, "completion_tokens", None))
                try:
                    row["passed"] = check(completion.choices[0].message)
                except (ValueError, IndexError, TypeError, AttributeError):
                    row["passed"] = False
            except Exception as error:
                response = getattr(error, "response", None)
                row.update(status=getattr(error, "status_code", None), passed=False,
                           quota=quota(response.headers) if response is not None else {},
                           input_tokens=None, output_tokens=None, **failed_shape(error))
            row["latency_seconds"] = monotonic() - started
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(label, row["status"], row["passed"])
            if row["status"] in {401, 402, 403, 429}:
                break


if __name__ == "__main__":
    main()
