"""Tracer prices each model call and totals cost per run (fake LLM result, no network)."""

from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from gst_recon.agent.trace import Tracer


def test_model_call_is_priced(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_PRICE_PER_MTOK", raising=False)
    tracer = Tracer("openai:claude-sonnet-5-5", runs_dir=tmp_path, verbose=False)
    message = AIMessage("hi", usage_metadata={"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100})
    for _ in range(2):
        tracer.on_llm_end(LLMResult(generations=[[ChatGeneration(message=message)]]), run_id="r")
    assert tracer.events[0]["cost_usd"] == 0.003  # 1000 x $2/M + 100 x $10/M
    stats = tracer.summary()
    assert stats["cost_usd"] == 0.006 and stats["model"] == "openai:claude-sonnet-5-5"
