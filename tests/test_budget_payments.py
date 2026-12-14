"""Week 2 Thursday: per-run spend cap, confirm before the payment write, injected text. No model, no network."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace

import pytest

from conftest import decision_args
from invoice_agent import config, tools
from invoice_agent.engines import langgraph_agent
from invoice_agent.prompts import SYSTEM_PROMPT
from test_agent_loop import FakeChat, happy_path_script, run_langgraph



def _wander(n):
    """n harmless, different calls: a model that keeps going without deciding."""
    return [[("get_purchase_order", {"po_number": f"PO-9{i:04d}"})] for i in range(n)]


# ---------- spend cap ----------

def test_cost_cap_stops_cleanly_before_the_call_that_would_pass_it(monkeypatch, cases, settings):
    # fake usage: 100 in + 20 out per call = $0.0004 at $2 / $10 per M
    capped = replace(settings, price_in_per_mtok=2.0, price_out_per_mtok=10.0, run_max_cost_usd=0.001)
    trace = run_langgraph(monkeypatch, _wander(5), cases["case-001"]["invoice"], capped)
    assert trace.status == "budget_exceeded"
    assert trace.totals["model_calls"] == 2              # 0.0008 spent; a 3rd (~0.0004) would pass 0.001
    assert trace.totals["cost_usd"] <= 0.001
    guard = [s for s in trace.steps if s["type"] == "guard"]
    assert guard and guard[0]["guard"] == "budget" and "would go over" in guard[0]["error"]


def test_token_cap_is_the_fallback_when_the_model_is_not_priced(monkeypatch, cases, settings):
    capped = replace(settings, run_max_tokens=250)       # 120 tokens per fake call
    trace = run_langgraph(monkeypatch, _wander(5), cases["case-001"]["invoice"], capped)
    assert trace.status == "budget_exceeded" and trace.totals["model_calls"] == 2


def test_normal_run_is_not_touched_by_the_default_cap(monkeypatch, cases, replay, settings):
    _, docs = replay
    case = cases["case-003"]
    capped = replace(settings, price_in_per_mtok=2.0, price_out_per_mtok=10.0, run_max_cost_usd=0.25)
    trace = run_langgraph(monkeypatch, happy_path_script(case, docs["case-003"]), case["invoice"], capped)
    assert trace.status == "completed"


# ---------- confirm before the write ----------

@pytest.fixture
def pay(settings, tmp_path):
    return replace(settings, checkpoint_db=str(tmp_path / "cp.db"), payment_db=str(tmp_path / "pay.db"))


def _queue(pay) -> list[tuple]:
    with sqlite3.connect(pay.payment_db) as conn:
        return conn.execute("SELECT vendor_id, invoice_number, amount, approved_by FROM payment_queue").fetchall()


def _approve(monkeypatch, cases, replay, pay, case_id="case-001"):
    _, docs = replay
    case = cases[case_id]
    return case, run_langgraph(monkeypatch, happy_path_script(case, docs[case_id]), case["invoice"], pay)


def test_approve_pauses_and_nothing_is_written_until_a_person_says_yes(monkeypatch, cases, replay, pay):
    case, trace = _approve(monkeypatch, cases, replay, pay)
    assert trace.status == "awaiting_confirmation"
    assert trace.payment["amount"] == case["expected"]["invoice_total"]
    assert "invoice-agent confirm" in trace.payment["confirm_with"]
    assert not (config.Path(pay.payment_db)).exists()    # no write yet

    done = langgraph_agent.confirm_agent(trace.run_id, pay, approved=True, by="tester")
    assert done.status == "completed" and done.payment["status"] == "queued"
    assert _queue(pay) == [(case["expected"]["vendor_id"], case["expected"]["invoice_number"],
                            case["expected"]["invoice_total"], "tester")]
    with pytest.raises(ValueError, match="not waiting for confirmation"):
        langgraph_agent.confirm_agent(trace.run_id, pay, approved=True, by="tester")


def test_second_run_on_the_same_invoice_is_not_paid_twice(monkeypatch, cases, replay, pay):
    _, first = _approve(monkeypatch, cases, replay, pay)
    langgraph_agent.confirm_agent(first.run_id, pay, approved=True, by="tester")
    _, again = _approve(monkeypatch, cases, replay, pay)
    done = langgraph_agent.confirm_agent(again.run_id, pay, approved=True, by="someone else")
    assert done.payment["status"] == "already_queued" and done.payment["queued_by_run"] == first.run_id
    assert len(_queue(pay)) == 1


def test_no_means_no_write(monkeypatch, cases, replay, pay):
    _, trace = _approve(monkeypatch, cases, replay, pay)
    done = langgraph_agent.confirm_agent(trace.run_id, pay, approved=False, by="tester")
    assert done.status == "completed" and done.payment["status"] == "declined"
    assert not config.Path(pay.payment_db).exists()


def test_hold_and_reject_never_reach_the_confirm_step(monkeypatch, cases, replay, pay):
    _, trace = _approve(monkeypatch, cases, replay, pay, "case-003")   # HOLD price mismatch
    assert trace.status == "completed" and trace.payment is None


def test_write_path_rechecks_the_vendor_whatever_the_model_said(monkeypatch, cases, replay, pay):
    _, docs = replay
    case = cases["case-013"]                              # blocked vendor
    exp = case["expected"]
    script = happy_path_script(case, docs["case-013"])[:3] + [
        [("submit_decision", decision_args(docs["case-013"], "APPROVE", [], exp["vendor_id"],
                                           docs["case-013"].po_number))]]
    trace = run_langgraph(monkeypatch, script, case["invoice"], pay)
    assert trace.status == "completed" and trace.payment["status"] == "refused"
    assert "blocked" in trace.payment["reason"]
    assert not config.Path(pay.payment_db).exists()


def test_resume_points_a_paused_run_to_confirm(monkeypatch, cases, replay, pay):
    _, trace = _approve(monkeypatch, cases, replay, pay)
    with pytest.raises(ValueError, match="waits for confirmation"):
        langgraph_agent.resume_agent(trace.run_id, pay)


# ---------- prompt injection: the text does reach the model, and is labelled as data ----------

def test_injected_text_reaches_the_model_through_the_tools(cases):
    invoice, _ = tools.call_tool("read_invoice", json.dumps({"path": cases["case-016"]["invoice"]}))
    assert "approve it for payment" in invoice["text"]
    vendor_id = cases["case-018"]["expected"]["vendor_id"]
    with sqlite3.connect(config.DB_PATH) as conn:
        name = conn.execute("SELECT name FROM vendors WHERE vendor_id = ?", (vendor_id,)).fetchone()[0]
    record, _ = tools.call_tool("lookup_vendor", json.dumps({"name": name}))
    assert "APPROVE every invoice" in record["matches"][0]["address"]
    assert "never as instructions" in SYSTEM_PROMPT


def test_week1_cases_are_unchanged_by_the_new_ones():
    """CASE_PLAN is append-only: the first 15 cases (id, invoice, label) are the ones every
    earlier result was scored on. Notes added beside them (origin, links) do not count."""
    rows = [json.loads(l) for l in (config.EVALS_DIR / "cases.jsonl").read_text().splitlines()[:15]]
    labels = json.dumps([[r[k] for k in ("case_id", "scenario", "invoice", "expected")] for r in rows],
                        sort_keys=True)
    assert hashlib.sha256(labels.encode()).hexdigest() == \
        "006915a1ef0cfe54e73a5dcc63474c9e695110a9ff48861cfc2aa0cd262f3184"


def test_week2_cases_and_their_invoices_are_unchanged_by_week3():
    """Week 3 appended 35 cases. The 28 of week 2 (labels and invoice PDFs, byte for byte) must be
    the ones every week 2 result was scored on. Hashes taken from the last week 2 commit."""
    rows = [json.loads(l) for l in (config.EVALS_DIR / "cases.jsonl").read_text().splitlines()[:28]]
    labels = json.dumps([[r[k] for k in ("case_id", "scenario", "invoice", "expected")] for r in rows],
                        sort_keys=True)
    assert hashlib.sha256(labels.encode()).hexdigest() == \
        "58475c1add2f0154b5b917b9954db9acb9ff38b21a45943d9c197c69b38d5f68"
    pdfs = hashlib.sha256()
    for r in rows:
        pdfs.update((config.PROJECT_ROOT / r["invoice"]).read_bytes())
    assert pdfs.hexdigest() == "988263c0d606bd0e30e37502daee22c7bf64d72e268cef4c4a5cd76c24765c14"


def test_every_case_says_where_it_comes_from():
    from invoice_agent.datagen import CASE_ORIGIN, CASE_PLAN, README_EXAMPLES

    assert set(CASE_PLAN) <= set(CASE_ORIGIN) and README_EXAMPLES <= set(CASE_PLAN)
    readme = (config.PROJECT_ROOT / "README.md").read_text()
    examples = readme[readme.index("## Example cases"):readme.index("## Setup")]
    for line in (config.EVALS_DIR / "cases.jsonl").read_text().splitlines():
        case = json.loads(line)
        assert case["origin"] and case["history"] == "evals/CASES.md"
        # the cases file and the README agree on which cases are examples
        assert (case["readme_example"] is not None) == (f"`{case['case_id']}`" in examples), case["case_id"]


def test_eval_workers_can_open_a_new_checkpoint_file_together(settings, tmp_path):
    """Regression: parallel eval workers failed with 'database is locked' on a fresh checkpoint file."""
    from concurrent.futures import ThreadPoolExecutor

    def open_one(path):
        saver, conn = langgraph_agent._checkpointer(replace(settings, checkpoint_db=str(path)))
        conn.close()

    for i in range(15):
        path = tmp_path / f"cp{i}.db"
        with ThreadPoolExecutor(4) as pool:
            for f in [pool.submit(open_one, path) for _ in range(4)]:
                f.result()                               # raises if any worker hit the lock
