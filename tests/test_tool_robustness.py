"""Week 2 grader feedback: a tool raising mid-run, a wrong-typed result, an empty result, and tool timeouts."""
import json
import time
from dataclasses import replace

from agent.tools import Toolbox, always_yes
from agent.trace import Tracer
from raw_loop.loop import run_raw
from tests.test_raw_loop import FakeClient, _resp
from tests.test_tools import NOTES, _propose, settings  # noqa: F401  (fixture)


def _tb(settings, **kw):  # noqa: F811
    return Toolbox(settings, notes_text=NOTES, call_id="call-2026-12-03", call_date="2026-12-03",
                   confirmer=kw.pop("confirmer", always_yes), applied_by="Sam (dev)")


def _q(text="paywall"):
    return json.dumps({"query": text})


def test_tool_raising_returns_an_actionable_error(settings):  # noqa: F811
    tb = _tb(settings)
    tb.find_text = lambda query: (_ for _ in ()).throw(RuntimeError("disk read failed"))
    assert tb.dispatch("find_text", _q()) == "ERROR: find_text failed: disk read failed"


def test_wrong_typed_result_is_rejected(settings):  # noqa: F811
    tb = _tb(settings)
    tb.find_text = lambda query: ["not", "an", "object"]
    assert tb.dispatch("find_text", _q()).startswith("ERROR: find_text returned list, expected an object")


def test_empty_result_is_reported_not_passed_through(settings):  # noqa: F811
    tb = _tb(settings)
    tb.find_text = lambda query: {}
    assert tb.dispatch("find_text", _q()).startswith("ERROR: find_text returned an empty result")


def test_no_matches_comes_with_a_do_not_guess_hint(settings):  # noqa: F811
    res = json.loads(_tb(settings).dispatch("find_text", _q("leaderboard title that does not exist")))
    assert res["count"] == 0 and "Unresolved" in res["hint"]
    assert "shorter" in res["hint"]  # Week 3: one retry with a shorter query before giving up (R12)


def test_slow_tool_times_out(settings):  # noqa: F811
    tb = _tb(replace(settings, tool_timeout_s=0.1))
    tb.find_text = lambda query: time.sleep(1) or {"count": 0, "matches": []}
    t0 = time.monotonic()
    assert tb.dispatch("find_text", _q()) == "ERROR: find_text timed out after 0.1s; try again once or move on"
    assert time.monotonic() - t0 < 0.8


def test_apply_change_is_never_timed_out_while_the_developer_decides(settings):  # noqa: F811
    tb = _tb(replace(settings, tool_timeout_s=0.1), confirmer=lambda p: time.sleep(0.3) or True)
    pid = _propose(tb)["proposal_id"]
    assert json.loads(tb.dispatch("apply_change", json.dumps({"proposal_id": pid})))["applied"] is True


def test_run_continues_after_a_tool_crashes_mid_run(settings, tmp_path):  # noqa: F811
    tb = _tb(settings)
    tb.find_text = lambda query: (_ for _ in ()).throw(RuntimeError("boom"))
    client = FakeClient([_resp(tool=("find_text", {"query": "paywall"})), _resp(content="Unresolved: paywall")])
    tr = Tracer("t", runs_dir=tmp_path)
    out = run_raw("sys", "user", tb, tr, replace(settings, retry_base_s=0.0), client=client)
    assert out == "Unresolved: paywall"
    assert client.seen[1]["messages"][-1]["content"] == "ERROR: find_text failed: boom"
    summary = json.loads(tr.path.read_text().splitlines()[-1])
    assert summary["outcome"] == "done" and summary["errors"] == 1
