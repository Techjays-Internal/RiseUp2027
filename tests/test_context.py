"""Week 2 grader feedback: old tool results are shortened in long runs so context stays small."""
import json

from agent.harness import KEEP_RECENT_TOOL_RESULTS, MAX_OLD_RESULT_CHARS, shorten_old_tool_messages
from agent.trace import Tracer
from raw_loop.loop import run_raw
from tests.test_raw_loop import FakeClient, FakeToolbox, _resp, _settings


def _tool_msgs(n, size=2000):
    out = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    for i in range(n):
        out.append({"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}"}]})
        out.append({"role": "tool", "tool_call_id": f"c{i}", "content": "x" * size})
    return out


def test_recent_tool_results_are_kept_whole_and_old_ones_shortened():
    msgs = _tool_msgs(KEEP_RECENT_TOOL_RESULTS + 3)
    sent = shorten_old_tool_messages(msgs)
    tools = [m["content"] for m in sent if m["role"] == "tool"]
    assert all("shortened" in t and len(t) < MAX_OLD_RESULT_CHARS + 200 for t in tools[:3])
    assert all(t == "x" * 2000 for t in tools[3:])
    assert msgs[-1]["content"] == "x" * 2000 and len(msgs[3]["content"]) == 2000  # original history untouched


def test_short_runs_are_left_alone():
    msgs = _tool_msgs(3)
    assert shorten_old_tool_messages(msgs) == msgs


def test_raw_loop_sends_shortened_history_in_long_runs(tmp_path):
    class BigToolbox(FakeToolbox):
        def dispatch(self, name, args):
            super().dispatch(name, args)
            return json.dumps({"matches": ["y" * 3000]})
    script = [_resp(tool=("find_text", {"query": f"q{i}"})) for i in range(KEEP_RECENT_TOOL_RESULTS + 2)]
    client = FakeClient(script + [_resp(content="Done")])
    out = run_raw("sys", "user", BigToolbox(), Tracer("t", runs_dir=tmp_path), _settings(tmp_path, steps=20),
                  client=client)
    assert out == "Done"
    last_request = [m for m in client.seen[-1]["messages"] if m["role"] == "tool"]
    assert "shortened" in last_request[0]["content"] and "shortened" not in last_request[-1]["content"]


def test_pydantic_ai_history_processor_shortens_old_tool_returns():
    import asyncio

    from pydantic_ai.messages import ModelRequest, ModelResponse, ToolCallPart, ToolReturnPart

    from agent.fw_loop import shorten_history
    msgs = []
    for i in range(KEEP_RECENT_TOOL_RESULTS + 2):
        msgs.append(ModelResponse(parts=[ToolCallPart("find_text", {"query": "q"}, tool_call_id=f"c{i}")]))
        msgs.append(ModelRequest(parts=[ToolReturnPart("find_text", "z" * 2000, tool_call_id=f"c{i}")]))
    out = asyncio.run(shorten_history(msgs))
    returns = [p.content for m in out if isinstance(m, ModelRequest) for p in m.parts]
    assert "shortened" in returns[0] and "shortened" in returns[1] and returns[2] == "z" * 2000
    assert msgs[1].parts[0].content == "z" * 2000  # stored history untouched


def test_adk_contents_shorten_old_function_responses():
    import pytest
    pytest.importorskip("google.adk")
    from google.genai import types

    from agent.adk_loop import shorten_contents
    contents = [types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
        id=f"c{i}", name="find_text", response={"result": "w" * 2000}))]) for i in range(KEEP_RECENT_TOOL_RESULTS + 1)]
    out = shorten_contents(contents)
    assert "shortened" in out[0].parts[0].function_response.response["result"]
    assert out[1].parts[0].function_response.response["result"] == "w" * 2000
    assert contents[0].parts[0].function_response.response["result"] == "w" * 2000  # session events untouched
