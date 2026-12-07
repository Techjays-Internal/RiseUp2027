"""M07-T05: the D-07 model adapter ``telltale_core.llm`` (claude-code/<model> and LiteLLM)."""

from __future__ import annotations

import builtins
import json
import sys
import types

import pytest

from telltale_core import llm

SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}}


def test_command_flags() -> None:
    cmd = llm.claude_code_command("claude-code/sonnet", SCHEMA, "sys", 0.5, binary="claude")
    assert cmd[:6] == ["claude", "-p", "--output-format", "json", "--model", "sonnet"]
    assert cmd[cmd.index("--tools") + 1] == "" and "--no-session-persistence" in cmd
    assert json.loads(cmd[cmd.index("--json-schema") + 1]) == SCHEMA
    assert cmd[cmd.index("--system-prompt") + 1] == "sys"
    assert cmd[cmd.index("--max-budget-usd") + 1] == "0.5000"
    assert "--json-schema" not in llm.claude_code_command("claude-code/haiku")


def test_claude_code_result_parsed(fake_claude) -> None:
    prompt = 'Name these.\n<repo_data>\n{"agent": "a", "endpoints": []}\n</repo_data>\n'
    res = llm.complete("claude-code/sonnet", prompt, SCHEMA, system="s", timeout_s=30)
    assert res.provider == "claude-code" and res.parsed == {"endpoints": []}
    assert (res.input_tokens, res.output_tokens, res.cost_usd) == (150, 40, 0.0012)
    assert fake_claude.requests[0]["stdin"] == prompt  # prompt goes through stdin


def test_claude_code_text_result_without_structured_output(fake_claude) -> None:
    fake_claude.mode("invalid")
    res = llm.complete("claude-code/sonnet", "hi", SCHEMA)
    assert res.parsed is None and "support agent" in res.text


def test_claude_code_errors(fake_claude) -> None:
    fake_claude.mode("fail")
    with pytest.raises(llm.LLMCallFailed, match="exited with code 1") as exc:
        llm.complete("claude-code/sonnet", "hi")
    assert exc.value.hint and "claude" in exc.value.hint
    fake_claude.mode("sleep")
    with pytest.raises(llm.LLMTimeout):
        llm.complete("claude-code/sonnet", "hi", timeout_s=0.5)


def test_claude_code_not_installed(no_claude) -> None:
    with pytest.raises(llm.LLMUnavailable, match="not found on PATH") as exc:
        llm.complete("claude-code/sonnet", "hi")
    assert "npm install -g @anthropic-ai/claude-code" in exc.value.hint


def test_no_model() -> None:
    with pytest.raises(llm.LLMError, match="no model configured"):
        llm.complete("", "hi")


def test_litellm_missing_is_clear(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def fake_import(name, *a, **kw):
        if name == "litellm":
            raise ImportError("no litellm")
        return real_import(name, *a, **kw)

    monkeypatch.delitem(sys.modules, "litellm", raising=False)
    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(llm.LLMUnavailable, match="LiteLLM is not installed") as exc:
        llm.complete("openai/gpt-4o-mini", "hi")
    assert "uv add litellm" in exc.value.hint


def test_litellm_route(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = {}

    def completion(**kw):
        seen.update(kw)
        msg = types.SimpleNamespace(content='```json\n{"x": 1}\n```')
        return types.SimpleNamespace(
            choices=[types.SimpleNamespace(message=msg)],
            usage=types.SimpleNamespace(prompt_tokens=7, completion_tokens=3),
        )

    fake = types.ModuleType("litellm")
    fake.completion = completion
    fake.completion_cost = lambda completion_response: 0.002
    monkeypatch.setitem(sys.modules, "litellm", fake)
    res = llm.complete("openai/gpt-4o-mini", "hi", SCHEMA, system="s", timeout_s=9)
    assert res.provider == "litellm" and res.parsed == {"x": 1}
    assert (res.input_tokens, res.output_tokens, res.cost_usd) == (7, 3, 0.002)
    assert seen["timeout"] == 9 and seen["messages"][0] == {"role": "system", "content": "s"}
    assert seen["response_format"]["json_schema"]["schema"] == SCHEMA

    def broken(**kw):
        raise RuntimeError("provider exploded")

    fake.completion = broken
    with pytest.raises(llm.LLMCallFailed, match="provider exploded"):
        llm.complete("openai/gpt-4o-mini", "hi")


def test_parse_json() -> None:
    assert llm.parse_json('{"a": 1}') == {"a": 1}
    assert llm.parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert llm.parse_json("nope") is None
