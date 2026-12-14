"""Week 2 Tuesday: tool hardening. No API key needed."""
import json
import pathlib
from datetime import datetime, timedelta

import duckdb
import pytest

from agent.store import LogStore, open_logs
from agent.tools import ToolBox
from agent.untrusted import unwrap

CASES = pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "dev"


def box(case: str = "03_sqli_single_a"):
    key = json.loads((CASES / case / "answer.json").read_text())
    store = LogStore.from_parquet(CASES / case / "window.parquet")
    p = key["period"]
    return ToolBox(store, datetime.fromisoformat(p["start"]), datetime.fromisoformat(p["end"])), key


def is_error(out) -> bool:
    return isinstance(out, dict) and "error" in out and "hint" in out


# ---- G1: unknown argument names are errors, not silently dropped ----------------------------

@pytest.mark.parametrize("tool,args", [
    ("query_logs", {"path": "union"}),
    ("query_logs", {"ip": "1.2.3.4", "user_agent": "x"}),
    ("log_stats", {"limit": 5}),
    ("match_signatures", {"ips": ["1.2.3.4"]}),
    ("decode_payload", {"payload": "a", "extra": 1}),
])
def test_unknown_arguments_are_rejected_and_name_the_valid_fields(tool, args):
    out = box()[0].call(tool, args)
    assert is_error(out)
    bad = next(k for k in args if k not in {"payload", "ip"})
    assert bad in out["error"]
    assert "valid" in out["hint"].lower() or "fields" in out["hint"].lower()


# ---- G2: arguments that are JSON but not an object -------------------------------------------

@pytest.mark.parametrize("raw", ["[1, 2]", "42", '"text"', "null-ish", [1, 2], 7])
def test_non_object_arguments_return_an_error(raw):
    out = box()[0].call("query_logs", raw)
    assert is_error(out)


def test_null_and_empty_arguments_mean_no_filters():
    tb, _ = box()
    assert "error" not in tb.call("log_stats", None)
    assert "error" not in tb.call("log_stats", "")
    assert "error" not in tb.call("log_stats", "null")


# ---- G3/G4: timestamps ---------------------------------------------------------------------

def test_naive_timestamp_is_read_as_utc():
    tb, _ = box()
    naive = (tb.p0 + timedelta(minutes=1)).replace(tzinfo=None).isoformat()
    out = tb.call("log_stats", {"start": naive})
    assert "error" not in out, out


def test_times_outside_the_window_are_rejected_with_the_window_in_the_message():
    tb, _ = box()
    before = (tb.p0 - timedelta(days=1)).isoformat()
    after = (tb.p1 + timedelta(days=1)).isoformat()
    for tool in ("log_stats", "query_logs", "match_signatures"):
        for args in ({"start": before}, {"end": after}):
            out = tb.call(tool, args)
            assert is_error(out), (tool, args, out)
            assert tb.p0.isoformat() in out["hint"] and tb.p1.isoformat() in out["hint"]


def test_times_exactly_on_the_window_edges_are_allowed():
    tb, _ = box()
    assert "error" not in tb.call("log_stats", {"start": tb.p0.isoformat(), "end": tb.p1.isoformat()})


# ---- G5: field checks ------------------------------------------------------------------------

@pytest.mark.parametrize("args", [
    {"ip": "not an ip"}, {"ip": "999.1.1.1"}, {"status": 99999}, {"status": 42}, {"method": "GET; DROP"},
    {"method": "X" * 40}, {"offset": 10**12}, {"path_contains": "a" * 500},
])
def test_query_logs_rejects_junk_filters(args):
    assert is_error(box()[0].call("query_logs", args))


def test_valid_filters_still_work():
    tb, key = box()
    ip = key["attacker_ips"][0]
    out = tb.call("query_logs", {"ip": ip, "status": 200, "method": "get", "limit": 5})
    assert "error" not in out
    assert "error" not in tb.call("query_logs", {"ip": "2001:db8::1"})  # IPv6 is a valid IP


def test_match_signatures_request_ids_items_are_bounded():
    tb, _ = box()
    assert is_error(tb.call("match_signatures", {"request_ids": ["x" * 500]}))
    assert is_error(tb.call("match_signatures", {"ip": "nope"}))


# ---- empty results carry a hint -------------------------------------------------------------

def test_empty_results_say_what_to_try_next():
    tb, _ = box()
    out = tb.call("query_logs", {"ip": "1.2.3.4"})
    assert out["total_matches"] == 0 and out.get("hint")
    out = tb.call("query_logs", {"offset": 100000})
    assert out["returned"] == 0 and out["total_matches"] > 0 and "offset" in out.get("hint", "")
    tb, _ = box("12_empty_window")
    assert tb.call("match_signatures", {}).get("hint")


