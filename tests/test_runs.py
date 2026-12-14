"""Runs menu: every chat run is saved, and its trace, guard events, harness settings and comparisons can be read back."""
import json
import threading
import time

import pytest

from agent.webui import server as srv_mod
from agent.webui.runs import RunStore, golden_summary, score_demo
from agent.webui.server import create_server
from evals.fake_model import pai_function_model
from tests.test_ui import DEMO, ROOT, call, finish

KEY = json.loads((ROOT / "demo" / "answer.json").read_text())
WINDOW = "check between Jul 16 14:00 and Jul 16 15:30"     # holds the day-1 SQL injection campaign


def make(tmp_path, **kw):
    srv = create_server(port=0, model=pai_function_model(), trace_dir=tmp_path / "traces",
                        runs_dir=tmp_path / "runs", results_dir=tmp_path / "results", **kw)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture()
def server(tmp_path):
    srv = make(tmp_path)
    yield srv
    srv.shutdown()


def run_one(srv, message=WINDOW, path=DEMO):
    call(srv, "POST", "/api/connect", {"path": str(path)})
    _, a = call(srv, "POST", "/api/ask", {"message": message})
    finish(srv, a["job"])
    return a["job"]


# -- the list ------------------------------------------------------------------------------------------------

def test_a_finished_chat_appears_in_the_runs_list(server):
    job = run_one(server)
    code, out = call(server, "GET", "/api/runs")
    assert code == 200 and len(out["runs"]) == 1
    r = out["runs"][0]
    assert r["id"] == job and r["question"] == WINDOW and r["status"] == "done"
    assert r["verdict"] == "attack" and r["steps"] >= 1 and "cost_usd" in r and r["engine"] == "pydantic_ai"
    assert "report" not in r and "events" not in r          # the list stays light


def test_runs_are_newest_first(server):
    a = run_one(server, "check between Jul 16 14:00 and Jul 16 15:30")
    time.sleep(0.01)
    _, b = call(server, "POST", "/api/ask", {"message": "check between Jul 17 10:00 and Jul 17 11:00"})
    finish(server, b["job"])
    ids = [r["id"] for r in call(server, "GET", "/api/runs")[1]["runs"]]
    assert ids == [b["job"], a]


def test_runs_survive_a_restart(tmp_path):
    s1 = make(tmp_path)
    job = run_one(s1)
    s1.shutdown()
    s2 = make(tmp_path)
    try:
        assert [r["id"] for r in call(s2, "GET", "/api/runs")[1]["runs"]] == [job]
        assert call(s2, "GET", f"/api/runs/{job}")[0] == 200
    finally:
        s2.shutdown()


def test_connecting_another_file_keeps_old_runs(server):
    job = run_one(server)
    call(server, "POST", "/api/connect", {"path": str(DEMO)})        # connect() clears the in-memory jobs
    assert [r["id"] for r in call(server, "GET", "/api/runs")[1]["runs"]] == [job]


def test_an_empty_window_is_a_run_too(server, tmp_path):
    d = tmp_path / "logs"
    d.mkdir()
    (d / "access.csv").write_text("timestamp,ip,method,url,status_code\n"
                                  "2020-07-18T10:00:00Z,1.2.3.4,GET,/,200\n2020-07-18T14:00:00Z,1.2.3.5,GET,/a,404\n")
    job = run_one(server, "between Jul 18 11:00 and Jul 18 12:00", d)
    r = call(server, "GET", "/api/runs")[1]["runs"][0]
    assert r["id"] == job and r["status"] == "done" and r["verdict"] == "unclear" and r["steps"] == 0
    d2 = call(server, "GET", f"/api/runs/{job}")[1]
    assert d2["events"] == [] and d2["trace_missing"] is True      # no model call, so no trace


