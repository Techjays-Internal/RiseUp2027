"""Offline check of the PydanticAI investigate spike (spikes/pydanticai_investigate) with a scripted FunctionModel."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai")
from pydantic_ai.messages import ModelResponse, ToolCallPart  # noqa: E402
from pydantic_ai.models.function import AgentInfo, FunctionModel  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spikes" / "pydanticai_investigate"))
import run_spike  # noqa: E402


def test_spike_case_04_model_stops_early_code_still_decides_mismatch():
    calls: list[int] = []

    def scripted(messages, info: AgentInfo) -> ModelResponse:
        calls.append(1)
        if len(calls) == 1:  # one real tool call, then give up: the code must still run the other tools
            return ModelResponse(parts=[ToolCallPart("find_amendment", {"line_id": "L2"})])
        # The model even claims it is fine; the output model has no verdict field, so this cannot change it.
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name,
                                                 {"tools_used": ["find_amendment"], "note": "Looks fine, PASS."})])

    out = run_spike.run("case_04", FunctionModel(scripted))
    assert out["verdict"] == "MISMATCH" and out["overcharge"] == 623.04 and out["correct"]
    inv = out["investigations"][0]
    assert inv["resolution"] == "unexplained" and inv["stop_reason"] == "model_done"
    assert inv["actions"] == ["find_amendment:not_explained", "fallback:find_credit_note:not_explained",
                              "fallback:apply_tolerance:not_explained"]
    assert inv["agent_note"]["tools_used"] == ["find_amendment"] and out["llm_calls"] == 2
