import json
from collections import Counter

import pytest
from smolagents.models import ChatMessage, MessageRole, Model
from smolagents.monitoring import TokenUsage

from agentforge.budget import Budget
from agentforge.challenge_cases import FAMILIES, PARAMETERS, RECIPES, oracle, panels, verify
from agentforge.challenge_study import challenge_score, difficulty, execute_phase, load_phase, matched_plan, plain_plan
from agentforge.runner import execute

DEV_ACTIONS = {
    "csv": """rows = read_fixture()
totals = {}
for r in rows[1:]:
    if r[1] == 'south' and r[4] == 'true':
        totals[r[0]] = totals.get(r[0], 0) + int(r[3]) - int(r[2])
final_answer(sorted([k for k in totals if totals[k] >= 5]))""",
    "cleaning": """x = read_fixture()
deny = [s.strip().lower() for s in x['deny']]
keep = []
for batch in x['batches']:
    if batch['group'] == 'B':
        for s in batch['labels']:
            label = s.strip().lower()
            if label not in deny and label not in keep:
                keep.append(label)
final_answer(sorted(keep))""",
    "numeric": """rows = read_fixture()
values = [r[1] - r[0] for r in rows if r[2] and r[1] - r[0] > 5]
final_answer(sum(sorted(values)[-3:]))""",
    "transform": """data = read_fixture()
right = dict(data['right'])
scores = []
for row in data['left']:
    k = row[0]
    if k in right and right[k] - row[1] >= 5:
        scores.append((row[1] - right[k], k))
final_answer([pair[1] for pair in sorted(scores)])""",
    "json": """data = read_fixture()
lookup = data['info']['catalog']
total = 0
for site in data['payload']['sites']:
    if site['open']:
        for e in site['events']:
            k = e['key']
            if e['ready'] and k in lookup:
                v = e['offset'] - lookup[k]
                if v >= 5:
                    total += v
final_answer(total)""",
}


class Scripted(Model):
    def __init__(self, code):
        super().__init__(model_id="scripted")
        self.code = code

    def generate(self, messages, **kwargs):
        return ChatMessage(role=MessageRole.ASSISTANT, content=f"<code>\n{self.code}\n</code>",
                           token_usage=TokenUsage(input_tokens=70, output_tokens=70))


def answer(task, variant=1):
    if task.family == "python":
        return task.fixture.replace("print(total)", "final_answer(total)")
    region, group, _, threshold, count = PARAMETERS[variant]
    code = DEV_ACTIONS[task.family]
    if task.family == "csv":
        code = code.replace("'south'", repr(region)).replace(" >= 5", f" >= {threshold}")
        return code if variant % 2 else code.replace("+ int(r[3]) - int(r[2])", "+ int(r[2]) - int(r[3])")
    if task.family == "cleaning":
        code = code.replace("'B'", repr(group))
        return code if variant % 2 else code.replace("sorted(keep)", "keep")
    if task.family == "numeric":
        code = code.replace(" > 5", f" > {threshold}").replace("[-3:]", f"[-{count}:]")
        return code if variant % 2 else code.replace("r[1] - r[0]", "r[0] - r[1]")
    if task.family == "transform":
        code = code.replace(" >= 5", f" >= {threshold}")
        return code if variant % 2 else code.replace(
            "right[k] - row[1] >= ", "row[1] - right[k] >= ").replace(
            "scores.append((row[1] - right[k], k))", "scores.append((right[k] - row[1], k))")
    code = code.replace(" >= 5", f" >= {threshold}")
    return code if variant % 2 else code.replace("e['offset'] - lookup[k]", "lookup[k] - e['offset']")


def test_panels_are_fresh_deterministic_and_disjoint():
    samples = panels()
    assert samples == panels()
    assert [len(tasks) for tasks in samples.values()] == [12, 12, 36, 90]
    assert len({task.template for tasks in samples.values() for task in tasks}) == 24
    assert len({(task.family, task.fixture) for tasks in samples.values() for task in tasks}) == 150
    for phase in samples:
        assert set(Counter(t.family for t in samples[phase])) == set(FAMILIES)


