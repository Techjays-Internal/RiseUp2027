"""Week 3 fix B (golden-set failure R06): a run that ends with a proposal never sent to apply_change gets ONE
reminder to finish it. apply_change still asks the developer, so the reminder never bypasses the gate."""
import json
from types import SimpleNamespace as NS

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import FunctionModel

from agent.config import Settings
from agent.fw_loop import run_fw
from agent.harness import finish_nudge, unfinished_proposals
from agent.trace import Tracer
from raw_loop.loop import run_raw
from tests.test_raw_loop import _resp


class StubToolbox:
    read_only = False

    def __init__(self):
        self.proposals = {"P-1": {"proposal_id": "P-1", "key": None}}
        self.calls = []

    def dispatch(self, name, args):
        self.calls.append(name)
        if name == "apply_change":
            self.proposals["P-1"]["decision_id"] = "D-0007"
            return json.dumps({"applied": False, "decision_id": "D-0007"})
        return json.dumps({"count": 0})


def _s(tmp_path):
    return Settings(base_url="x", api_key="x", model="claude", max_steps=6, app_dir=tmp_path)


def _summary(tr):
    return json.loads(tr.path.read_text().splitlines()[-1])


def test_unfinished_proposals_and_nudge_text():
    tb = StubToolbox()
    assert unfinished_proposals(tb) == ["P-1"]
    tb.proposals["P-1"]["decision_id"] = "D-0007"
    assert unfinished_proposals(tb) == [] and unfinished_proposals(object()) == []
    assert "P-1" in finish_nudge(["P-1"]) and "apply_change" in finish_nudge(["P-1"])


class FakeClient:
    def __init__(self, responses):
        self.responses, self.seen = list(responses), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        self.seen.append(list(kw["messages"]))
        return self.responses.pop(0)


def test_raw_loop_reminds_once_and_the_model_applies(tmp_path):
    tb, tr = StubToolbox(), Tracer("t", runs_dir=tmp_path)
    client = FakeClient([_resp("done"), _resp(tool=("apply_change", {"proposal_id": "P-1"})), _resp("done, D-0007")])
    assert run_raw("sys", "u", tb, tr, _s(tmp_path), client=client) == "done, D-0007"
    assert tb.calls == ["apply_change"]
    assert "P-1" in client.seen[1][-1]["content"]  # the reminder went in as a user message
    assert _summary(tr)["nudges"] == 1


def test_raw_loop_reminds_only_once(tmp_path):
    tb, tr = StubToolbox(), Tracer("t", runs_dir=tmp_path)
    out = run_raw("sys", "u", tb, tr, _s(tmp_path), client=FakeClient([_resp("done"), _resp("still done")]))
    assert out == "still done" and tb.calls == [] and _summary(tr)["nudges"] == 1


def test_fw_reminds_once_and_the_model_applies(tmp_path):
    def script(messages, info):
        text = json.dumps([str(m) for m in messages])
        if "apply_change" in text and "D-0007" in text:
            return ModelResponse(parts=[TextPart("done, D-0007")])
        if "never called apply_change" in text:
            return ModelResponse(parts=[ToolCallPart("apply_change", {"proposal_id": "P-1"})])
        return ModelResponse(parts=[TextPart("done")])

    tb, tr = StubToolbox(), Tracer("t", runs_dir=tmp_path)
    assert run_fw("sys", "u", tb, tr, _s(tmp_path), model=FunctionModel(script)) == "done, D-0007"
    assert tb.calls == ["apply_change"] and _summary(tr)["nudges"] == 1


def test_adk_reminds_once_and_the_model_applies(tmp_path):
    pytest.importorskip("google.adk")
    from google.adk.models.base_llm import BaseLlm
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types

    from agent.adk_loop import run_adk

    class Script(BaseLlm):
        model: str = "scripted"

        async def generate_content_async(self, llm_request, stream=False):
            text = str(llm_request.contents)
            if "D-0007" in text:
                part = types.Part(text="done, D-0007")
            elif "never called apply_change" in text:
                part = types.Part(function_call=types.FunctionCall(id="c1", name="apply_change",
                                                                   args={"proposal_id": "P-1"}))
            else:
                part = types.Part(text="done")
            yield LlmResponse(content=types.Content(role="model", parts=[part]))

    tb, tr = StubToolbox(), Tracer("t", runs_dir=tmp_path)
    assert run_adk("sys", "u", tb, tr, _s(tmp_path), model=Script()) == "done, D-0007"
    assert tb.calls == ["apply_change"] and _summary(tr)["nudges"] == 1


# The same root cause without a proposal (R11 run 3): the model claims a tool "isn't available" and stops.
from agent.harness import completion_issue  # noqa: E402


def test_completion_issue_spots_a_phantom_missing_tool():
    class Empty:
        proposals: dict = {}
    for text in ("The propose_change tool isn't available in this session.",
                 'apply_change returned "No such tool available".',
                 "I could not call apply_change because the tool is not available."):
        msg = completion_issue(Empty(), text)
        assert msg and "find_text, key_history, search_log, propose_change, apply_change" in msg
    assert completion_issue(Empty(), "No changes requested.") is None
    assert completion_issue(Empty(), "Unresolved: the leaderboard title is not in the app.") is None


def test_completion_issue_prefers_unfinished_proposals():
    assert "P-1" in completion_issue(StubToolbox(), "done")


def test_raw_loop_reminds_after_a_phantom_missing_tool(tmp_path):
    class Empty(StubToolbox):
        def __init__(self):
            super().__init__()
            self.proposals = {}
    tb, tr = Empty(), Tracer("t", runs_dir=tmp_path)
    client = FakeClient([_resp("propose_change isn't available in this session."), _resp("No changes requested.")])
    assert run_raw("sys", "u", tb, tr, _s(tmp_path), client=client) == "No changes requested."
    assert "all available" in client.seen[1][-1]["content"] and _summary(tr)["nudges"] == 1
