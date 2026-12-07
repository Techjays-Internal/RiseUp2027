"""Harness guards, run through the real LangGraph agent with a scripted fake model (no LLM)."""

import json

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from gst_recon import config
from gst_recon.agent.graph import run


class ScriptedModel(FakeMessagesListChatModel):
    """Replays fixed replies; tool binding is a no-op."""

    def bind_tools(self, tools, **kwargs):
        return self


def ask(name, args, tokens=1000):
    usage = {"input_tokens": tokens, "output_tokens": 0, "total_tokens": tokens}
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"c{id(args)}"}], usage_metadata=usage)


def test_loop_detected_and_stopped(data_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # traces go to tmp_path/runs
    same = [ask("lookup_invoice", {"invoice_no": "HYS/0024"}) for _ in range(5)]
    result = run("loop please", data_dir, verbose=False, model=ScriptedModel(responses=same))
    assert result.answer.startswith("Stopped: loop detected")
    assert len(result.tool_calls) == config.LOOP_LIMIT  # the third identical call never ran
    assert result.stats["model_calls"] == config.LOOP_LIMIT + 1


def test_default_args_count_as_the_same_call(data_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    replies = [
        ask("reconciliation_summary", {}),
        ask("reconciliation_summary", {"offset": 0}),
        ask("reconciliation_summary", {"status": None}),
    ]
    result = run("q", data_dir, verbose=False, model=ScriptedModel(responses=replies))
    assert result.answer.startswith("Stopped: loop detected") and result.stats["model_calls"] == 3


def test_cost_cap_stops_cleanly(data_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "MAX_COST_USD", 0.001)
    monkeypatch.setenv("LLM_PRICE_PER_MTOK", "1,1")  # 1000 tokens = $0.001 per call
    replies = [ask("reconciliation_summary", {}), AIMessage("never reached")]
    result = run("q", data_dir, verbose=False, model=ScriptedModel(responses=replies))
    assert result.answer.startswith("Stopped: this run reached its cost cap of $0.001")
    assert result.stats["model_calls"] == 1 and result.stats["cost_usd"] == 0.001


def test_identical_calls_in_one_message_run_once(data_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    call = {"name": "lookup_invoice", "args": {"invoice_no": "HYS/0024"}}
    batch = AIMessage("", tool_calls=[{**call, "id": f"c{i}"} for i in range(4)])
    result = run("q", data_dir, verbose=False, model=ScriptedModel(responses=[batch, AIMessage("done")]))
    assert result.answer == "done" and len(result.tool_calls) == 1


def test_false_tool_outage_claim_is_corrected_once(data_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    replies = [
        AIMessage("The build_month_end_report tool isn't available, so I did nothing."),
        ask("reconciliation_summary", {}),
        AIMessage("12 invoices need follow-up."),
    ]
    result = run("q", data_dir, verbose=False, model=ScriptedModel(responses=replies))
    assert result.answer == "12 invoices need follow-up." and len(result.tool_calls) == 1
    trace = [json.loads(line) for line in open(result.stats["trace"])]
    assert [e["name"] for e in trace if e["type"] == "guard"] == ["unsupported_failure_claim"]


def test_outage_claim_after_a_real_tool_error_is_left_alone(data_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    replies = [ask("lookup_invoice", {"invoice_no": "ZZZ/9999"}), AIMessage("The lookup returned an error: not found.")]
    result = run("q", data_dir, verbose=False, model=ScriptedModel(responses=replies))
    assert result.answer == "The lookup returned an error: not found." and result.stats["model_calls"] == 2


def test_claim_check_ignores_data_failures():
    from types import SimpleNamespace

    from gst_recon.agent.graph import unsupported_failure_claim
    from gst_recon.agent.toolkit import Toolkit

    clean = SimpleNamespace(errors=0, SPECS=Toolkit.SPECS)
    assert not unsupported_failure_claim("The check tool says the GSTIN failed its checksum.", clean)
    assert unsupported_failure_claim("The send_report call failed.", clean)
    assert not unsupported_failure_claim("The send_report call failed.", SimpleNamespace(errors=1, SPECS=Toolkit.SPECS))
