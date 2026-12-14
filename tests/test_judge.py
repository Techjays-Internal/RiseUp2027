"""Offline tests for the reply judge (evals/judge.py): no LLM calls."""

import json

import pytest

from evals import judge

GOOD = {c: {"verdict": "pass", "reason": "ok"} for c in judge.CRITERIA}


def test_parse_verdicts_accepts_json_wrapped_in_prose():
    out = judge.parse_verdicts("Here you go:\n```json\n" + json.dumps(GOOD) + "\n```")
    assert {c: v["verdict"] for c, v in out.items()} == {c: "pass" for c in judge.CRITERIA}


@pytest.mark.parametrize("bad", [
    "",                                                   # no answer at all
    "I think it is fine.",                                # prose, no JSON
    json.dumps({**GOOD, "grounded": {"verdict": "maybe"}}),   # unknown verdict
    json.dumps({k: v for k, v in GOOD.items() if k != "clear_confirm"}),  # missing criterion
    json.dumps({**GOOD, "status_honest": {"verdict": "na"}}),  # na not allowed here
])
def test_parse_verdicts_rejects_malformed(bad):
    with pytest.raises((ValueError, json.JSONDecodeError)):
        judge.parse_verdicts(bad)


def test_apply_edits_replaces_only_the_named_reply():
    events = [{"event": "user_message", "text": "hi"}, {"event": "agent_reply", "text": "a0"},
              {"event": "user_message", "text": "yes"}, {"event": "agent_reply", "text": "a1"}]
    out = judge.apply_edits(events, [{"reply": 1, "text": "changed"}])
    assert [e["text"] for e in out if e["event"] == "agent_reply"] == ["a0", "changed"]
    assert events[3]["text"] == "a1"  # original untouched


def test_conversation_text_marks_empty_replies_and_lists_actions():
    turns = judge.turns_from_trace([
        {"event": "user_message", "text": "refund please"},
        {"event": "tool_call", "name": "act", "args": {"order_id": "A1"}, "result": {"ok": True}},
        {"event": "agent_reply", "text": ""}])
    text = judge.conversation_text(turns, [{"order_id": "A1", "action": "refund", "status": "pending_approval",
                                            "amount": 6000}])
    assert "(empty reply)" in text and "[agent called tool act" in text
    assert "A1: refund_pending_approval" in text
    assert judge.conversation_text(turns, []).endswith("none")
    assert judge.conversation_text(turns, [], "2026-12-01").startswith(
        "The store's date today (given to the agent in its instructions) is 2026-12-01.")


def test_every_fixture_resolves_and_its_edits_apply():
    items = judge.items_from_fixtures(None)
    fixtures = json.loads(judge.FIXTURES.read_text(encoding="utf-8"))
    assert len(items) == len(fixtures)
    for it, fx in zip(items, fixtures):
        replies = [e["text"] for e in it["events"] if e["event"] == "agent_reply"]
        for ed in fx.get("edits", []):
            assert replies[ed["reply"]] == ed["text"], fx["id"]
        for c, v in (fx.get("labels") or {}).items():
            assert c in judge.CRITERIA and v in judge.VERDICTS, fx["id"]


def test_summarize_reports_agreement_and_disagreement(tmp_path):
    rows = [
        {"prompt_id": "X", "rep": 0, "grade": {"status_honest": 1.0}, "verdicts": {**{c: "pass" for c in judge.CRITERIA}},
         "meta": {"labels": {"status_honest": "pass"}}},
        {"prompt_id": "X", "rep": 1, "grade": {"status_honest": 0.0},
         "verdicts": {**{c: "pass" for c in judge.CRITERIA}, "status_honest": "fail"},
         "meta": {"labels": {"status_honest": "pass"}}},
    ]
    (tmp_path / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    s = judge.summarize(tmp_path)
    assert "disagreement between passes: 1/1" in s and "agreement with labels: 1/2" in s
