"""Context management: bounded history in state, and a token budget on each family Q&A request."""

import json
import math

from langgraph.checkpoint.memory import MemorySaver

from sukhamano import context, graph, llm, raw_loop, tools
from sukhamano.ladder import WINDOW_DAYS, day_label


def _days(n):
    return [{"day": d, "dose": "taken", "symptoms": []} for d in range(1, n + 1)]


def test_trim_history_keeps_the_last_history_days(monkeypatch):
    history = _days(40) + [{"day": 41, "dose": "unknown", "symptoms": []}]
    assert [d["day"] for d in context.trim_history(history, 40)] == list(range(11, 42))  # default 30, later day kept
    monkeypatch.setenv("SUKHAMANO_HISTORY_DAYS", "20")
    assert len(context.trim_history(_days(40), 40)) == 20
    monkeypatch.setenv("SUKHAMANO_HISTORY_DAYS", "3")  # never below what the ladder and tools read
    assert context.history_days() == context.MIN_HISTORY_DAYS >= max(WINDOW_DAYS, 14)  # 14: get_week_history max


def _run_days(n):
    """n days through the graph: some dizziness, some missed doses, an evening and a week view each day."""
    agent = graph.build(checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "long"}}
    out = []
    for day in range(1, n + 1):
        if day % 5 == 0:
            event = ("text", "feeling dizzy today")
        elif day % 7 == 3:
            event = ("button", "not_yet")
        else:
            event = ("button", "taken")
        for kind, text in [event, ("evening", ""), ("family_reply", "this week")]:
            r = agent.invoke({"event": {"kind": kind, "text": text, "day": day}}, cfg)
            out.append((r["decision"], r["reason"], [m["text"] for m in r["sent"]]))
    return out, agent.get_state(cfg).values


def test_long_run_keeps_history_bounded_and_decisions_unchanged(monkeypatch):
    monkeypatch.setattr(graph.whatsapp, "send", lambda *a, **k: None)
    monkeypatch.setenv("SUKHAMANO_HISTORY_DAYS", "10000")
    untrimmed, full = _run_days(60)
    monkeypatch.setenv("SUKHAMANO_HISTORY_DAYS", "14")  # the most aggressive trimming allowed
    trimmed, kept = _run_days(60)
    assert len(full["history"]) == 60 and [d["day"] for d in kept["history"]] == list(range(47, 61))
    assert trimmed == untrimmed  # ladder decisions, evening summaries and the family week view
    assert {d for d, *_ in trimmed} >= {"alert_family", "follow_up", "all_good", "evening_summary"}


def _qa(*results):
    """system, question, then (tool call, tool result) pairs."""
    msgs = [{"role": "system", "content": "S" * 400}, {"role": "user", "content": "How was her fortnight?"}]
    for i, (name, content) in enumerate(results):
        msgs.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": "{}"}}]})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": content})
    return msgs


WEEK = {"history": [{"day": d, "dose": "missed" if d % 3 else "taken", "symptoms": ["dizziness", "pain"]}
                    for d in range(1, 31)]}


def _est(msgs):
    """The calibrated estimate fit() compares with the budget."""
    return context.calibrate(context.estimate_tokens(msgs, tools.SPECS))


def test_estimate_is_chars_over_four_rounded_up():
    msgs = [{"role": "user", "content": "x" * 101}]
    text = json.dumps({"messages": msgs, "tools": tools.SPECS}, ensure_ascii=False)
    assert context.estimate_tokens(msgs, tools.SPECS) == math.ceil(len(text) / 4)
    assert context.estimate_tokens(msgs) < context.estimate_tokens(msgs, tools.SPECS)