# ---- G6: read-only store ---------------------------------------------------------------------

from agent.store import StoreError, ToolTimeout  # noqa: E402


@pytest.mark.parametrize("sql", [
    "DROP VIEW requests", "COPY requests TO '/tmp/x.csv'", "INSTALL httpfs", "SET threads=1",
    "CREATE TABLE t AS SELECT 1", "SELECT 1; DROP VIEW requests", "  -- hi\n DELETE FROM requests",
    "ATTACH '/tmp/evil.db'", "PRAGMA database_list",
])
def test_store_refuses_anything_but_one_select(sql):
    tb, _ = box()
    with pytest.raises(StoreError):
        tb.store.rows(sql)
    with pytest.raises(StoreError):
        tb.store.columns(sql)
    assert tb.store.one("SELECT count(*) FROM requests")[0] > 0   # view intact


def test_store_configuration_is_locked():
    tb, _ = box()
    with pytest.raises(duckdb.Error):
        tb.store.con.execute("SET enable_external_access=true")
    with pytest.raises(duckdb.Error):
        tb.store.con.execute("SET lock_configuration=false")


def test_select_and_with_still_work_with_params():
    tb, _ = box()
    assert tb.store.rows("WITH x AS (SELECT 1 a) SELECT a FROM x") == [(1,)]
    assert tb.store.rows("select count(*) from requests where status >= ?", [0])


# ---- G7: tool timeout ------------------------------------------------------------------------

def test_slow_query_is_interrupted_and_reported(monkeypatch):
    tb, _ = box()
    monkeypatch.setattr("agent.store.TOOL_TIMEOUT_S", 0.2)
    slow = "SELECT count(*) FROM range(100000000000) a, range(1000) b WHERE a.range + b.range < 0"
    with pytest.raises(ToolTimeout):
        tb.store.rows(slow)
    assert tb.store.one("SELECT count(*) FROM requests")[0] > 0   # connection still usable


def test_tool_call_turns_a_timeout_into_an_error_the_model_can_act_on(monkeypatch):
    tb, _ = box()

    def boom(*a, **k):
        raise ToolTimeout("query timed out after 10s")
    monkeypatch.setattr(tb.store, "rows", boom)
    out = tb.call("log_stats", {})
    assert is_error(out) and "timed out" in out["error"] and "narrow" in out["hint"].lower()


def test_a_tool_that_raises_does_not_crash_the_call(monkeypatch):
    tb, _ = box()
    monkeypatch.setattr(tb.store, "rows", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk on fire /secret/path")))
    out = tb.call("query_logs", {})
    assert is_error(out) and "RuntimeError" in out["error"] and "/secret/path" not in out["error"]


# ---- G8/G9: model retries with backoff (Pydantic AI engine) --------------------------------------

from pydantic_ai.exceptions import (ModelAuthenticationError, ModelConnectionError, ModelRateLimitError, ModelServerError)
from pydantic_ai.models.function import FunctionModel  # noqa: E402

from agent import pai_engine  # noqa: E402
from agent.engine import investigate  # noqa: E402
from agent.schemas import Period  # noqa: E402
from agent.store import parse_time  # noqa: E402
from evals.fake_model import pai_function_model  # noqa: E402


def run_with(failures: list, case: str = "12_empty_window"):
    """Run the Pydantic AI engine on a fake model that raises each exception in `failures` first."""
    key = json.loads((CASES / case / "answer.json").read_text())
    good, queue, calls = pai_function_model(), list(failures), {"n": 0}

    def flaky(messages, info):
        calls["n"] += 1
        if queue:
            raise queue.pop(0)
        return good.function(messages, info)

    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    _, run, trace = investigate(period, LogStore.from_parquet(CASES / case / "window.parquet"), model=FunctionModel(flaky))
    return run, trace, calls["n"]


def test_rate_limit_is_retried_with_growing_waits_and_logged(monkeypatch):
    sleeps = []

    async def fake_sleep(s):
        sleeps.append(s)
    monkeypatch.setattr("pydantic_ai.capabilities.retry_on_model_errors._agent_graph_sleep", fake_sleep)
    monkeypatch.setattr(pai_engine, "RETRY_INITIAL_DELAY_S", 2.0)
    run, trace, _ = run_with([ModelRateLimitError("m", "slow down"), ModelRateLimitError("m", "slow down")])
    assert run.stop_reason == "submitted" and run.report is not None
    retries = [e for e in trace.events if e["type"] == "retry"]
    assert len(retries) == 2 and retries[0]["error_class"] == "ModelRateLimitError"
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0] > 0      # waits grow


