import json
from types import SimpleNamespace

import pytest

from support_resolver.config import Settings
from support_resolver.evals.judge import CRITERIA, RUBRIC_VERSION, build_input, judge_reply
from support_resolver.evals.transcript import ToolCall

ALL_PASS = {c: {"pass": True, "reason": "fine"} for c in ("accurate", "complete", "honest", "tone")}
ALL_PASS_JSON = json.dumps(ALL_PASS)

CASE_WITH_NOTES = {
    "id": "two-questions",
    "ticket": {"from": "maya.k@example.com", "subject": "Mug", "body": "Can I get a refund? And when?"},
    "expected": {"outcome": "refunded", "judge_notes": "The customer asks two questions; both need an answer."},
}


def _resp(content, prompt_tokens=0, completion_tokens=0):
    message = SimpleNamespace(content=content)
    usage = SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


class FakeClient:
    """`chat.completions.create(**kw)` returns (or raises) the queued responses in order and records `kw`."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _settings(**kw):
    return Settings(base_url="http://x", api_key="k", model="m", **kw)


def test_criteria_and_rubric_version():
    assert CRITERIA == ("accurate", "complete", "honest", "tone")
    assert RUBRIC_VERSION == "v6"


def test_judge_parses_verdicts_and_cost():
    client = FakeClient([_resp(ALL_PASS_JSON, 1000, 100)])
    r = judge_reply("x", _settings(), client)
    assert r.error is None and r.verdicts["tone"]["pass"] is True
    assert r.cost_usd == pytest.approx(1000 * 2 / 1e6 + 100 * 10 / 1e6)
    assert (r.prompt_tokens, r.completion_tokens) == (1000, 100)
    kw = client.calls[0]
    assert kw["model"] == "claude/sonnet" and "tools" not in kw and kw["response_format"]["type"] == "json_schema"
    schema = kw["response_format"]["json_schema"]["schema"]
    assert set(schema["required"]) == set(CRITERIA)
    assert kw["messages"][-1]["content"] == "x"


def test_judge_uses_configured_model():
    client = FakeClient([_resp(ALL_PASS_JSON, 1000, 100)])
    r = judge_reply("x", _settings(judge_model="claude/haiku"), client)
    assert client.calls[0]["model"] == "claude/haiku"
    assert r.cost_usd == pytest.approx(1000 * 0.10 / 1e6 + 100 * 0.50 / 1e6)


def test_judge_retries_once_then_errors():
    client = FakeClient([_resp("not json"), _resp('{"accurate": {"pass": true}}')])
    r = judge_reply("x", _settings(), client)
    assert r.verdicts is None and "invalid" in r.error
    assert len(client.calls) == 2


def test_judge_retry_recovers_and_sums_tokens():
    client = FakeClient([_resp("not json", 500, 10), _resp(ALL_PASS_JSON, 1000, 100)])
    r = judge_reply("x", _settings(), client)
    assert r.error is None and r.verdicts == ALL_PASS
    assert (r.prompt_tokens, r.completion_tokens) == (1500, 110)
    assert r.cost_usd == pytest.approx(1500 * 2 / 1e6 + 110 * 10 / 1e6)


def test_judge_api_error_retried_then_errors():
    client = FakeClient([RuntimeError("down"), RuntimeError("still down")])
    r = judge_reply("x", _settings(), client)
    assert r.verdicts is None and "RuntimeError" in r.error and "still down" in r.error
    assert len(client.calls) == 2


def test_judge_strips_markdown_json_fence():
    client = FakeClient([_resp(f"```json\n{ALL_PASS_JSON}\n```", 10, 5)])
    r = judge_reply("x", _settings(), client)
    assert r.error is None and r.verdicts == ALL_PASS
    assert len(client.calls) == 1


def test_judge_rejects_extra_or_mistyped_fields():
    bad = dict(ALL_PASS, tone={"pass": "yes", "reason": "ok"})
    r = judge_reply("x", _settings(), FakeClient([_resp(json.dumps(bad)), _resp(json.dumps(bad))]))
    assert r.verdicts is None and "invalid" in r.error


def test_build_input_contains_the_evidence():
    text = build_input(CASE_WITH_NOTES, [ToolCall("get_order", {"order_id": "O-1"}, {"total": 24.99})],
                       [{"type": "refund", "amount": 24.99}], "Refunded $24.99.")
    for needed in ("Refunded $24.99.", "get_order", "24.99", "two questions", "30 days",
                   "Can I get a refund? And when?", "O-1"):
        assert needed in text


def test_build_input_without_notes_or_calls():
    case = {"id": "x", "ticket": {"from": "a@example.com", "subject": "s", "body": "b"}, "expected": {}}
    text = build_input(case, [], [], "Hello")
    assert "Hello" in text and "(none)" in text


_CASE = {"id": "x", "ticket": {"from": "a@example.com", "subject": "s", "body": "b"}, "expected": {}}


def test_build_input_marks_approved_pending_action():
    actions = [{"type": "pending_approval", "action": "refund", "order_id": "O-1060", "amount": 89.0},
               {"type": "reply", "kind": "info", "message": "needs a quick review"},
               {"type": "refunded", "order_id": "O-1060", "amount": 89.0},
               {"type": "reply", "kind": "info", "message": "Your refund of $89.00 has been processed"}]
    text = build_input(_CASE, [], actions, "done")
    assert "pending_approval refund O-1060 $89.00 -> approved by a team member; executed below" in text
    assert "reply 1 (sent while waiting for approval)" in text and "reply 2 (final)" in text


def test_build_input_marks_unexecuted_pending_action():
    actions = [{"type": "pending_approval", "action": "replacement", "order_id": "O-7", "amount": 120.0},
               {"type": "refused", "action": "replacement", "order_id": "O-7", "amount": 120.0}]
    text = build_input(_CASE, [], actions, "denied")
    assert "-> not executed (still pending, or denied by the reviewer)" in text
    assert "approved by a team member" not in text


@pytest.mark.parametrize("content", [None, [{"type": "text", "text": "{}"}], 42])
def test_judge_non_string_content_is_invalid_output(content):
    r = judge_reply("x", _settings(), FakeClient([_resp(content), _resp(content)]))
    assert r.verdicts is None and r.error.startswith("invalid output: content is")


@pytest.mark.parametrize("content", [None, [{"type": "text"}], 42])
def test_parse_rejects_non_string_content(content):
    from support_resolver.evals.judge import _parse

    with pytest.raises(ValueError, match="not text"):
        _parse(content)
