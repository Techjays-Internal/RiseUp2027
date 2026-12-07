"""D-16 calibration suite: recorded real usage → measured words→tokens factor."""

from __future__ import annotations

from telltale_evals.suite import EvalContext
from telltale_evals.suites import tokens as T


def test_M14_D16_calibration_reports_measured_factor_from_recorded_usage() -> None:
    rows = T.load()
    assert {r["side"] for r in rows} == {"echo", "generated"}
    assert all(r["tokens"] > 0 and r["words"] > 0 for r in rows)
    result = T.tokens_calibration(EvalContext())  # offline: recorded samples, no spend
    m = {x.name: x for x in result.metrics}
    measured = m["measured tokens per word (echo)"].value
    assert 1.0 < measured < 10.0
    assert m["words estimator factor (default; D-18)"].value == 2.0  # D-18 amended D-16's 1.5
    assert m["lowest measured tokens per word (a factor ≤ this stays a lower bound)"].value > 1.5


def test_M14_D16_words_match_the_token_counter() -> None:
    from telltale_sensors.builtin.token_counter import captured_words

    text = '[{"role": "user", "content": "two words"}]'
    assert T.words(text) == captured_words(text) == 3


def test_M14_D18_tokenizer_calibrated_against_real_claude_and_no_thinking() -> None:
    result = T.tokens_calibration(EvalContext())
    m = {x.name: x for x in result.metrics}
    ratio = m["real Claude tokens per claude-legacy-bpe token (pooled)"].value
    assert 1.0 < ratio < 2.0  # the local tokenizer is a lower bound, far tighter than words
    assert m["thinking tokens in calibration output_tokens"].value == 0


def test_M14_D18_token_estimate_benchmark_row_under_1ms() -> None:
    result = T.perf_tokenizer(EvalContext(fast=True))
    (row,) = [x for x in result.metrics if x.target == "perf.token_estimate_p95_ms"]
    assert row.value < 1.0
