"""Shared per-task accounting for stock and future experimental arms."""

from dataclasses import asdict, dataclass
from threading import Lock
from time import monotonic

from .tasks import json_text


@dataclass(frozen=True)
class Budget:
    max_actions: int = 4
    max_model_calls: int = 5
    max_tool_calls: int = 5
    max_total_tokens: int = 8_192
    max_output_per_call: int = 256
    deadline_seconds: float = 35.0

    def __post_init__(self) -> None:
        for value in asdict(self).values():
            if not 0 < value < float("inf"):
                raise ValueError("All budget values must be finite and positive")


class BudgetStop(RuntimeError):
    pass


class Ledger:
    def __init__(self, budget: Budget, token_source: str):
        self.budget = budget
        self.token_source = token_source
        self.started = monotonic()
        self.lock = Lock()
        self.stop_reason: str | None = None
        self.requests: list[dict] = []
        self.tools: list[str] = []
        self.accounted_tokens = 0

    def remaining_time(self) -> float:
        return self.budget.deadline_seconds - (monotonic() - self.started)

    def reject(self, reason: str) -> None:
        self.stop_reason = self.stop_reason or reason
        raise BudgetStop(self.stop_reason)

    def start_request(self, payload: object, purpose: str) -> tuple[dict, int, float]:
        # The byte-based estimate is a heuristic for request admission.
        estimated_input = (len(json_text(payload).encode()) + 2) // 3 + 64
        remaining_time = self.remaining_time()
        if remaining_time <= 0:
            self.reject("deadline")
        if self.stop_reason:
            self.reject(self.stop_reason)
        if len(self.requests) >= self.budget.max_model_calls:
            self.reject("model_call_budget")
        available = self.budget.max_total_tokens - self.accounted_tokens - estimated_input
        output_limit = min(self.budget.max_output_per_call, available)
        if output_limit < 1:
            self.reject("token_budget")
        event = {
            "purpose": purpose,
            "input_estimate": estimated_input,
            "output_limit": output_limit,
            "input_tokens": None,
            "output_tokens": None,
            "token_source": "unavailable",
        }
        self.requests.append(event)
        return event, output_limit, remaining_time

    def finish_request(self, event: dict, usage: object | None) -> None:
        incoming = getattr(usage, "input_tokens", None)
        outgoing = getattr(usage, "output_tokens", None)
        if type(incoming) is int and type(outgoing) is int and incoming >= 0 and outgoing >= 0:
            event.update(input_tokens=incoming, output_tokens=outgoing, token_source=self.token_source)
            self.accounted_tokens += incoming + outgoing
            if self.accounted_tokens > self.budget.max_total_tokens or outgoing > event["output_limit"]:
                self.stop_reason = self.stop_reason or "token_budget_overrun"
        else:
            # Charge estimated input plus the requested maximum for admission only.
            self.accounted_tokens += event["input_estimate"] + event["output_limit"]
        if self.remaining_time() <= 0:
            self.stop_reason = self.stop_reason or "deadline"

    def start_tool(self, name: str) -> None:
        with self.lock:
            if self.remaining_time() <= 0:
                self.reject("deadline")
            if self.stop_reason:
                self.reject(self.stop_reason)
            if len(self.tools) >= self.budget.max_tool_calls:
                self.reject("tool_call_budget")
            self.tools.append(name)