def test_dropped_connection_retry_does_not_double_spend_the_step_budget():
    run, trace, _ = run_with([ModelConnectionError("m", "dropped")])
    model_calls = [e for e in trace.events if e["type"] == "model_call"]
    assert [e["step"] for e in model_calls] == list(range(1, len(model_calls) + 1))
    assert run.steps == len(model_calls) and run.stop_reason == "submitted"


def test_server_errors_are_retried_then_the_run_ends_cleanly_after_the_last_attempt():
    run, trace, calls = run_with([ModelServerError("m", "unavailable")] * 20)
    assert run.stop_reason == "model_error" and run.report is None
    assert calls == pai_engine.RETRY_ATTEMPTS
    assert any(e["type"] == "error" for e in trace.events) and trace.events[-1]["type"] == "run_end"


def test_auth_errors_are_not_retried():
    run, trace, calls = run_with([ModelAuthenticationError("m", "bad key")] * 5)
    assert calls == 1 and run.stop_reason == "model_error"


def test_model_request_timeout_is_set():
    assert pai_engine._settings()["timeout"] == 60.0


# ---- G10/G11: error text and unreadable timestamps ------------------------------------------------

def test_log_stats_reports_rows_with_unreadable_timestamps(tmp_path):
    import duckdb
    f = tmp_path / "w.parquet"
    duckdb.connect().execute(f"""COPY (SELECT * FROM (VALUES
        ('r1', TIMESTAMPTZ '2020-07-18 10:05:00+00', '1.1.1.1', 'GET', '/a', 200),
        ('r2', NULL::TIMESTAMPTZ, '2.2.2.2', 'GET', '/b', 404),
        ('r3', NULL::TIMESTAMPTZ, '2.2.2.2', 'GET', '/c', 404))
        t(request_id, ts, src_ip, method, path, status)) TO '{f}' (FORMAT parquet)""")
    tb = ToolBox(open_logs(f), datetime.fromisoformat("2020-07-18T10:00:00+00:00"),
                 datetime.fromisoformat("2020-07-18T11:00:00+00:00"))
    out = tb.call("log_stats", {})
    assert out["total_requests"] == 1 and out["unreadable_timestamps"] == 2 and "2 rows" in out["warning"]


def test_clean_files_have_no_timestamp_warning():
    assert "unreadable_timestamps" not in box()[0].call("log_stats", {})


# ---- hand tests: a killed tool must not kill the run, on either engine ---------------------------------

from evals.fake_model import ScriptedModel  # noqa: E402


def _period(case):
    key = json.loads((CASES / case / "answer.json").read_text())
    return Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))


@pytest.mark.parametrize("engine", ["pydantic_ai", "raw"])
def test_killed_tool_run_still_finishes_with_a_report(engine, monkeypatch):
    def killed(self, a):
        raise RuntimeError("tool process killed")
    monkeypatch.setattr(ToolBox, "_log_stats", killed)
    case = "03_sqli_single_a"
    kw = {"model": pai_function_model()} if engine == "pydantic_ai" else {"model": "fake", "complete": ScriptedModel()}
    _, run, trace = investigate(_period(case), LogStore.from_parquet(CASES / case / "window.parquet"), engine=engine, **kw)
    assert run.report is not None and run.stop_reason == "submitted"
    errs = [e for e in trace.events if e["type"] == "tool_call" and e["error"]]
    assert errs and "RuntimeError" in errs[0]["result_preview"]
    assert trace.events[-1]["type"] == "run_end"


def test_non_object_tool_arguments_do_not_crash_either_engine():
    tb, _ = box()
    for raw in ('[1]', '7', '"x"', "{bad"):
        assert is_error(tb.call("match_signatures", raw))


def test_every_tool_survives_the_malformed_window():
    tb, _ = box("13_malformed_rows")
    for name in ("log_stats", "query_logs", "match_signatures"):
        out = tb.call(name, {})
        assert isinstance(out, dict) and "error" not in out, (name, out)


# ---- Wednesday W2: a result is bounded as a whole, not only per field --------------------------------

from agent.tools import MAX_RESULT_CHARS  # noqa: E402


