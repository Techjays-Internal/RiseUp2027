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
    assert 12 <= len(cases) <= 20
    assert len({c["id"] for c in cases}) == len(cases)
    assert all(c["checks"].get("must_call") for c in cases)


def test_min_tool_calls_is_a_trajectory_check():
    from types import SimpleNamespace

    from evals.run_evals import check_result

    one_call = SimpleNamespace(answer="x", tool_calls=[{"name": "lookup_invoice"}], stats={"model_calls": 2})
    assert check_result(one_call, {"min_tool_calls": 2}) == ["min_tool_calls 2 (got 1)"]
    assert check_result(one_call, {"min_tool_calls": 1}) == []
