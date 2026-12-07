"""Offline tests for the Google ADK engine (Week 2 spike). A scripted BaseLlm stands in for the model."""
import json

import pytest

pytest.importorskip("google.adk")  # optional extra: uv sync --extra adk

from google.adk.models.base_llm import BaseLlm  # noqa: E402
from google.adk.models.llm_response import LlmResponse  # noqa: E402
from google.genai import types  # noqa: E402

from agent import ledger  # noqa: E402
from agent.adk_loop import run_adk  # noqa: E402
from agent.config import Settings  # noqa: E402
from agent.tools import Toolbox, always_no  # noqa: E402
from agent.trace import Tracer  # noqa: E402
from tests.test_raw_loop import FakeToolbox  # noqa: E402
from tests.test_tools import NOTES, settings  # noqa: E402,F401  (fixture)


class Scripted(BaseLlm):
    """Calls `script(responses_so_far, request)` for each model turn; records the tool names it was offered."""
    model: str = "scripted"
    script: object = None
    offered: list = []

    async def generate_content_async(self, llm_request, stream=False):
        self.offered.append(sorted(llm_request.tools_dict))
        responses = [p.function_response for c in llm_request.contents for p in (c.parts or []) if p.function_response]
        out = self.script(responses)
        part = (types.Part(text=out) if isinstance(out, str) else
                types.Part(function_call=types.FunctionCall(id=f"c{len(responses)}", name=out[0], args=out[1])))
        yield LlmResponse(content=types.Content(role="model", parts=[part]),
                          usage_metadata=types.GenerateContentResponseUsageMetadata(
                              prompt_token_count=10, candidates_token_count=2))


def _s(tmp_path, steps=5):
    return Settings(base_url="x", api_key="x", model="claude", max_steps=steps, app_dir=tmp_path)


def _types(tracer):
    return [json.loads(line)["type"] for line in tracer.path.read_text().splitlines()]


def test_adk_executes_tool_then_finishes(tmp_path):
    model = Scripted(script=lambda rs: ("find_text", {"query": "paywall"}) if not rs else "Done: 0 changes")
    tb, tr = FakeToolbox(), Tracer("test", runs_dir=tmp_path)
    out = run_adk("sys", "user", tb, tr, _s(tmp_path), model=model)
    assert out == "Done: 0 changes"
    assert tb.calls == [("find_text", {"query": "paywall"})]
    t = _types(tr)
    assert t.count("model") == 2 and "tool" in t and t[-1] == "summary"
    summary = json.loads(tr.path.read_text().splitlines()[-1])
    assert summary["outcome"] == "done" and summary["prompt_tokens"] == 20


def test_adk_stops_at_max_steps(tmp_path):
    model = Scripted(script=lambda rs: ("find_text", {"query": "again"}))
    tr = Tracer("test", runs_dir=tmp_path)
    out = run_adk("sys", "user", FakeToolbox(), tr, _s(tmp_path, steps=3), model=model)
    assert out.startswith("STOPPED: reached max steps (3)")
    summary = json.loads(tr.path.read_text().splitlines()[-1])
    assert summary["outcome"] == "max_steps" and summary["model_calls"] == 3


def _gate_script(rs):
    names = [r.name for r in rs]
    if "apply_change" in names and "decision_id" in json.dumps(rs[-1].response):
        return "Recorded 1 change."
    if "propose_change" in names:
        return ("apply_change", {"proposal_id": "P-1"})
    return ("propose_change", {"key": "paywallHeadline", "new_text": "Feel better with Pulse Plus",
                               "reason": "less salesy", "requested_by": "Rahul (client marketing)",
                               "source_quote": "the paywall headline should feel less salesy",
                               "confirmed_by": "Priya (client PO)"})


def _toolbox(settings, confirmer):
    return Toolbox(settings, notes_text=NOTES, call_id="call-2026-12-03", call_date="2026-12-03",
                   confirmer=confirmer, applied_by="Sam (dev)")


def test_adk_gate_pauses_then_applies_on_approve(settings, tmp_path):  # noqa: F811
    asked = []
    tb = _toolbox(settings, lambda p: asked.append(p["proposal_id"]) or True)
    tr = Tracer("test", runs_dir=tmp_path)
    out = run_adk("sys", "user", tb, tr, settings, model=Scripted(script=_gate_script))
    assert out == "Recorded 1 change."
    assert asked == ["P-1"]  # the developer is asked exactly once, through ADK's confirmation pause
    d = ledger.load(settings.log_path)[-1]
    assert (d.id, d.applied, d.status) == ("D-0007", True, "confirmed")
    arb = json.loads((settings.app_dir / "lib/l10n/app_en.arb").read_text())
    assert arb["paywallHeadline"] == "Feel better with Pulse Plus"


def test_adk_gate_reject_is_still_recorded(settings, tmp_path):  # noqa: F811
    tb = _toolbox(settings, always_no)
    out = run_adk("sys", "user", tb, Tracer("test", runs_dir=tmp_path), settings, model=Scripted(script=_gate_script))
    assert out == "Recorded 1 change."
    d = ledger.load(settings.log_path)[-1]
    assert (d.id, d.applied, d.status) == ("D-0007", False, "rejected")
    arb = json.loads((settings.app_dir / "lib/l10n/app_en.arb").read_text())
    assert arb["paywallHeadline"] == "Unlock Pulse Plus"


def test_adk_ask_mode_offers_read_tools_only(settings, tmp_path):  # noqa: F811
    model = Scripted(script=lambda rs: "No record.", offered=[])
    run_adk("sys", "q", Toolbox(settings, read_only=True), Tracer("test", runs_dir=tmp_path), settings, model=model)
    assert model.offered[0] == ["find_text", "key_history", "search_log"]


def test_adk_stops_on_token_budget(tmp_path):
    model = Scripted(script=lambda rs: ("find_text", {"query": f"q{len(rs)}"}))
    s = Settings(base_url="x", api_key="x", model="claude", max_steps=20, app_dir=tmp_path, max_tokens=30)
    tr = Tracer("test", runs_dir=tmp_path)
    out = run_adk("sys", "user", FakeToolbox(), tr, s, model=model)  # 12 tokens per step
    assert out.startswith("STOPPED: token budget (30)")
    summary = json.loads(tr.path.read_text().splitlines()[-1])
    assert summary["outcome"] == "budget" and summary["model_calls"] == 3