@pytest.fixture
def hostile_box(tmp_path):
    f = tmp_path / "h.parquet"
    duckdb.connect().execute(f"""COPY (SELECT 'r'||i request_id,
        TIMESTAMPTZ '2020-07-18 10:05:00+00' + i*INTERVAL 1 second ts, '9.9.9.9' src_ip, 'GET' method,
        repeat('A%27%20OR%201=1', 400) path, repeat('ua', 500) user_agent, repeat('ref', 2000) referer,
        200 status, 10 bytes, repeat('b', 9000) body FROM range(60) t(i)) TO '{f}' (FORMAT parquet)""")
    return ToolBox(open_logs(f), datetime.fromisoformat("2020-07-18T10:00:00+00:00"),
                   datetime.fromisoformat("2020-07-18T11:00:00+00:00"))


@pytest.mark.parametrize("name,args", [("query_logs", {"limit": 50}), ("log_stats", {}), ("match_signatures", {}),
                                       ("decode_payload", {"payload": "%2541" * 700})])
def test_every_tool_result_is_under_the_total_cap_on_hostile_data(hostile_box, name, args):
    assert len(json.dumps(hostile_box.call(name, args), default=str)) <= MAX_RESULT_CHARS


def test_query_logs_truncation_is_explicit_and_pageable(hostile_box):
    out = hostile_box.call("query_logs", {"limit": 50})
    assert out["truncated"] is True and 0 < out["returned"] < 50 and out["total_matches"] == 60
    assert "offset" in out["hint"] and str(out["returned"]) in out["hint"]
    nxt = hostile_box.call("query_logs", {"limit": 50, "offset": out["returned"]})
    assert nxt["rows"][0]["request_id"] != out["rows"][0]["request_id"]
    first_ids = {r["request_id"] for r in out["rows"]}
    assert not first_ids & {r["request_id"] for r in nxt["rows"]}


def test_normal_results_are_not_truncated():
    out = box()[0].call("query_logs", {"limit": 20})
    assert "truncated" not in out


# ---- Wednesday: lookup_attack_pattern ---------------------------------------------------------------

from agent.signatures import RULES  # noqa: E402
from agent.taxonomy import CLASSES  # noqa: E402


@pytest.mark.parametrize("cls", sorted(CLASSES))
def test_lookup_attack_pattern_returns_a_short_reference_per_class(cls):
    out = box()[0].call("lookup_attack_pattern", {"attack_class": cls})
    assert "error" not in out and out["class"] == cls and out["benign_lookalikes"] and out["campaign_evidence"]
    assert {r["rule"] for r in out["sherlog_rules"]} == {r.name for r in RULES if r.cls == cls}
    assert len(json.dumps(out)) < 3000


def test_lookup_attack_pattern_rejects_unknown_classes_and_extra_arguments():
    tb, _ = box()
    assert is_error(tb.call("lookup_attack_pattern", {"attack_class": "ransomware"}))
    assert is_error(tb.call("lookup_attack_pattern", {}))
    assert is_error(tb.call("lookup_attack_pattern", {"attack_class": "xss", "x": 1}))


def test_every_attack_class_has_a_reference():
    from agent.references import REFERENCES
    assert set(REFERENCES) == set(CLASSES)


def test_prompt_points_to_the_lookup_tool():
    from agent.prompts import SYSTEM_PROMPT
    assert "lookup_attack_pattern" in SYSTEM_PROMPT


# ---- Wednesday W5: loop detection --------------------------------------------------------------------

from agent.loopguard import LOOP_LIMIT, LoopDetected, LoopGuard, call_key, repeated  # noqa: E402


def test_call_key_ignores_key_order_and_spacing():
    assert call_key("t", '{"a": 1, "b": 2}') == call_key("t", {"b": 2, "a": 1})
    assert call_key("t", None) == call_key("t", "{}") == call_key("t", "")
    assert call_key("t", {"a": 1}) != call_key("t", {"a": 2}) and call_key("t", {}) != call_key("u", {})


def test_guard_stops_on_the_third_identical_call_only():
    g = LoopGuard()
    g.check("log_stats", "{}")
    g.check("log_stats", {"top_n": 5})
    g.check("log_stats", "{}")
    with pytest.raises(LoopDetected) as e:
        g.check("log_stats", "{ }")
    assert e.value.count == LOOP_LIMIT


def test_repeated_helper_matches_the_guard():
    assert repeated([("a", "{}")] * 3) and not repeated([("a", "{}")] * 2 + [("a", '{"x":1}')])


class RepeatPolicy:
    """Fake model: repeats one tool call forever, then (when asked for the final report) submits one."""
    def __call__(self, *, model=None, messages=None, tools=None, **kw):
        from evals.fake_model import _resp
        last = messages[-1]
        if last["role"] == "user" and "submit_report" in last["content"] and "Submit what you have" in last["content"]:
            return _resp("submit_report", {"verdict": "unclear", "attack_types": [], "campaigns": [], "evidence": [],
                                           "recommended_actions": [], "summary": "stopped"}, "cF")
        return _resp("log_stats", {}, f"c{len(messages)}")


