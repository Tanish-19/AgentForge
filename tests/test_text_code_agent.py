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


@pytest.mark.parametrize("profile", ["text-code", "text-code-v3"])
def test_all_historical_csv_json_validation_inputs_are_solvable_without_an_llm(profile):
    from pathlib import Path

    from agentforge.dataset import load
    from agentforge.qualification import PILOT_SEAL, sample
    from agentforge.runner import task_prompt

    _, shards = load(Path("benchmarks/pilot-v1"), PILOT_SEAL, validation_only=True)
    cases = [task for task in sample(shards["validation"]) if task.family in {"csv", "json"}]
    procedures = {
        "csv": "rows = read_fixture()\nfinal_answer(sum(int(r[1]) for r in rows[1:] if r[0] == 'A'))",
        "json": "data = read_fixture()\nfinal_answer(sum(1 for item in data['items'] if item['active'] is True))",
    }
    assert len(cases) == 12
    for task in cases:
        model = TextModel([f"<code>\n{procedures[task.family]}\n</code>"])
        row = score(task, execute(task, model, Budget(), profile=profile, token_source="scripted"))
        assert row["success"], (task.id, row["failure_category"])
        assert row["trace"]["dispatched_tools"] == ["python_interpreter", "read_fixture", "final_answer"]
        assert row["model_calls"] == 1
        assert task.fixture.strip() not in task_prompt(task, profile)


def test_v3_shape_disambiguates_header_positions_without_exposing_values():
    from agentforge.runner import task_prompt
    from agentforge.tasks import Task

    csv = Task("one", "validation", 1, 0, "csv", "csv_filter_sum", "Sum requested rows.", "group,units\nA,741322\n")
    data = Task("two", "validation", 1, 0, "json", "json_count", "Count active items.",
                '{"items":[{"secret_id":741322,"active":true}]}')
    assert "0=group, 1=units" in task_prompt(csv, "text-code-v3")
    assert '"items":[{"active":"bool","secret_id":"int"}]' in task_prompt(data, "text-code-v3")
    assert all("741322" not in task_prompt(task, "text-code-v3") for task in (csv, data))


def test_python_fixture_visibility_reproduces_historical_failure_and_v4_fix():
    from pathlib import Path
    import ast
    import json

    from agentforge.dataset import load
    from agentforge.qualification import PILOT_SEAL, sample
    from agentforge.runner import task_prompt

    _, shards = load(Path("benchmarks/pilot-v1"), PILOT_SEAL, validation_only=True)
    cases = [task for task in sample(shards["validation"]) if task.family == "python"]
    assert len(cases) == 6
    for task in cases:
        assert task.fixture not in task_prompt(task, "text-code-v3")
        guessed = score(task, execute(task, TextModel(["<code>\nfinal_answer(0)\n</code>"]),
                                      Budget(), profile="text-code-v3", token_source="scripted"))
        assert guessed["failure_category"] == "incorrect_answer"
        assert guessed["trace"]["dispatched_tools"] == ["python_interpreter", "final_answer"]
        public_source = json.loads(task_prompt(task, "text-code-v4").split("Python source: ", 1)[1])
        assert public_source == task.fixture
        values_line, _ = public_source.splitlines()
        values = ast.literal_eval(values_line.split("=", 1)[1].strip())
        procedure = f"<code>\nvalues = {values!r}\nfinal_answer(sum(values[::2]))\n</code>"
        corrected = score(task, execute(task, TextModel([procedure]), Budget(),
                                        profile="text-code-v4", token_source="scripted"))
        assert corrected["success"]
        assert corrected["trace"]["dispatched_tools"] == ["python_interpreter", "final_answer"]
