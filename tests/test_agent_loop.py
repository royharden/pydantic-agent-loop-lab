"""Real in-process framework loop with test-owned execution counts."""

import json
import socket
from copy import deepcopy
from unittest.mock import Mock

import pytest
from pydantic import ValidationError
from pydantic_ai import models
from pydantic_ai.messages import ToolReturnPart

from agent import Fixture, LoopFailure, LoopOutput, classify_fixture, main, run_lab
from scripted_model import ScriptedModel


def test_invalid_then_valid():
    spy = Mock(wraps=classify_fixture)
    script = ScriptedModel("recover")
    output = run_lab(script, classifier=spy)
    assert type(output) is LoopOutput
    assert output.model_dump() == {"category": "alert", "action": "inspect", "attempts": 2}
    spy.assert_called_once_with(Fixture(category="alert"))
    assert script.attempts == 2
    assert len(script.feedback) == 1
    feedback = script.feedback[0]
    assert isinstance(feedback, ToolReturnPart)
    assert feedback.outcome == "retried"
    assert feedback.retry.cause == "validation_error"
    assert feedback.tool_name == "classify_fixture"
    assert isinstance(feedback.content, list)
    assert list(feedback.content[0]["loc"]) == ["category"]
    assert feedback.content[0]["type"] == "literal_error"
    assert script.emitted_arguments == [
        {"fixture": {"category": 17}}, {"fixture": {"category": "alert"}}
    ]


@pytest.mark.parametrize("scenario", ["exhaust", "unknown"])
@pytest.mark.parametrize("retries", [0, 1, 2, 4])
def test_invalid_calls_are_bounded(scenario, retries):
    spy = Mock(wraps=classify_fixture)
    script = ScriptedModel(scenario)
    with pytest.raises(LoopFailure, match="validation retry budget exhausted") as error:
        run_lab(script, retries=retries, classifier=spy)
    assert script.attempts == error.value.attempts == retries + 1
    assert len(script.feedback) == retries  # Last rejection raises before model resumes.
    spy.assert_not_called()


@pytest.mark.parametrize("category, action", [("alert", "inspect"), ("noise", "skip")])
def test_valid_first_call_and_no_mutation(category, action):
    original = {"category": category}
    before = deepcopy(original)
    fixture = Fixture.model_validate(original)
    spy = Mock(wraps=classify_fixture)
    script = ScriptedModel("valid", category=category)
    assert run_lab(script, classifier=spy).model_dump() == {
        "category": category, "action": action, "attempts": 1
    }
    spy.assert_called_once_with(fixture)
    assert script.feedback == []
    assert original == before
    assert fixture.model_dump() == before
    assert classify_fixture(fixture).action == action
    assert fixture.model_dump() == before
    with pytest.raises(ValidationError):
        fixture.category = "noise"


def test_live_request_gate():
    assert models.ALLOW_MODEL_REQUESTS is False
    with pytest.raises(RuntimeError, match="Model requests are not allowed"):
        models.check_allow_model_requests()


def test_network_guard_blocks_dns_and_listeners():
    with pytest.raises(AssertionError, match="Network access is forbidden"):
        socket.getaddrinfo("synthetic.invalid", 443)
    with socket.socket() as sock:
        with pytest.raises(AssertionError, match="Network access is forbidden"):
            sock.bind(("127.0.0.1", 0))


@pytest.mark.parametrize("scenario, code, payload", [
    ("recover", 0, {"category": "alert", "action": "inspect", "attempts": 2}),
    ("valid", 0, {"category": "alert", "action": "inspect", "attempts": 1}),
    ("exhaust", 1, {"error": "retry_exhausted", "attempts": 3}),
    ("unknown", 1, {"error": "retry_exhausted", "attempts": 3}),
])
def test_cli(scenario, code, payload, capsys):
    assert main(["--scenario", scenario]) == code
    captured = capsys.readouterr()
    assert json.loads(captured.out) == payload
    assert captured.err == ""


@pytest.mark.parametrize("budget", [-1, 11, True, 1.5])
def test_invalid_budget_rejected(budget):
    with pytest.raises(ValueError, match="retries must"):
        run_lab(ScriptedModel(), retries=budget)


def test_script_cannot_be_reused():
    script = ScriptedModel("valid")
    run_lab(script)
    with pytest.raises(ValueError, match="fresh ScriptedModel"):
        run_lab(script)