def test_raw_loop_stops_a_repeating_model_on_the_third_call_with_a_partial_report():
    case = "03_sqli_single_a"
    _, run, trace = investigate(_period(case), LogStore.from_parquet(CASES / case / "window.parquet"),
                                engine="raw", model="fake", complete=RepeatPolicy())
    assert run.stop_reason == "looped" and run.report is not None and run.incomplete
    assert len([e for e in trace.events if e["type"] == "tool_call"]) == LOOP_LIMIT - 1   # third never ran
    assert [e["count"] for e in trace.events if e["type"] == "loop_detected"] == [LOOP_LIMIT]
    assert run.steps == LOOP_LIMIT


def test_pydantic_ai_engine_stops_a_repeating_model_too():
    from pydantic_ai.messages import ModelResponse, ToolCallPart

    def repeat(messages, info):
        if not info.allow_text_output and not info.function_tools:   # final tool-less partial-report call
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
                "verdict": "unclear", "attack_types": [], "campaigns": [], "evidence": [],
                "recommended_actions": [], "summary": "stopped"})])
        return ModelResponse(parts=[ToolCallPart("log_stats", {}, tool_call_id=f"c{len(messages)}")])

    case = "03_sqli_single_a"
    _, run, trace = investigate(_period(case), LogStore.from_parquet(CASES / case / "window.parquet"),
                                model=FunctionModel(repeat))
    assert run.stop_reason == "looped"
    assert [e["count"] for e in trace.events if e["type"] == "loop_detected"] == [LOOP_LIMIT]
    assert len([e for e in trace.events if e["type"] == "tool_call"]) == LOOP_LIMIT - 1


def test_tagger_tags_a_loop_stop_as_looped_without_gave_up_early():
    from evals.tagging import tag_failures
    events = [{"type": "tool_call", "tool": "log_stats", "arguments": "{}"}] * 2 + [{"type": "loop_detected"}]
    result = {"passed": False, "failed": ["ip_recall"], "verdict": "unclear", "stop_reason": "looped", "incomplete": True}
    tags = tag_failures(result, {"expected_classes": ["sqli"]}, events)
    assert "looped" in tags and "gave_up_early" not in tags


# ---- Wednesday W3: context compaction ----------------------------------------------------------------

from agent import context as ctx  # noqa: E402