def test_within_budget_is_left_alone_and_traced(tmp_path):
    msgs = _qa(("get_alerts", '{"alerted_about": []}'))
    out, fits = context.fit(msgs, tools.SPECS)
    assert fits and out == msgs
    line = json.loads((tmp_path / "trace.jsonl").read_text().splitlines()[-1])
    assert line["step"] == "context" and line["budget"] == 2752 and line["reduced"] is False
    assert line["raw_tokens"] == line["raw_after"] == context.estimate_tokens(msgs, tools.SPECS)
    assert line["estimated_tokens"] == line["tokens_after"] == _est(msgs)  # raw and calibrated, both traced


def test_reduction_shortens_oldest_result_and_keeps_latest(monkeypatch, tmp_path):
    week = tools.run("get_week_history", {"days": 14}, WEEK, 30)
    latest = tools.run("get_week_history", {"days": 7}, WEEK, 30)
    msgs = _qa(("get_week_history", week), ("get_alerts", week), ("get_week_history", latest))
    full = _est(msgs)
    monkeypatch.setenv("SUKHAMANO_QA_TOKEN_BUDGET", str(full - 200))
    out, fits = context.fit(msgs, tools.SPECS)
    assert fits and _est(out) <= full - 200
    assert out[:2] == msgs[:2] and out[-1] == msgs[-1]  # system, question, latest result untouched
    first = json.loads(out[3]["content"])  # the oldest result is shortened, still valid JSON
    assert first["truncated"] is True and 1 <= len(first["days"]) < 14
    assert first["days"] == json.loads(week)["days"][-len(first["days"]):]  # most recent days kept
    assert out[5] == msgs[5]  # the next-oldest is only touched if still needed
    assert msgs[3]["content"] == week  # the caller's list is not changed
    line = json.loads((tmp_path / "trace.jsonl").read_text().splitlines()[-1])
    assert line["reduced"] is True and line["fits"] is True and line["tokens_after"] < line["estimated_tokens"]
    assert line["raw_after"] < line["raw_tokens"]


def test_reduction_can_leave_an_old_result_out_entirely(monkeypatch):
    week = tools.run("get_week_history", {"days": 14}, WEEK, 30)
    msgs = _qa(("get_week_history", week), ("get_alerts", "not json " * 60), ("get_day", '{"day": "Thu"}'))
    base = _est(_qa(("x", "{}"), ("x", "{}"), ("get_day", '{"day": "Thu"}')))
    monkeypatch.setenv("SUKHAMANO_QA_TOKEN_BUDGET", str(base + 80))
    out, fits = context.fit(msgs, tools.SPECS)
    assert fits
    assert json.loads(out[3]["content"]) == context.OMITTED and json.loads(out[5]["content"]) == context.OMITTED
    assert out[-1] == msgs[-1]


def test_over_budget_stops_without_a_model_call(monkeypatch, tmp_path):
    sent, calls = [], []
    monkeypatch.setattr(graph.whatsapp, "send", lambda to, text, buttons=None: sent.append(text))
    monkeypatch.setattr(llm, "chat", lambda *a, **k: calls.append(1))
    monkeypatch.setenv("SUKHAMANO_QA_TOKEN_BUDGET", "100")  # less than the system prompt and tool specs
    agent = graph.build(checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "qa"}}
    agent.update_state(cfg, WEEK, as_node="act")
    out = agent.invoke({"event": {"kind": "family_question", "text": "How was the month?", "day": 30}}, cfg)
    assert calls == [] and out["reason"] == "context_budget after 0 model call(s)"
    assert out["decision"] == "family_answer_stopped"
    assert sent[0].startswith("💬 Sorry, that needs more of Amma's record")
    lines = [json.loads(x) for x in (tmp_path / "trace.jsonl").read_text().splitlines()]
    assert [x for x in lines if x["step"] == "context"][-1]["fits"] is False


