"""A finite, deterministic FunctionModel conversation; no provider is involved."""

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Literal

from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

Scenario = Literal["recover", "valid", "exhaust", "unknown"]
SCENARIOS = ("recover", "valid", "exhaust", "unknown")


@dataclass
class ScriptedModel:
    """Count emitted classify calls separately from successful tool executions."""

    scenario: Scenario = "recover"
    category: str = "alert"
    attempts: int = 0
    feedback: list[ToolReturnPart] = field(default_factory=list)
    emitted_arguments: list[dict[str, object]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.scenario not in SCENARIOS:
            raise ValueError("Unknown scripted scenario")

    def respond(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        """React to the latest framework response, including validation feedback."""
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart) and part.outcome == "retried":
                self.feedback.append(part)
            if (
                isinstance(part, ToolReturnPart)
                and part.tool_name == "classify_fixture"
                and part.outcome == "success"
            ):
                result = dict(part.content)
                result["attempts"] = self.attempts
                return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, result)])

        self.attempts += 1
        if self.scenario == "unknown":
            category: object = "unlisted-fixture"
        elif self.scenario == "exhaust" or (self.scenario == "recover" and self.attempts == 1):
            category = 17  # Deliberately wrong type; must never reach the tool body.
        else:
            category = self.category
        args = {"fixture": {"category": category}}
        self.emitted_arguments.append(deepcopy(args))
        return ModelResponse(parts=[ToolCallPart("classify_fixture", args)])