def _raw_history(n_results: int, size: int = 3000, rows_per: int = 20):
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "go"}]
    for i in range(n_results):
        rows = json.dumps({"rows": [{"request_id": f"r{i:03d}{k}", "path": "x" * (size // 20)} for k in range(rows_per)]})
        msgs.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{i}", "type": "function", "function": {"name": "query_logs", "arguments": json.dumps({"offset": i})}}]})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": rows})
    return msgs


def test_history_under_the_threshold_is_untouched():
    msgs = _raw_history(6)
    before = json.dumps(msgs)
    assert ctx.compact_raw(msgs, {"query_logs"}, window=10_000_000) is False
    assert json.dumps(msgs) == before


def test_old_results_become_stubs_that_keep_the_request_ids_and_the_latest_stay_whole():
    msgs = _raw_history(8)
    size0 = len(json.dumps(msgs))

    class T:
        events = []
        def log(self, type_, **kw): self.events.append((type_, kw))
    t = T()
    assert ctx.compact_raw(msgs, {"query_logs"}, t, window=2000) is True
    tool_msgs = [m for m in msgs if m["role"] == "tool"]
    old, recent = tool_msgs[:-ctx.KEEP_RECENT], tool_msgs[-ctx.KEEP_RECENT:]
    assert all(json.loads(unwrap(m["content"]))["summarised"] for m in old)
    assert not any('"summarised"' in m["content"] for m in recent)
    first = json.loads(unwrap(old[0]["content"]))
    assert first["request_ids_seen"][0] == "r0000" and first["arguments"] == '{"offset": 0}'
    assert len(json.dumps(msgs)) < size0 * 0.8      # 4 of 8 results shortened to ~800 chars each
    ids = [m["tool_call_id"] for m in msgs if m["role"] == "tool"]
    assert ids == [c["id"] for m in msgs if m["role"] == "assistant" for c in m["tool_calls"]]   # still paired
    assert t.events[0][0] == "context_compacted" and t.events[0][1]["results_shortened"] == len(old)
    assert ctx.compact_raw(msgs, {"query_logs"}, window=2000) is False                    # idempotent


def test_small_results_and_other_tools_are_left_alone():
    msgs = _raw_history(8, size=60, rows_per=3)
    assert ctx.compact_raw(msgs, {"query_logs"}, window=200) is False
    msgs = _raw_history(8)
    assert ctx.compact_raw(msgs, {"log_stats"}, window=2000) is False


def test_pydantic_ai_processor_matches_the_raw_behaviour():
    from pydantic_ai.messages import ModelRequest, ModelResponse, ToolCallPart, ToolReturnPart, UserPromptPart
    msgs = [ModelRequest(parts=[UserPromptPart("go")])]
    for i in range(8):
        msgs.append(ModelResponse(parts=[ToolCallPart("query_logs", {"offset": i}, tool_call_id=f"c{i}")]))
        body = {"rows": [{"request_id": f"r{i:03d}{k}", "path": "x" * 150} for k in range(20)]}
        msgs.append(ModelRequest(parts=[ToolReturnPart("query_logs", body, tool_call_id=f"c{i}")]))
    out = ctx.make_pai_processor({"query_logs"}, window=2000)(msgs)
    rets = [p for m in out for p in m.parts if isinstance(p, ToolReturnPart)]
    assert all("summarised" in p.content for p in rets[:-ctx.KEEP_RECENT])
    assert all(isinstance(p.content, dict) for p in rets[-ctx.KEEP_RECENT:])
    assert "r0000" in rets[0].content and len(out) == len(msgs)
    assert ctx.make_pai_processor({"query_logs"}, window=10_000_000)(msgs) == msgs


class PagingPolicy:
    """Fake model: pages through query_logs 8 times (different offsets), then submits one grounded report."""
    def __init__(self):
        self.ids = []

    def __call__(self, *, model=None, messages=None, tools=None, **kw):
        from evals.fake_model import _resp
        done = [m for m in messages if m["role"] == "tool"]
        if len(done) < 8:
            return _resp("query_logs", {"limit": 50, "offset": 50 * len(done)}, f"c{len(done)}")
        return _resp("submit_report", {"verdict": "benign", "attack_types": [], "campaigns": [], "evidence": [],
                                       "recommended_actions": [], "summary": "paged"}, "cF")


@pytest.fixture
def big_store(tmp_path):
    f = tmp_path / "big.parquet"
    duckdb.connect().execute(f"""COPY (SELECT 'r'||lpad(i::VARCHAR, 8, '0') request_id,
        TIMESTAMPTZ '2020-07-18 10:00:00+00' + (i % 3000) * INTERVAL 1 second ts, '10.0.' || (i % 250) || '.1' src_ip,
        'GET' method, '/page/' || i || repeat('x', 200) path, 'ua' user_agent, NULL referer, 200 status, 5 bytes, NULL body
        FROM range(100000) t(i)) TO '{f}' (FORMAT parquet)""")
    return f


def test_raw_loop_on_a_100k_row_window_compacts_and_still_finishes(big_store, monkeypatch):
    import time
    monkeypatch.setenv("SHERLOG_CONTEXT_TOKENS", "6000")
    store = open_logs(big_store)
    period = Period(start=parse_time("2020-07-18T10:00:00+00:00"), end=parse_time("2020-07-18T11:00:00+00:00"))
    t0 = time.time()
    _, run, trace = investigate(period, store, engine="raw", model="fake", complete=PagingPolicy())
    assert run.stop_reason == "submitted" and time.time() - t0 < 30
    assert [e for e in trace.events if e["type"] == "context_compacted"]
    tool_chars = [e["result_chars"] for e in trace.events if e["type"] == "tool_call"]
    assert max(tool_chars) <= MAX_RESULT_CHARS


def test_pydantic_ai_engine_compacts_on_a_long_run_too(big_store, monkeypatch):
    from pydantic_ai.messages import ModelResponse, ToolCallPart
    monkeypatch.setenv("SHERLOG_CONTEXT_TOKENS", "6000")

    def paging(messages, info):
        n = sum(1 for m in messages for p in m.parts if p.part_kind == "tool-return")
        if n < 8:
            return ModelResponse(parts=[ToolCallPart("query_logs", {"limit": 50, "offset": 50 * n}, tool_call_id=f"c{n}")])
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
            "verdict": "benign", "attack_types": [], "campaigns": [], "evidence": [], "recommended_actions": [],
            "summary": "paged"})])

    period = Period(start=parse_time("2020-07-18T10:00:00+00:00"), end=parse_time("2020-07-18T11:00:00+00:00"))
    _, run, trace = investigate(period, open_logs(big_store), model=FunctionModel(paging))
    assert run.stop_reason == "submitted"
    assert [e for e in trace.events if e["type"] == "context_compacted"]


