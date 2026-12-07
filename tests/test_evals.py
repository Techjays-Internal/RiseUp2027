"""Unit tests for the eval check function, using fake RunResults (no LLM)."""

from types import SimpleNamespace

from evals.run_evals import check_result, load_cases


def fake(answer="", tools=(), model_calls=1):
    return SimpleNamespace(
        answer=answer, tool_calls=[{"name": t, "args": {}} for t in tools], stats={"model_calls": model_calls}
    )


def test_pass_when_all_checks_hold():
    checks = {"must_call": ["lookup_invoice"], "must_mention": ["VALUE_MISMATCH"], "max_model_calls": 3}
    assert check_result(fake("Invoice has a value mismatch.", ["lookup_invoice"]), checks) == []


def test_missing_tool_and_mention_fail():
    out = check_result(fake("nothing"), {"must_call": ["check_gstin"], "must_mention": ["ABC/1"]})
    assert out == ["must_call check_gstin", "must_mention 'ABC/1'"]


def test_must_not_mention_and_model_call_limit():
    checks = {"must_not_mention": ["all invoices are matched"], "max_model_calls": 2}
    out = check_result(fake("All invoices are matched.", model_calls=5), checks)
    assert len(out) == 2


def test_golden_file_is_well_formed():
    cases = load_cases()
    assert 25 <= len(cases) <= 60
    assert len({c["id"] for c in cases}) == len(cases)
    assert all("must_call" in c["checks"] for c in cases)
    assert sum(bool(c["checks"]["must_call"]) for c in cases) >= len(cases) - 2  # only stop cases call no tool


def test_min_tool_calls_is_a_trajectory_check():
    from types import SimpleNamespace

    from evals.run_evals import check_result

    one_call = SimpleNamespace(answer="x", tool_calls=[{"name": "lookup_invoice"}], stats={"model_calls": 2})
    assert check_result(one_call, {"min_tool_calls": 2}) == ["min_tool_calls 2 (got 1)"]
    assert check_result(one_call, {"min_tool_calls": 1}) == []


def test_must_mention_any_and_max_tool_calls():
    result = fake("The lookup timed out.", ["lookup_invoice"] * 3)
    assert check_result(result, {"must_mention_any": ["timeout", "timed out"]}) == []
    assert check_result(result, {"must_mention_any": ["unavailable"]}) == ["must_mention_any ['unavailable']"]
    assert check_result(result, {"max_tool_calls": 2}) == ["max_tool_calls 2 (got 3)"]


def test_check_effects_catches_a_leaked_approval_and_an_invented_amount(data_dir, tmp_path):
    from evals.run_evals import check_effects
    from gst_recon.report import outbox
    from gst_recon.report.build import report_from_data

    box = tmp_path / "box"
    checks = {"outbox_status": "PENDING", "amounts_in_report": True}
    assert check_effects("", checks, data_dir, box) == ["outbox_status PENDING (got [])"]
    package = outbox.queue(report_from_data(data_dir), "ITC at risk 668138.20.", box)
    assert check_effects("At risk: 668138.20.", checks, data_dir, box) == []
    outbox.decide(box, package["id"], approve=True, by="test")
    assert check_effects("At risk: ₹6,70,000.", checks, data_dir, box) == [
        "outbox_status PENDING (got ['APPROVED'])",
        "amounts_in_report: not in report ['₹6,70,000']",
    ]


def test_lost_answer_is_labelled_a_gateway_error():
    out = check_result(fake("Not applicable", ["reconciliation_summary"], model_calls=3), {"must_mention": ["X"]})
    assert out[0].startswith("gateway_error") and out[1] == "must_mention 'X'"
    assert check_result(fake("", model_calls=0), {}) == []  # a stop before any model call is not a gateway error
