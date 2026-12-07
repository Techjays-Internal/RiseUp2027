"""Week 2 harness checks: gateway pre-flight and tool listing. No model calls, no tokens."""

import socket

import pytest

from cia import config
from cia.__main__ import main
from cia.llm import gateway_problem
from cia.tools import TOOLS

CLOSED = "http://127.0.0.1:9/v1"  # nothing listens on port 9


@pytest.fixture(autouse=True)
def _no_trace_files(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path / "traces")


# ------------------------------------------------------------------ gateway pre-flight
def test_gateway_down_gives_fix_hint(monkeypatch):
    monkeypatch.setattr(config, "LLM_BASE_URL", CLOSED)
    problem = gateway_problem(timeout_s=1)
    assert problem and "not reachable" in problem and "npm start" in problem


def test_gateway_up_is_ok(monkeypatch):
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        monkeypatch.setattr(config, "LLM_BASE_URL", f"http://127.0.0.1:{server.getsockname()[1]}/v1")
        assert gateway_problem(timeout_s=1) is None


def test_run_stops_early_with_hint_when_gateway_down(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(config, "LLM_BASE_URL", CLOSED)
    notice = config.NOTICES_DIR / "payment-api-retirement.md"
    assert main(["run", str(notice)]) == 2
    out = capsys.readouterr().out
    assert "not reachable" in out and "npm start" in out
    assert not (tmp_path / "traces").exists(), "no run should start, so no trace is written"


def test_eval_stops_early_with_hint_when_gateway_down(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(config, "LLM_BASE_URL", CLOSED)
    monkeypatch.setattr(config, "EVALS_DIR", tmp_path)  # keep the real evals/results folder untouched
    assert main(["eval", "--case", "pay-01"]) == 2
    assert "not reachable" in capsys.readouterr().out


# ------------------------------------------------------------------ tools in one visible place
def test_tools_command_lists_every_tool_with_args(capsys):
    assert main(["tools"]) == 0
    out = capsys.readouterr().out
    for name in TOOLS:
        assert name in out
    assert '"project": "string"' in out and '"start_line": "integer = 1"' in out


# ------------------------------------------------------------------ cost per step and per run
def test_cost_is_logged_per_step_and_summed_per_run(monkeypatch):
    from cia.tracing import Tracer, cost_usd
    monkeypatch.setattr(config, "PRICE_IN_PER_MTOK", 2.0)
    monkeypatch.setattr(config, "PRICE_OUT_PER_MTOK", 10.0)
    assert cost_usd(1_000_000, 0) == 2.0 and cost_usd(0, 1_000_000) == 10.0
    t = Tracer("graph", "notice.md")
    t.log("judge", "llm", tokens_in=3000, tokens_out=500)   # 0.006 + 0.005
    t.log("judge", "llm", tokens_in=1000, tokens_out=100)   # 0.002 + 0.001
    t.log("scan", "tool")                                   # tools cost nothing
    assert t.events[0]["cost_usd"] == 0.011 and t.events[2]["cost_usd"] == 0
    assert t.summary()["cost_usd"] == 0.014