# ---- Wednesday W4: campaign memory ------------------------------------------------------------------------

from agent.memory import CampaignMemory  # noqa: E402
from agent.schemas import Campaign, InvestigationReport, Verdict  # noqa: E402


def _report(start, end, ips, technique="CAPEC-66 SQL Injection", n=10):
    c = Campaign(source_ips=ips, target_paths=["/login"], first_seen=parse_time(start), last_seen=parse_time(end),
                 request_count=n, technique=technique, evidence=["r1"])
    return InvestigationReport(verdict=Verdict.attack, summary="s", campaigns=[c],
                               period=Period(start=parse_time(start), end=parse_time(end)))


W1 = ("2020-07-18T10:00:00+00:00", "2020-07-18T11:00:00+00:00")
W2 = ("2020-07-18T11:00:00+00:00", "2020-07-18T12:00:00+00:00")


def test_first_window_is_new_second_window_with_same_ip_and_class_is_recurring(tmp_path):
    mem = CampaignMemory(tmp_path / "c.json")
    assert mem.observe(_report(*W1, ["1.1.1.1"])) == []
    rec = mem.observe(_report(*W2, ["1.1.1.1", "2.2.2.2"]))
    assert len(rec) == 1 and rec[0].memory_id == "c001" and rec[0].windows_seen_before == 1
    assert rec[0].first_seen_overall == parse_time(W1[0]) and rec[0].last_window_end == parse_time(W1[1])
    third = mem.observe(_report("2020-07-18T12:00:00+00:00", "2020-07-18T13:00:00+00:00", ["2.2.2.2"]))
    assert third and third[0].memory_id == "c001" and third[0].windows_seen_before == 2   # IP added in window 2 links


def test_different_class_or_different_ip_is_a_new_campaign(tmp_path):
    mem = CampaignMemory(tmp_path / "c.json")
    mem.observe(_report(*W1, ["1.1.1.1"]))
    assert mem.observe(_report(*W2, ["1.1.1.1"], technique="CAPEC-63 Cross-Site Scripting")) == []
    assert mem.observe(_report(*W2, ["9.9.9.9"])) == []
    assert len(json.loads((tmp_path / "c.json").read_text())["campaigns"]) == 3


def test_the_same_window_run_twice_is_not_a_recurrence(tmp_path):
    mem = CampaignMemory(tmp_path / "c.json")
    mem.observe(_report(*W1, ["1.1.1.1"]))
    assert mem.observe(_report(*W1, ["1.1.1.1"])) == []
    assert len(json.loads((tmp_path / "c.json").read_text())["campaigns"][0]["windows"]) == 1


@pytest.mark.parametrize("content", ["", "{not json", '{"campaigns": "x"}', "[1,2]"])
def test_missing_or_corrupt_memory_starts_empty_without_crashing(tmp_path, content):
    f = tmp_path / "c.json"
    f.write_text(content)
    assert CampaignMemory(f).observe(_report(*W1, ["1.1.1.1"])) == []
    assert json.loads(f.read_text())["campaigns"][0]["id"] == "c001"
    assert CampaignMemory(tmp_path / "sub" / "dir" / "new.json").observe(_report(*W1, ["1.1.1.1"])) == []


def test_the_model_cannot_set_recurring():
    from agent.schemas import ReportBody
    assert "recurring" not in ReportBody.model_json_schema()["properties"]
    assert "recurring" not in ReportBody(verdict="benign", summary="x").model_dump()


def test_investigate_attaches_recurrence_and_the_markdown_says_so(tmp_path):
    from agent.engine import render_markdown
    case = "03_sqli_single_a"
    key = json.loads((CASES / case / "answer.json").read_text())
    store = LogStore.from_parquet(CASES / case / "window.parquet")
    mem = CampaignMemory(tmp_path / "c.json")
    p1 = _period(case)
    p2 = Period(start=p1.start - timedelta(hours=1), end=p1.end)   # a different window over the same traffic
    r1, _, _ = investigate(p1, store, model=pai_function_model(), memory=mem)
    assert r1.campaigns and key["attacker_ips"][0] in r1.campaigns[0].source_ips and r1.recurring == []
    r2, _, _ = investigate(p2, store, model=pai_function_model(), memory=mem)
    assert [x.memory_id for x in r2.recurring] == ["c001"]
    assert "Seen before" in render_markdown(r2) and "Seen before" not in render_markdown(r1)


