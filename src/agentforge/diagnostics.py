"""Evidence labels for benchmark outcomes, separate from root-cause hypotheses."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Diagnosis:
    observations: tuple[str, ...]
    hypothesis: str | None


BUDGET_FAILURES = {
    "deadline", "max_steps", "token_budget", "token_budget_overrun", "model_call_budget", "tool_call_budget"
}
INFRA_FAILURES = {"provider_timeout", "provider_error", "execution_error"}
ACTION_ERRORS = {
    "AgentExecutionError": "action_rejected",
    "AgentToolCallError": "tool_arguments_rejected",
    "AgentToolExecutionError": "tool_dispatch_error",
    "AgentParsingError": "action_parse_error",
    "AgentGenerationError": "generation_error",
    "AgentMaxStepsError": "step_limit",
}


def diagnose(row: dict, *, formatting_only: bool = False) -> Diagnosis:
    """Classify objective and trace evidence without inspecting model rationale."""
    events = row["trace"]["actions"]
    observed = set()
    for event in events:
        error = event.get("error_type")
        if error:
            observed.add(ACTION_ERRORS.get(error, "other_action_error"))
        tools = event.get("tool_proposals", [])
        if "<unknown>" in tools:
            observed.add("unknown_tool")
        if len(tools) > 1 and "final_answer" in tools and error == "AgentExecutionError":
            observed.add("combined_final_call_rejected")
    category = row.get("failure_category")
    if category in BUDGET_FAILURES:
        observed.add("budget_exhaustion")
        hypothesis = "budget_exhaustion"
    elif category in INFRA_FAILURES:
        observed.add("infrastructure_failure")
        hypothesis = "infrastructure_failure" if category != "execution_error" else None
    elif category in {"data_quality", "code_error", "verifier_error"}:
        # Reserved for documented upstream checks with direct evidence.
        observed.add(category)
        hypothesis = category
    elif row["success"]:
        observed.add("verified_success")
        hypothesis = None
    elif formatting_only or row.get("formatting_only") is True:
        observed.add("correct_value_in_incompatible_format")
        hypothesis = "incorrect_output_formatting"
    elif "unknown_tool" in observed:
        hypothesis = "wrong_tool_selection"
    elif category in {"invalid_model_action", "invalid_tool_arguments"}:
        hypothesis = "instruction_following_failure"
    elif category == "incorrect_answer":
        observed.add("verifier_rejected_candidate")
        hypothesis = "reasoning_or_instruction_following"
    else:
        hypothesis = None
    return Diagnosis(tuple(sorted(observed)), hypothesis)
