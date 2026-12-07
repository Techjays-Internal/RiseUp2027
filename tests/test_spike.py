"""PydanticAI spike tested with PydanticAI's built-in TestModel (no API calls).
TestModel calls every tool once, then answers with the tool results."""
from pydantic_ai.models.test import TestModel

from spikes.pydantic_ai_spike import run
from tests.test_agent import login


def test_spike_calls_tool_with_logged_in_user(app_db):
    r = run(login("arjun"), "what is overdue?", model=TestModel())
    tools = [s for s in r["steps"] if s["type"] == "tool_call"]
    assert tools and tools[0]["name"] == "get_training_status"
    assert "Arjun Mehta" in tools[0]["result"]  # empty employee -> the logged-in user
    assert r["usage"]["model_calls"] == 2


def test_spike_max_steps_guard(app_db):
    r = run(login("arjun"), "loop", model=TestModel(), max_steps=1)  # needs 2 model calls
    assert r["stopped_by"] == "max_steps"


def test_spike_tool_blocks_other_employee(app_db):
    from types import SimpleNamespace
    from spikes.pydantic_ai_spike import get_training_status
    out = get_training_status(SimpleNamespace(deps=login("arjun")), "Divya")
    assert out.startswith("ERROR (not authorized)")