def test_graph_reduces_before_the_next_model_call(monkeypatch):
    seen = []

    def model(messages, tools=None, **_):
        seen.append([m["content"] for m in messages or [] if m["role"] == "tool"])
        if len(seen) == 1:
            return {"content": "", "tool_calls": [{"id": "a", "type": "function", "function": {
                "name": "get_week_history", "arguments": '{"days": 14}'}}]}
        if len(seen) == 2:
            return {"content": "", "tool_calls": [{"id": "b", "type": "function", "function": {
                "name": "get_day", "arguments": '{"day": "today"}'}}]}
        return {"content": "She missed most doses."}

    monkeypatch.setattr(graph.whatsapp, "send", lambda *a, **k: None)
    monkeypatch.setattr(llm, "chat", model)
    agent = graph.build(checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "qa"}}
    agent.update_state(cfg, WEEK, as_node="act")
    second_call = graph.qa_start({"event": {"text": "Fortnight?"}})["qa_messages"] + [
        {"role": "assistant", "content": "", "tool_calls": model(None)["tool_calls"]},
        {"role": "tool", "tool_call_id": "a", "content": tools.run("get_week_history", {"days": 14}, WEEK, 30)}]
    seen.clear()
    budget = _est(second_call) + 25  # fits the week result, not with a day too
    monkeypatch.setenv("SUKHAMANO_QA_TOKEN_BUDGET", str(budget))
    out = agent.invoke({"event": {"kind": "family_question", "text": "Fortnight?", "day": 30}}, cfg)
    assert out["sent"][0]["text"] == "💬 She missed most doses." and out["reason"] == "3 model call(s)"
    assert json.loads(seen[2][0])["truncated"] is True and json.loads(seen[2][1])["day"] == day_label(30)


# Measured pairs from demo/trace-eval-qa.jsonl: (raw chars/4 estimate, prompt_tokens the claude command billed).
MEASURED = [(380, 1926), (383, 1931), (392, 1937), (455, 2007), (462, 2022), (532, 2095), (536, 2147),
            (539, 2148), (609, 2233)]


def test_calibration_matches_the_billed_prompt_tokens():
    assert context.calibrate(0) == context.OVERHEAD == 1420
    assert context.calibrate(3) == 1424 and context.calibrate(609) == 2232  # ceil(raw * 4/3) + 1420
    for raw, billed in MEASURED:
        assert abs(context.calibrate(raw) - billed) <= 40  # the raw estimate alone was 3.7-5x low
        assert billed / raw > 3.5


FORTNIGHT = {"history": [{"day": d, "dose": "missed" if d % 3 == 0 else "taken",
                          "symptoms": ["dizziness", "pain"]} for d in range(1, 31)]}  # 2 symptoms a day: worst case
LONG_Q = "Give me a full day-by-day account of Amma's last two weeks, then check Thursday and Wednesday again in detail"


def _long_run(n_days):
    """System, the long question, then a 14-day history and n_days get_day lookups, as the loops build it."""
    msgs = [{"role": "system", "content": graph.QA_SYSTEM.format(elder="Amma")}, {"role": "user", "content": LONG_Q}]
    for i, (name, args) in enumerate([("get_week_history", {"days": 14}), ("get_day", {"day": "Thu"}),
                                      ("get_day", {"day": "Wed"})][:1 + n_days]):
        msgs.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": tools.run(name, args, FORTNIGHT, 30)})
    return msgs


def test_default_budget_fits_normal_questions_and_trims_a_long_run():
    assert context.qa_budget() == context.DEFAULT_BUDGET == 2752
    assert max(billed for _, billed in MEASURED) < 2752  # every normal eval question
    one_lookup = _long_run(0)  # the largest single lookup: 14 days, 2 symptoms a day
    out, fits = context.fit(one_lookup, tools.SPECS)
    assert fits and out == one_lookup
    long = _long_run(2)  # 14 days, then Thursday and Wednesday: the request before the fourth model call
    assert _est(long) > 2752
    out, fits = context.fit(long, tools.SPECS)
    assert fits and json.loads(out[3]["content"])["truncated"] is True and out[-4:] == long[-4:]


