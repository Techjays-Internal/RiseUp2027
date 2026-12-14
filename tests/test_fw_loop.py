import json

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from agent.config import Settings
from agent.fw_loop import run_fw
from agent.trace import Tracer
from tests.test_raw_loop import FakeToolbox


def _settings(tmp_path, steps=5):
    return Settings(base_url="x", api_key="x", model="claude", max_steps=steps, app_dir=tmp_path)


def test_fw_executes_tool_then_finishes(tmp_path):
    def script(messages, info):
        if len(messages) == 1:
            return ModelResponse(parts=[ToolCallPart("find_text", {"query": "paywall"})])
        return ModelResponse(parts=[TextPart("Done: 0 changes")])

    tb = FakeToolbox()
    tr = Tracer("test", runs_dir=tmp_path)
    out = run_fw("sys", "user", tb, tr, _settings(tmp_path), model=FunctionModel(script))
    assert out == "Done: 0 changes"
    assert tb.calls == [("find_text", {"query": "paywall"})]
    types = [json.loads(l)["type"] for l in tr.path.read_text().splitlines()]
    assert types.count("model") == 2 and "tool" in types and types[-1] == "summary"


def test_fw_stops_at_max_steps(tmp_path):
    def forever(messages, info):
        return ModelResponse(parts=[ToolCallPart("find_text", {"query": "again"})])

    tr = Tracer("test", runs_dir=tmp_path)
    out = run_fw("sys", "user", FakeToolbox(), tr, _settings(tmp_path, steps=3), model=FunctionModel(forever))
    assert out.startswith("STOPPED: reached max steps (3)")
    assert json.loads(tr.path.read_text().splitlines()[-1])["outcome"] == "max_steps"


def test_fw_traces_model_steps_on_max_steps(tmp_path):
    def forever(messages, info):
        return ModelResponse(parts=[ToolCallPart("find_text", {"query": "again"})])

    tr = Tracer("test", runs_dir=tmp_path)
    run_fw("sys", "user", FakeToolbox(), tr, _settings(tmp_path, steps=3), model=FunctionModel(forever))
    assert json.loads(tr.path.read_text().splitlines()[-1])["model_calls"] >= 3


def test_fw_stops_on_token_budget(tmp_path):
    def forever(messages, info):
        return ModelResponse(parts=[ToolCallPart("find_text", {"query": "again"})])

    s = Settings(base_url="x", api_key="x", model="claude", max_steps=20, app_dir=tmp_path, max_tokens=150)
    tr = Tracer("test", runs_dir=tmp_path)
    out = run_fw("sys", "user", FakeToolbox(), tr, s, model=FunctionModel(forever))
    assert out.startswith("STOPPED: token budget (150)")
    assert json.loads(tr.path.read_text().splitlines()[-1])["outcome"] == "budget"
