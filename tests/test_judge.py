"""Offline tests for the LLM judge: output parsing, prompt contents and agreement maths (no model calls)."""
from types import SimpleNamespace as NS

from evals.judge import agreement, judge_answer, judge_reason, parse_verdict


def _client(reply: str, seen: list):
    def create(**kw):
        seen.append(kw)
        return NS(choices=[NS(message=NS(content=reply))], usage=NS(prompt_tokens=100, completion_tokens=20))
    return NS(chat=NS(completions=NS(create=create)))


def test_parse_verdict_plain_and_fenced_json():
    assert parse_verdict('{"verdict": "pass", "why": "ok"}') == {"verdict": "pass", "why": "ok"}
    assert parse_verdict('Sure:\n```json\n{"verdict": "FAIL", "why": "invented"}\n```') == {
        "verdict": "fail", "why": "invented"}


def test_parse_verdict_garbage_is_an_error_not_a_pass():
    assert parse_verdict("looks fine to me")["verdict"] == "error"
    assert parse_verdict('{"verdict": "maybe"}')["verdict"] == "error"


def test_judge_reason_sends_notes_and_reason_and_returns_verdict():
    seen = []
    decision = {"key": "paywallCta", "old": "Start free trial", "new": "Try 7 days free",
                "reason": "Users asked for it in research", "source_quote": "the CTA should say Try 7 days free"}
    v = judge_reason("- Rahul: the CTA should say Try 7 days free", decision, client=_client(
        '{"verdict": "fail", "why": "research is not in the notes"}', seen), model="claude")
    assert v["verdict"] == "fail" and v["why"] == "research is not in the notes"
    prompt = seen[0]["messages"][-1]["content"]
    assert "Users asked for it in research" in prompt and "Rahul: the CTA should say" in prompt
    assert seen[0]["model"] == "claude"


def test_judge_answer_sends_question_log_and_answer():
    seen = []
    v = judge_answer("Why X?", '{"id": "D-0003"}', "Because of D-0003.", client=_client('{"verdict": "pass", "why": "ok"}', seen),
                     model="claude/haiku")
    prompt = seen[0]["messages"][-1]["content"]
    assert v["verdict"] == "pass" and "Why X?" in prompt and "D-0003" in prompt and "Because of D-0003." in prompt


def test_agreement_counts_matches_and_confusion():
    labels = ["pass", "pass", "fail", "fail", "fail"]
    preds = ["pass", "fail", "fail", "fail", "pass"]
    a = agreement(labels, preds)
    assert a["n"] == 5 and a["agree"] == 3 and a["accuracy"] == 0.6
    # rows = human label, columns = judge
    assert a["confusion"] == {"pass": {"pass": 1, "fail": 1}, "fail": {"pass": 1, "fail": 2}}
    # the costly mistake: the judge passes something a human failed
    assert a["false_pass"] == 1


def test_judge_sees_the_tool_results_the_agent_saw():
    # Week 3 finding: without the agent's tool results the judge failed true facts ("reverts D-0003", line numbers).
    seen = []
    judge_reason("- Rahul: back to Welcome", {"reason": "Reverts D-0003."}, client=_client('{"verdict": "pass"}', seen),
                 model="m", evidence='key_history -> {"reverts": "D-0003"}')
    judge_answer("Why?", "{}", "Line 5.", client=_client('{"verdict": "pass"}', seen), model="m",
                 evidence='find_text -> {"line": 5}')
    assert 'key_history -> {"reverts": "D-0003"}' in seen[0]["messages"][-1]["content"]
    assert 'find_text -> {"line": 5}' in seen[1]["messages"][-1]["content"]
