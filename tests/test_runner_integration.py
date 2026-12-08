"""Scripted OpenAI transport tests. No inference or live network requests."""

import json

import pytest
from openai import OpenAI
from smolagents import OpenAIModel

from agentforge.budget import Budget
from agentforge.results import score, summarize
from agentforge.runner import execute
from agentforge.tasks import generate
from agentforge.verifiers import reference

try:
    import httpx2 as httpx
except ImportError:
    import httpx


def tool_call(name, **arguments):
    return {"tool_calls": [{"id": name, "type": "function",
                            "function": {"name": name, "arguments": json.dumps(arguments)}}]}


@pytest.fixture
def task():
    return generate("validation", (101,), 1)[0]


def scripted_model(replies, requests, *, usage=True):
    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        item = replies[len(requests) - 1]
        response = {"id": "mock", "object": "chat.completion", "created": 0, "model": "fixture",
                    "choices": [{"index": 0, "message": {"role": "assistant", **item}, "finish_reason": "stop"}]}
        if usage:
            response["usage"] = {"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25}
        return httpx.Response(200, json=response)

    client = OpenAI(base_url="http://localhost/v1", api_key="fixture", max_retries=0,
                    http_client=httpx.Client(transport=httpx.MockTransport(respond)))
    return client, OpenAIModel(model_id="fixture", client=client, retry=False)


def test_stock_loop_and_scorer_isolation(task):
    requests = []
    answer = reference(task)
    client, model = scripted_model([tool_call("read_fixture"), tool_call("final_answer", answer=answer)], requests)
    with client:
        row = score(task, execute(task, model, Budget(), token_source="scripted"))
    assert row["success"] and row["model_calls"] == row["tool_calls"] == 2
    assert row["trace"]["dispatched_tools"] == ["read_fixture", "final_answer"]
    initial_prompt = requests[0]["messages"]
    assert json.dumps(task.fixture.strip()) not in json.dumps(initial_prompt)
    for private in (task.id, task.template, "verifier_sha256"):
        assert private not in json.dumps(requests)
    assert task.fixture.strip() in "\n".join(block["text"] for message in requests[1]["messages"]
                                    for block in message["content"] if block["type"] == "text")
    assert summarize([row])["combined_tokens_per_success"] is None
    assert row["trace"]["requests"][0]["token_source"] == "scripted"


def test_fallback_is_metered_and_not_accepted(task):
    requests = []
    answer = reference(task)
    client, model = scripted_model([tool_call("read_fixture"), {"content": str(answer)}], requests, usage=False)
    with client:
        row = score(task, execute(task, model, Budget(max_actions=1)))
    assert row["objective_correct"] and not row["success"]
    assert row["failure_category"] == "max_steps"
    assert [r["purpose"] for r in row["trace"]["requests"]] == ["action", "fallback"]
    assert row["trace"]["requests"][1]["token_source"] == "unavailable"


def test_fallback_cannot_exceed_model_call_cap(task):
    requests = []
    client, model = scripted_model([tool_call("read_fixture")], requests)
    with client:
        row = execute(task, model, Budget(max_actions=1, max_model_calls=1))
    assert len(requests) == row["model_calls"] == 1
    assert row["failure_category"] == "model_call_budget"


def test_reported_output_overrun_is_preserved(task):
    requests = []
    client, model = scripted_model([tool_call("final_answer", answer=reference(task))], requests)
    with client:
        row = score(task, execute(task, model, Budget(max_output_per_call=2)))
    assert requests[0]["max_tokens"] == 2
    assert row["failure_category"] == "token_budget_overrun"
    assert row["tool_calls"] == 0
    assert row["tokens"]["total_tokens"] == 25


def test_calibrated_hint_is_in_prompt_without_changing_verifier(task):
    from agentforge.strategies import CATALOG

    requests = []
    answer = reference(task)
    recipe = CATALOG[task.template]
    client, model = scripted_model([tool_call("read_fixture"), tool_call("final_answer", answer=answer)], requests)
    with client:
        row = score(task, execute(task, model, Budget(), profile="calibrated",
                                  strategy_hint=recipe.description, token_source="scripted"))
    assert row["success"]
    prompt = json.dumps(requests[0]["messages"])
    assert recipe.description in prompt and "bare JSON integer" in prompt
    assert task.fixture.strip() not in prompt
    assert task.id not in prompt