def test_a_failed_run_is_saved_with_its_error(server, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("provider exploded")
    monkeypatch.setattr(srv_mod, "investigate", boom)
    job = run_one(server)
    r = call(server, "GET", "/api/runs")[1]["runs"][0]
    assert r["id"] == job and r["status"] == "error" and "provider exploded" in r["error"]
    d = call(server, "GET", f"/api/runs/{job}")[1]
    assert d["status"] == "error" and d["report"] is None


def test_a_hostile_question_is_stored_as_plain_text(server):
    q = "<img src=x onerror=alert(1)> between Jul 16 14:00 and Jul 16 15:30"
    job = run_one(server, q)
    assert call(server, "GET", f"/api/runs/{job}")[1]["question"] == q[:500]


# -- the detail ----------------------------------------------------------------------------------------------

def test_detail_has_report_trace_guards_harness_and_comparison(server):
    job = run_one(server)
    code, d = call(server, "GET", f"/api/runs/{job}")
    assert code == 200 and d["id"] == job
    assert d["report"]["verdict"] == "attack" and d["run"]["steps"] >= 1
    types = [e["type"] for e in d["events"]]
    assert types[0] == "run_start" and types[-1] == "run_end" and "model_call" in types and "tool_call" in types
    tool = next(e for e in d["events"] if e["type"] == "tool_call")
    assert tool["tool"] and "arguments" in tool and "latency_ms" in tool and "result_preview" in tool
    assert d["harness"]["engine"] == "pydantic_ai" and d["harness"]["max_steps"] == 25
    assert "guards" in d and d["guards"]["counts"]["model_calls"] >= 1 and d["guards"]["events"] == []
    assert d["compare"]["golden"] is None                # no eval results in the temp results dir


def test_guard_events_are_pulled_out_of_the_trace(tmp_path):
    store = RunStore(tmp_path / "runs")
    tdir = tmp_path / "traces"
    tdir.mkdir()
    evs = [{"t": "2026-12-11T10:00:00+00:00", "run_id": "r1", "type": "run_start", "model": "m", "engine": "raw"},
           {"t": "2026-12-11T10:00:01+00:00", "run_id": "r1", "type": "model_call", "step": 1, "input_tokens": 5,
            "output_tokens": 2, "cost_usd": 0.001, "latency_ms": 10, "tool_calls": ["log_stats"]},
           {"t": "2026-12-11T10:00:02+00:00", "run_id": "r1", "type": "loop_detected", "tool": "log_stats"},
           {"t": "2026-12-11T10:00:03+00:00", "run_id": "r1", "type": "context_compacted", "before": 9, "after": 3},
           {"t": "2026-12-11T10:00:04+00:00", "run_id": "r1", "type": "action_rejected", "target": "10.0.0.5",
            "action_type": "block_ip", "reason": "internal"},
           {"t": "2026-12-11T10:00:05+00:00", "run_id": "r1", "type": "budget_exceeded", "reason": "cost"},
           {"t": "2026-12-11T10:00:06+00:00", "run_id": "r1", "type": "run_end", "stop_reason": "cost_cap"}]
    (tdir / "r1.jsonl").write_text("\n".join(json.dumps(e) for e in evs) + "\n")
    out = store.guards(evs)
    assert [g["type"] for g in out["events"]] == ["loop_detected", "context_compacted", "action_rejected", "budget_exceeded"]
    assert out["counts"] == {"model_calls": 1, "tool_calls": 0, "retries": 0, "errors": 0, "guard_events": 4}


def test_run_ids_cannot_escape_the_runs_directory(server):
    assert call(server, "GET", "/api/runs/..%2F..%2Fetc%2Fpasswd")[0] == 404
    assert call(server, "GET", "/api/runs/does-not-exist")[0] == 404
    assert call(server, "GET", "/api/runs/..")[0] == 404


def test_missing_trace_file_still_returns_the_run(server, tmp_path):
    job = run_one(server)
    for f in (tmp_path / "traces").glob("*.jsonl"):
        f.unlink()
    d = call(server, "GET", f"/api/runs/{job}")[1]
    assert d["events"] == [] and d["trace_missing"] is True and d["report"]["verdict"] == "attack"


def test_trace_with_a_corrupt_line_is_still_readable(server, tmp_path):
    job = run_one(server)
    f = next((tmp_path / "traces").glob("*.jsonl"))
    f.write_text(f.read_text() + "{not json\n")
    d = call(server, "GET", f"/api/runs/{job}")[1]
    assert len(d["events"]) >= 3


# -- harness info --------------------------------------------------------------------------------------------

def test_harness_endpoint_describes_the_settings_that_apply(server):
    code, h = call(server, "GET", "/api/harness")
    assert code == 200
    assert h["engine"] == "pydantic_ai" and h["max_steps"] == 25
    assert h["budget"]["max_cost_usd"] == 0.5 and h["budget"]["max_tokens"] == 1_000_000
    assert {t["name"] for t in h["tools"]} == {"log_stats", "match_signatures", "query_logs", "decode_payload",
                                               "lookup_attack_pattern"}
    assert h["policy"]["min_confidence_blocks"] == 0.8 and h["policy"]["max_ttl_hours"] == 24
    assert "allowlist" in h["policy"] and h["limits"]["result_chars"] == 12000
    assert h["limits"]["loop_limit"] == 3 and h["limits"]["compaction_fraction"] == 0.6
    assert "untrusted_log_data" in h["system_prompt"] or len(h["system_prompt"]) > 100
    assert h["approval"].lower().startswith("approving records")


# -- comparisons ---------------------------------------------------------------------------------------------

def result_file(path, engine, total, model="anthropic/claude-haiku-5-5", steps=4, cost=0.005, lat=15.0, passed=None):
    rows = [{"case": f"c{i}", "passed": True, "steps": steps, "cost_usd": cost, "latency_s": lat, "tags": []}
            for i in range(total)]
    path.write_text(json.dumps({"model": model, "engine": engine, "split": "dev", "passed": total if passed is None else passed,
                                "total": total, "tags": {}, "results": rows}))


def test_golden_summary_uses_the_latest_full_real_run_per_engine(tmp_path):
    d = tmp_path
    result_file(d / "20261201T100000-raw-x.json", "raw", 25, steps=9)               # older: ignored
    result_file(d / "20261210T100000-raw-x.json", "raw", 25, steps=4, cost=0.007, lat=17.0)
    result_file(d / "20261210T110000-pydantic_ai-x.json", "pydantic_ai", 25, steps=3, cost=0.005, lat=15.5)
    result_file(d / "20261211T100000-raw-x.json", "raw", 2, steps=1)                  # partial run: ignored
    result_file(d / "20261211T110000-pydantic_ai-fake.json", "pydantic_ai", 25, model="fake", steps=1)   # fake: ignored
    (d / "broken.json").write_text("{nope")
    g = golden_summary(d)
    assert g["raw"]["cases"] == 25 and g["raw"]["avg_steps"] == 4 and g["raw"]["avg_cost_usd"] == 0.007
    assert g["pydantic_ai"]["passed"] == 25 and g["pydantic_ai"]["avg_latency_s"] == 15.5
    assert g["raw"]["file"].startswith("20261210T100000")


def test_golden_summary_is_none_without_results(tmp_path):
    assert golden_summary(tmp_path) is None and golden_summary(tmp_path / "nope") is None


def test_detail_compares_the_run_with_the_golden_set(tmp_path):
    (tmp_path / "results").mkdir()
    result_file(tmp_path / "results" / "20261210T100000-pydantic_ai-x.json", "pydantic_ai", 25, steps=3, cost=0.005, lat=15.0)
    srv = make(tmp_path)
    try:
        job = run_one(srv)
        c = call(srv, "GET", f"/api/runs/{job}")[1]["compare"]
        assert c["golden"]["pydantic_ai"]["cases"] == 25 and c["this_run"]["engine"] == "pydantic_ai"
        assert c["this_run"]["steps"] >= 1 and "cost_usd" in c["this_run"] and "seconds" in c["this_run"]
    finally:
        srv.shutdown()


def test_score_demo_recall_and_false_positives():
    w = {"start": "2020-07-16T14:00:00+00:00", "end": "2020-07-16T15:30:00+00:00"}
    ok = {"verdict": "attack", "campaigns": [{"source_ips": ["91.82.219.48"]}]}
    s = score_demo(ok, w, KEY)
    assert s["expected_ips"] == ["91.82.219.48"] and s["recall"] == 1.0 and s["false_ips"] == [] and s["verdict_ok"] is True
    miss = {"verdict": "benign", "campaigns": []}
    s = score_demo(miss, w, KEY)
    assert s["recall"] == 0.0 and s["verdict_ok"] is False
    extra = {"verdict": "attack", "campaigns": [{"source_ips": ["91.82.219.48", "8.8.8.8"]}]}
    assert score_demo(extra, w, KEY)["false_ips"] == ["8.8.8.8"]


def test_score_demo_quiet_window_expects_benign():
    w = {"start": "2020-07-17T03:00:00+00:00", "end": "2020-07-17T05:00:00+00:00"}
    s = score_demo({"verdict": "benign", "campaigns": []}, w, KEY)
    assert s["expected_ips"] == [] and s["recall"] is None and s["verdict_ok"] is True
    bad = score_demo({"verdict": "attack", "campaigns": [{"source_ips": ["1.2.3.4"]}]}, w, KEY)
    assert bad["verdict_ok"] is False and bad["false_ips"] == ["1.2.3.4"]


def test_demo_score_appears_only_for_the_demo_log(server, tmp_path):
    job = run_one(server)
    d = call(server, "GET", f"/api/runs/{job}")[1]
    assert d["compare"]["demo"]["recall"] == 1.0 and d["compare"]["demo"]["verdict_ok"] is True
    csv = tmp_path / "logs"
    csv.mkdir()
    (csv / "a.csv").write_text("timestamp,ip,method,url,status_code\n2020-07-18T10:00:00Z,1.2.3.4,GET,/,200\n"
                               "2020-07-18T10:30:00Z,1.2.3.5,GET,/a,404\n")
    job2 = run_one(server, "between Jul 18 10:00 and Jul 18 11:00", csv)
    assert call(server, "GET", f"/api/runs/{job2}")[1]["compare"]["demo"] is None


# -- store and page ------------------------------------------------------------------------------------------

def test_run_store_in_memory_when_no_directory():
    s = RunStore(None)
    s.save({"id": "a1", "started_at": "2026-12-11T10:00:00+00:00", "question": "q"})
    assert s.get("a1")["question"] == "q" and [r["id"] for r in s.list()] == ["a1"]


def test_run_store_skips_corrupt_files(tmp_path):
    s = RunStore(tmp_path)
    s.save({"id": "ok1", "started_at": "2026-12-11T10:00:00+00:00", "question": "q"})
    (tmp_path / "bad.json").write_text("{nope")
    assert [r["id"] for r in s.list()] == ["ok1"] and s.get("bad") is None


def test_run_store_rejects_unsafe_ids(tmp_path):
    s = RunStore(tmp_path)
    for bad in ("../x", "a/b", "", ".", "a" * 200):
        assert s.get(bad) is None


def test_page_has_a_runs_menu_and_still_never_builds_html():
    html = (ROOT / "agent/webui/index.html").read_text()
    assert "Runs" in html and "/api/runs" in html and "/api/harness" in html
    assert html.count("timeZone:'UTC'") >= 2          # times are labelled UTC, so they must be formatted as UTC
    assert "innerHTML" not in html and "insertAdjacentHTML" not in html and "document.write" not in html
