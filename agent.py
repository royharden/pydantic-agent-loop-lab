"""Offline lab: compose Pydantic AI validation, retry limits and typed output."""

import argparse
import json
from collections.abc import Callable, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, models
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import UsageLimits

from scripted_model import SCENARIOS, ScriptedModel

# This module is deliberately an offline-only entry point.
models.ALLOW_MODEL_REQUESTS = False
Category = Literal["alert", "noise"]
Action = Literal["inspect", "skip"]


class Fixture(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    category: Category


class Classification(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    category: Category
    action: Action


class LoopOutput(Classification):
    attempts: int = Field(ge=1, le=11)


class LoopFailure(Exception):
    """Controlled public failure; contains counts, never raw model messages."""

    def __init__(self, attempts: int):
        self.attempts = attempts
        super().__init__("validation retry budget exhausted")


def classify_fixture(fixture: Fixture) -> Classification:
    """Map two synthetic categories without mutating input or causing effects."""
    return Classification(
        category=fixture.category,
        action={"alert": "inspect", "noise": "skip"}[fixture.category],
    )


def run_lab(
    script: ScriptedModel,
    *,
    retries: int = 2,
    classifier: Callable[[Fixture], Classification] = classify_fixture,
) -> LoopOutput:
    """Run a fresh agent. A retry budget N permits N+1 classify attempts."""
    if type(retries) is not int or not 0 <= retries <= 10:
        raise ValueError("retries must be an integer between 0 and 10")
    if script.attempts or script.feedback or script.emitted_arguments:
        raise ValueError("Use a fresh ScriptedModel for each run")
    models.ALLOW_MODEL_REQUESTS = False
    agent = Agent(
        model=FunctionModel(script.respond),
        output_type=LoopOutput,
        retries=retries,
        name="synthetic_loop_lab",
    )
    agent.instrument = False

    @agent.tool_plain
    def classify_fixture(fixture: Fixture) -> dict[str, str]:
        """Classify a synthetic fixture after Pydantic AI validates its arguments."""
        return classifier(fixture).model_dump()

    try:
        result = agent.run_sync(
            "Classify the hard-coded synthetic fixture.",
            usage_limits=UsageLimits(request_limit=retries + 2),
        )
    except UnexpectedModelBehavior as exc:
        raise LoopFailure(script.attempts) from exc
    return result.output


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=SCENARIOS, default="recover")
    args = parser.parse_args(argv)
    try:
        output = run_lab(ScriptedModel(args.scenario))
    except LoopFailure as exc:
        print(json.dumps({"error": "retry_exhausted", "attempts": exc.attempts}, sort_keys=True))
        return 1
    print(output.model_dump_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
