import types

from conftest import FakeChat

from trip.graph import plan_trip
from trip.tools import find_flights


def test_tool():
    assert len(find_flights.invoke({"origin": "AMS", "dest": "LIS"})) == 2


def test_graph_runs_all_nodes():
    FakeChat.models.clear()
    call = types.SimpleNamespace(tool_calls=[{"name": "find_flights", "args": {"origin": "AMS", "dest": "LIS"}}])
    FakeChat.replies = [call, types.SimpleNamespace(tool_calls=[]), types.SimpleNamespace(content="Day 1: Alfama")]
    result = plan_trip("Lisbon weekend", "thread-7")
    assert result["itinerary"] == "Day 1: Alfama"
    assert len(result["flights"][0]) == 2
    assert FakeChat.models == ["gpt-4o-mini", "gpt-4o-mini", "claude-sonnet"]
