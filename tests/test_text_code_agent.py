"""Exercise the restricted stock CodeAgent path without network access."""

import pytest
from smolagents.models import ChatMessage, MessageRole, Model
from smolagents.monitoring import TokenUsage

from agentforge.budget import Budget
from agentforge.guarded_python import check_program
from agentforge.results import score
from agentforge.runner import execute
from agentforge.tasks import generate


class TextModel(Model):
    def __init__(self, replies):
        super().__init__(model_id="scripted-text")
        self.replies = iter(replies)

    def generate(self, messages, **kwargs):
        assert "tools_to_call_from" not in kwargs and "response_format" not in kwargs
        return ChatMessage(role=MessageRole.ASSISTANT, content=next(self.replies),
                           token_usage=TokenUsage(input_tokens=100, output_tokens=20))


def test_code_agent_uses_local_python_and_unchanged_scorer():
    task = generate("validation", (101,), 1)[0]
    model = TextModel(["<code>\nrows = read_fixture()\nfinal_answer(sum(int(row[1]) for row in rows[1:] if row[0] == 'A'))\n</code>"])
    row = score(task, execute(task, model, Budget(), profile="text-code"))
    assert row["success"] and row["model_calls"] == 1
    assert row["trace"]["dispatched_tools"] == ["python_interpreter", "read_fixture", "final_answer"]
    assert row["trace"]["requests"][0]["purpose"] == "code_action"


@pytest.mark.parametrize("code", [
    "import math",
    "reader = read_fixture\nreader()",
    "read_fixture().__class__",
    "final_answer(2 ** 60)",
    "final_answer('foo' * 100000)",
    "print('%999999999s' % 'a')",
    "open('fixture')",
])
def test_local_subset_rejects_unapproved_python(code):
    with pytest.raises(ValueError):
        check_program(code)


def test_bad_code_can_recover_inside_original_budget():
    task = generate("validation", (101,), 1)[1]
    model = TextModel(["<code>\nimport json\n</code>",
                       "<code>\nfinal_answer(list(dict.fromkeys(read_fixture())))\n</code>"])
    row = score(task, execute(task, model, Budget(), profile="text-code"))
    assert row["success"] and row["model_calls"] == 2
    assert row["trace"]["actions"][0]["local_execution_error"] == "restricted_syntax"


def test_interpreter_and_tools_cannot_exceed_original_cap():
    task = generate("validation", (101,), 1)[1]
    model = TextModel(["<code>\nfinal_answer(list(dict.fromkeys(read_fixture())))\n</code>"])
    row = score(task, execute(task, model, Budget(max_tool_calls=2), profile="text-code"))
    assert not row["success"] and row["failure_category"] == "tool_call_budget"
    assert row["tool_calls"] == 2


def test_code_mode_strategy_identity_differs_from_native():
    from agentforge.memory import strategy_identity

    assert strategy_identity("groq", "m", "r", "text-code") != strategy_identity("groq", "m", "r", "calibrated")


def test_text_only_provider_tool_rejection_recovers_without_usage_imputation():
    from types import SimpleNamespace
    from agentforge.groq_free import RETRY_POLICY

    class RejectThenAnswer(TextModel):
        agentforge_retry_policy = RETRY_POLICY

        def __init__(self):
            super().__init__(["<code>\nfinal_answer(list(dict.fromkeys(read_fixture())))\n</code>"])
            self.first = True

        def generate(self, messages, **kwargs):
            if self.first:
                self.first = False
                error = ValueError("Rejected by provider")
                error.status_code = 400
                error.body = {"error": {"code": "tool_use_failed", "failed_generation": "PRIVATE_TRACE"}}
                error.response = SimpleNamespace(headers={})
                raise error
            return super().generate(messages, **kwargs)

    task = generate("validation", (101,), 1)[1]
    row = score(task, execute(task, RejectThenAnswer(), Budget(), profile="text-code"))
    assert row["success"] and row["model_calls"] == 2
    assert row["trace"]["requests"][0]["model_output_rejected"]
    assert row["tokens"]["total_tokens"] is None
    assert "PRIVATE_TRACE" not in str(row)
