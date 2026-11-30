"""CLI error UX and LLM client robustness (fake local HTTP server; never touches the real gateway)."""
from __future__ import annotations

import dataclasses
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import BaseModel
from typer.testing import CliRunner

from verdictiq.cli import app
from verdictiq.config import get_settings
from verdictiq.llm import LLMBudgetExceeded, LLMError, LLMUnavailable, MockLLM, SubAPILLM
from verdictiq.trace import Tracer

runner = CliRunner()


class Out(BaseModel):
    explanation: str


def _completion(content):
    return {"id": "x", "object": "chat.completion", "created": 0, "model": "fake",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


GOOD = _completion(json.dumps({"explanation": "ok"}))


@pytest.fixture
def fake_server():
    """Start a fake OpenAI-compatible server; `script` is a list of (status, body_bytes|dict, headers, delay)."""
    state: dict = {"script": [], "bodies": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            state["bodies"].append(json.loads(self.rfile.read(n) or b"{}"))
            status, body, headers, delay = state["script"].pop(0) if state["script"] else (200, GOOD, {}, 0)
            if delay:
                time.sleep(delay)
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{srv.server_address[1]}/v1"
    yield state
    srv.shutdown()
    srv.server_close()


def _client(url, **overrides):
    s = dataclasses.replace(get_settings("subapi"), base_url=url, api_key="test", **overrides)
    return SubAPILLM(s)


def _call(llm, tracer=None):
    return llm.complete_json(system="s", user="{}", schema=Out, purpose="report", node="report",
                             tracer=tracer or Tracer(write=False))


def test_timeout_is_llm_error_not_unavailable(fake_server):
    fake_server["script"] = [(200, GOOD, {}, 2.0)]
    with pytest.raises(LLMError) as ei:
        _call(_client(fake_server["url"], timeout_s=0.5))
    assert not isinstance(ei.value, LLMUnavailable)
    assert "timed out" in str(ei.value)


def test_unreachable_is_llm_unavailable():
    with pytest.raises(LLMUnavailable):
        _call(_client("http://127.0.0.1:9/v1", timeout_s=2))


@pytest.mark.parametrize("body", [
    b"<html>gateway error</html>",
    {"id": "x", "object": "chat.completion", "created": 0, "model": "f", "choices": []},
    _completion(None),
])
def test_malformed_replies_raise_llm_error(fake_server, body):
    fake_server["script"] = [(200, body, {}, 0)]
    with pytest.raises(LLMError) as ei:
        _call(_client(fake_server["url"]))
    assert "malformed" in str(ei.value)


def test_429_then_200_succeeds_and_is_traced(fake_server, monkeypatch):
    monkeypatch.setattr("verdictiq.llm.time.sleep", lambda s: None)
    fake_server["script"] = [(429, {"error": {"message": "slow down"}}, {"Retry-After": "1"}, 0), (200, GOOD, {}, 0)]
    tracer = Tracer(write=False)
    out = _call(_client(fake_server["url"]), tracer)
    assert out.explanation == "ok"
    retries = [e for e in tracer.events if e.kind == "error" and e.name == "rate_limited"]
    assert len(retries) == 1 and retries[0].meta["retry_after"] == 1.0
    assert tracer.llm_calls == 1


def test_request_body_has_only_allowed_fields(fake_server):
    _call(_client(fake_server["url"]))
    assert set(fake_server["bodies"][0]) == {"model", "messages", "response_format"}


def test_budget_exceeded_before_request(fake_server):
    llm = _client(fake_server["url"], max_llm_calls=2)
    _call(llm)
    _call(llm)
    assert llm.calls_made == 2
    with pytest.raises(LLMBudgetExceeded):
        _call(llm)
    assert len(fake_server["bodies"]) == 2  # third call never sent
    llm.reset_budget()
    assert llm.calls_made == 0
    _call(llm)


def test_mock_flag():
    assert MockLLM(get_settings("mock")).is_mock is True
    assert SubAPILLM.is_mock is False


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("VERDICTIQ_LLM_TIMEOUT_S", "7")
    monkeypatch.setenv("VERDICTIQ_MAX_LLM_CALLS", "3")
    s = get_settings("mock")
    assert s.timeout_s == 7.0 and s.max_llm_calls == 3


@pytest.mark.parametrize("args, needle", [
    (["run", "--case", "case_04", "--llm", "mock", "--pack", "nope"], "Unknown pack 'nope'"),
    (["run", "--case", "case_999", "--llm", "mock"], "Case 'case_999' not found"),
    (["run", "--case", "case_04", "--llm", "gpt"], "Unknown --llm 'gpt'"),
    (["show-trace", "does_not_exist.jsonl"], "Trace file not found"),
    (["eval", "--llm", "mock", "--suite", "bogus"], "Unknown --suite"),
])
def test_cli_user_errors_exit_2_without_traceback(args, needle):
    res = runner.invoke(app, args)
    assert res.exit_code == 2, res.output
    assert needle in res.output
    assert "Traceback" not in res.output
    assert not isinstance(res.exception, Exception) or isinstance(res.exception, SystemExit)


def test_cli_bad_case_data_exit_4(tmp_path):
    (tmp_path / "invoice.json").write_text("{not json", encoding="utf-8")
    res = runner.invoke(app, ["run", "--case", str(tmp_path), "--llm", "mock"])
    assert res.exit_code == 4, res.output
    assert "Cannot load case" in res.output and "Traceback" not in res.output


def test_cli_run_mock_ok_and_show_trace_from_repo_relative_path(monkeypatch, tmp_path):
    res = runner.invoke(app, ["run", "--case", "case_04", "--llm", "mock"])
    assert res.exit_code == 0, res.output
    line = next(ln for ln in res.output.splitlines() if "runs/" in ln)
    rel = line[line.index("runs/"):].split()[0].rstrip("│").strip()
    monkeypatch.chdir(tmp_path)  # a different cwd must still resolve runs/<file>
    res2 = runner.invoke(app, ["show-trace", rel])
    assert res2.exit_code == 0, res2.output