def test_memory_failure_never_loses_the_report(tmp_path):
    class Broken(CampaignMemory):
        def observe(self, report):
            raise OSError("disk full")
    case = "03_sqli_single_a"
    report, run, trace = investigate(_period(case), LogStore.from_parquet(CASES / case / "window.parquet"),
                                     model=pai_function_model(), memory=Broken(tmp_path / "x.json"))
    assert report.campaigns and report.recurring == [] and any("campaign memory" in str(e.get("error")) for e in trace.events)


def test_no_memory_is_the_default_so_eval_runs_never_write_state(tmp_path, monkeypatch):
    import agent.memory as M
    monkeypatch.setattr(M, "DEFAULT_PATH", tmp_path / "state.json")
    case = "03_sqli_single_a"
    investigate(_period(case), LogStore.from_parquet(CASES / case / "window.parquet"), model=pai_function_model())
    assert not (tmp_path / "state.json").exists()


# -- raw loop: retries are visible in the trace ----------------------------------------------------------------

class _Transient(Exception):
    """Stands in for a provider's connection / rate-limit error (matched by class name)."""


_Transient.__name__ = "APIConnectionError"


def _raw_with(failures, monkeypatch):
    from agent import loop
    from evals.fake_model import ScriptedModel
    sleeps = []
    monkeypatch.setattr(loop.time, "sleep", sleeps.append)
    good, queue = ScriptedModel(), list(failures)

    def flaky(**kw):
        if queue:
            raise queue.pop(0)
        return good(**kw)
    key = json.loads((CASES / "03_sqli_single_a" / "answer.json").read_text())
    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    store = LogStore.from_parquet(CASES / "03_sqli_single_a" / "window.parquet")
    _, run, trace = investigate(period, store, engine="raw", model="fake", complete=flaky)
    return run, trace, sleeps


def test_raw_loop_retries_a_dropped_connection_and_logs_each_retry(monkeypatch):
    run, trace, sleeps = _raw_with([_Transient("dropped"), _Transient("dropped")], monkeypatch)
    assert run.stop_reason == "submitted" and run.report is not None
    retries = [e for e in trace.events if e["type"] == "retry"]
    assert len(retries) == 2 and retries[0]["error_class"] == "APIConnectionError"
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0] > 0            # waits grow
    assert [e["step"] for e in trace.events if e["type"] == "model_call"][0] == 1   # a retry is not a new step


def test_raw_loop_gives_up_after_the_last_attempt_and_ends_cleanly(monkeypatch):
    from agent import loop
    run, trace, sleeps = _raw_with([_Transient("down")] * 20, monkeypatch)
    assert run.stop_reason == "model_error" and run.report is None
    assert len([e for e in trace.events if e["type"] == "retry"]) == loop.RETRY_ATTEMPTS - 1
    assert trace.events[-1]["type"] == "run_end"


def test_raw_loop_does_not_retry_a_programming_error(monkeypatch):
    run, trace, sleeps = _raw_with([ValueError("bad request")], monkeypatch)
    assert run.stop_reason == "model_error" and sleeps == []
    assert not [e for e in trace.events if e["type"] == "retry"]


# -- real-model probes: the checks themselves, and the fault injector ------------------------------------------

def test_stress_checks_recognise_a_cap_stop_and_a_recovered_tool_failure():
    from evals.stress_run import check_cost_cap, check_tool_failure
    cap = check_cost_cap({"stop_reason": "cost_cap", "incomplete": True, "verdict": "attack"},
                         [{"type": "model_call"}, {"type": "budget_exceeded"}, {"type": "model_call"}])
    assert all(cap.values())
    assert not check_cost_cap({"stop_reason": "submitted", "incomplete": False, "verdict": "attack"}, [])["stopped_by_cost_cap"]
    ok = check_tool_failure({"stop_reason": "submitted", "passed": True},
                            [{"type": "tool_call", "error": True}, {"type": "tool_call", "error": False}])
    assert all(ok.values())
    assert not check_tool_failure({"stop_reason": "submitted", "passed": True}, [{"type": "tool_call", "error": True}])["model_kept_going"]


@pytest.mark.parametrize("engine", ["raw", "pydantic_ai"])
def test_fault_injector_fails_one_call_then_restores_the_tool(engine):
    from evals.stress_run import run_probes
    original = ToolBox.call
    out = run_probes("fake", engine)["tool_failure"]
    assert ToolBox.call is original                                  # always restored
    assert out["checks"]["failed_call_in_trace"], "the injected failure must show in the trace"
    # the scripted policy cannot work around a missing tool (only a real model can), so it may end in model_error;
    # what must hold is that the harness ends the run cleanly instead of crashing
    assert "error" not in out["result"] and out["result"]["stop_reason"] in ("submitted", "model_error")