def _scripted_chat(seen):
    """A model that asks for 14 days, then Thursday, then Wednesday, then answers."""
    script = [("get_week_history", '{"days": 14}'), ("get_day", '{"day": "Thu"}'), ("get_day", '{"day": "Wed"}')]

    def chat(messages, tools=None, **_):
        seen.append([dict(m) for m in messages])
        if len(seen) <= len(script):
            name, args = script[len(seen) - 1]
            return {"content": "", "tool_calls": [{"id": f"t{len(seen)}", "type": "function",
                                                   "function": {"name": name, "arguments": args}}]}
        return {"content": "She missed a dose every third day and felt dizzy most days."}
    return chat


def test_raw_loop_trims_before_the_model_call(tmp_path):
    seen = []
    answer, steps = raw_loop.answer(LONG_Q, FORTNIGHT, today=30, chat=_scripted_chat(seen))
    assert steps == 4 and answer.startswith("She missed a dose")
    week = json.loads(seen[3][3]["content"])  # the fourth call sees the oldest result shortened
    assert week["truncated"] is True and 1 <= len(week["days"]) < 14
    assert seen[3][-1]["content"] == tools.run("get_day", {"day": "Wed"}, FORTNIGHT, 30)  # latest untouched
    lines = [json.loads(x) for x in (tmp_path / "trace.jsonl").read_text().splitlines()]
    ctx = [x for x in lines if x["step"] == "context"]
    assert [x["name"] for x in ctx] == ["raw_step"] * 4
    # 14 days with 2 symptoms each, then Thursday still fits (2698 of 2752); Wednesday tips it over (2806)
    assert [x["reduced"] for x in ctx] == [False, False, False, True] and all(x["fits"] for x in ctx)


def test_raw_loop_stops_over_budget_without_a_model_call(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setenv("SUKHAMANO_QA_TOKEN_BUDGET", "100")
    answer, steps = raw_loop.answer("How was the month?", FORTNIGHT, today=30, chat=_scripted_chat(seen))
    assert seen == [] and steps == 0 and answer == raw_loop.STOPPED.format(elder="Amma")
    lines = [json.loads(x) for x in (tmp_path / "trace.jsonl").read_text().splitlines()]
    assert lines[-1]["name"] == "raw_stopped" and lines[-1]["reason"] == "context_budget after 0 model call(s)"


def test_a_parallel_batch_over_budget_shortens_its_day_list_only():
    msgs = _long_run(0)[:2]  # system and question, then one turn asking for four lookups at once
    calls = [("get_week_history", {"days": 14}), ("get_day", {"day": "Thu"}), ("get_day", {"day": "Wed"}),
             ("get_alerts", {})]
    msgs.append({"role": "assistant", "content": "", "tool_calls": [
        {"id": f"p{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
        for i, (n, a) in enumerate(calls)]})
    msgs += [{"role": "tool", "tool_call_id": f"p{i}", "content": tools.run(n, a, FORTNIGHT, 30)}
             for i, (n, a) in enumerate(calls)]
    assert _est(msgs) > context.qa_budget()
    out, fits = context.fit(msgs, tools.SPECS)
    week = json.loads(out[3]["content"])
    assert fits and week["truncated"] is True and 1 <= len(week["days"]) < 14
    assert week["days"] == json.loads(msgs[3]["content"])["days"][-len(week["days"]):]  # newest days kept
    assert out[4:] == msgs[4:]  # the day and alert results are untouched


def test_a_latest_result_is_never_left_out(monkeypatch):
    msgs = _qa(("get_alerts", "not json " * 300))
    monkeypatch.setenv("SUKHAMANO_QA_TOKEN_BUDGET", str(_est(msgs) - 1))
    out, fits = context.fit(msgs, tools.SPECS)
    assert not fits and out == msgs  # nothing it may shorten: stop rather than drop what was just asked
