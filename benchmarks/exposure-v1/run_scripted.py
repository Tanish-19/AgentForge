"""Exercise the matched collector using explicitly scripted outcomes."""

import argparse
from pathlib import Path

from smolagents.models import ChatMessage, ChatMessageToolCall, ChatMessageToolCallFunction, MessageRole, Model
from smolagents.monitoring import TokenUsage

from agentforge.budget import Budget
from agentforge.dataset import load
from agentforge.exposure import ARMS, collect, plan_exposures
from agentforge.memory import StrategyStore, model_identity
from agentforge.qualification import PILOT_SEAL
from agentforge.results import score
from agentforge.runner import execute
from agentforge.tasks import digest
from agentforge.verifiers import reference


class ScriptedModel(Model):
    """Offline stand-in for tool protocol and evidence plumbing."""

    def __init__(self, answer, *, hint_expected: bool = False):
        super().__init__(model_id="scripted-replay-v1")
        self.answer = answer
        self.hint_expected = hint_expected
        self.calls = 0

    def generate(self, messages, **kwargs):
        self.calls += 1
        if self.calls == 1:
            prompt = str([message.content for message in messages])
            assert ("Optional reusable procedure:" in prompt) == self.hint_expected
            name, arguments = "read_fixture", {}
        elif self.calls == 2:
            name, arguments = "final_answer", {"answer": self.answer}
        else:
            raise AssertionError("Unexpected model call")
        return ChatMessage(role=MessageRole.ASSISTANT,
                           tool_calls=[ChatMessageToolCall(
                               id=str(self.calls),
                               function=ChatMessageToolCallFunction(name=name, arguments=arguments),
                               type="function")],
                           token_usage=TokenUsage(input_tokens=120, output_tokens=12))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    _, shards = load(Path("benchmarks/pilot-v1"), PILOT_SEAL, validation_only=True)
    tasks = [task for task in shards["validation"] if task.seed == 101]
    source = [task for task in tasks if task.index == 0]
    targets = [task for task in tasks if task.index in {1, 2}]
    identity = model_identity("scripted", "scripted-replay-v1", "v1")
    outcomes = {
        "csv": {"similarity"},
        "json": {"similarity"},
        "numeric": {"plain", "shuffled_irrelevant"},
        "cleaning": set(ARMS),
        "python": set(),
        "transform": {"similarity", "plain"},
    }
    with StrategyStore(args.output / "snapshot.sqlite", scope="demo") as store:
        for task in source:
            row = score(task, execute(task, ScriptedModel(reference(task)), Budget(),
                                      profile="calibrated", token_source="scripted"))
            row["execution_id"] = digest(f"scripted-source:{task.id}".encode())[:32]
            store.record(task, row, model=identity)
        snapshot = store.export()
    plan = plan_exposures(targets, snapshot, identity, order_seed=90210)
    if len(plan["blocks"]) != 12:
        raise RuntimeError("Expected all twelve scripted tasks to have matched controls")

    def factory(task, arm):
        answer = reference(task) if arm in outcomes[task.family] else {"scripted_incorrect": True}
        return ScriptedModel(answer, hint_expected=arm != "plain")

    collect(args.output / "collection", plan, targets, factory, Budget(),
            model={"provider": "scripted", "model": "scripted-replay-v1", "revision": "v1",
                   "dataset_manifest_sha256": PILOT_SEAL},
            model_seed=11, run_kind="scripted")


if __name__ == "__main__":
    main()