@pytest.mark.parametrize("family", FAMILIES)
def test_development_oracles_agree_with_independent_restricted_script(family):
    for task in [t for t in panels()["development"] if t.family == family]:
        row = challenge_score(task, execute(task, Scripted(answer(task)), Budget(),
                                            profile="text-code-v4", token_source="scripted"))
        assert row["success"], (task.family, row["failure_category"], row["trace"]["actions"])
        expected = oracle(task)
        assert not verify(task, str(expected))
        assert not verify(task, True)


def test_all_registered_templates_are_solvable_with_the_fixed_executor():
    for variant, tasks in enumerate(panels().values()):
        first_for_family = {task.family: task for task in reversed(tasks)}
        for task in first_for_family.values():
            attempt = execute(task, Scripted(answer(task, variant)), Budget(),
                              profile="text-code-v4", token_source="scripted")
            assert challenge_score(task, attempt)["success"], (task.template, attempt["trace"]["actions"])


def test_controls_match_lengths_and_are_not_applicable():
    schedule = matched_plan(panels()["fit"], RECIPES, "scripted")
    stable = lambda schedule: [{k: v for k, v in row.items() if k != "selection_seconds"} for row in schedule]
    assert stable(schedule) == stable(matched_plan(panels()["fit"], RECIPES, "scripted"))
    for offset in range(0, len(schedule), 3):
        block = {row["arm"]: row for row in schedule[offset:offset+3]}
        relevant, control = block["similarity"], block["shuffled_irrelevant"]
        assert relevant["recipe_family"] != control["recipe_family"]
        assert abs(relevant["hint_bytes"] - control["hint_bytes"]) <= 24
        assert block["plain"]["hint"] == ""


def test_scripted_checkpoint_does_not_enter_measured_evidence(tmp_path):
    task = panels()["development"][0]
    checkpoint = tmp_path / "demo"
    expected = plain_plan([task])
    rows = execute_phase(checkpoint, {"phase": "development"}, [task], expected, Scripted(answer(task)),
                         key="", token_source="scripted", pace_requests=lambda _: None)
    again = execute_phase(checkpoint, {"phase": "development"}, [task], expected, Scripted("final_answer(0)"),
                          key="", token_source="scripted", resume=True,
                          pace_requests=lambda _: pytest.fail("A completed challenge arm was dispatched again"))
    assert json.loads(json.dumps(rows)) == again
    assert not difficulty(rows)["eligible"]
    with pytest.raises(ValueError, match="measured phase"):
        load_phase(checkpoint, {"phase": "development"}, [task], expected)


def test_development_usage_gate_cannot_be_rescued_by_high_success():
    cases = panels()["development"]
    rows = [{"task_id": task.id, "family": task.family, "success": True, "failure_category": None,
             "trace": {"requests": [{"token_source": "measured", "input_tokens": 20, "output_tokens": 5}]}}
            for task in cases]
    assert difficulty(rows)["eligible"]
    rows[0]["trace"]["requests"].append({"http_status": 429, "token_source": "unavailable",
                                         "input_tokens": None, "output_tokens": None})
    assert difficulty(rows)["successes"] == 12
    assert difficulty(rows)["usage"]["total_tokens"] is None
    assert not difficulty(rows)["eligible"]


def test_billing_plan_field_does_not_collide_with_arm_schedule(tmp_path):
    task = panels()["development"][0]
    expected = plain_plan([task])
    # An isolated, mocked measured wire receipt exercises the schema boundary.
    path = tmp_path / "mocked-wire"
    state = {"phase": "development", "plan": "free_attested", "authorized_spend_usd": 0}
    execute_phase(path, state, [task], expected, Scripted(answer(task)), key="", pace_requests=lambda _: None)
    recovered, _ = load_phase(path, state, [task], expected)
    assert recovered[0]["success"]
