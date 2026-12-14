"""H03-T02: tool robustness of Telltale's own harness (retries, validated output, typed
errors, clean failures, actionable errors back to the model)."""

from __future__ import annotations

import pytest

from telltale_core import llm
from telltale_core.retry import RetryPolicy, retry_call
from telltale_scanner.harness.errors import for_model
from telltale_scanner.harness.selfwatch import SelfWatch
from telltale_scanner.naming.budget import LLMRunner

SCHEMA = {
    "type": "object",
    "properties": {"endpoints": {"type": "array"}},
    "required": ["endpoints"],
}
PROMPT = 'Name these.\n<repo_data>\n{"agent": "a", "endpoints": []}\n</repo_data>\n'
FAST = RetryPolicy(retries=3, base_s=1.0, max_s=8.0, total_s=30.0, jitter=True)


class Sleeps(list):
    def __call__(self, s: float) -> None:
        self.append(s)


def _runner(sleeps: Sleeps, **kw) -> LLMRunner:
    return LLMRunner(
        model="claude-code/sonnet",
        budget_usd=1.0,
        timeout_s=10,
        retry=kw.pop("retry", FAST),
        repair=kw.pop("repair", 1),
        sleep=sleeps,
        **kw,
    )


# --- G1: transient errors are retried with growing delays, visible in the trace ---------------


def test_H03_T02_G1_transient_529_retried_with_backoff_then_succeeds(fake_claude) -> None:
    fake_claude.mode("flaky:2")
    sleeps = Sleeps()
    watch = SelfWatch("sc_t02g1", enabled=False)
    runner = _runner(sleeps, watch=watch)
    res = runner.call("naming", PROMPT, SCHEMA, "sys")
    assert res is not None and res.parsed == {"endpoints": []}
    assert len(fake_claude.requests) == 3  # two 529s, then success
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0]  # growing delays
    assert 1.0 <= sleeps[0] <= 1.25 and 2.0 <= sleeps[1] <= 2.5  # base 1 s, x2, +≤25 % jitter
    assert [r["attempt"] for r in res.extra["retries"]] == [1, 2]
    assert "529" in res.extra["retries"][0]["error"]
    # visible in the trace: the runner's call record and the self-trace llm span
    assert runner.calls[-1].retries == 2 and runner.summary()["retries"] == 2
    span = next(s for s in watch.spans if s["event_type"] == "llm_call")
    assert span["attributes"]["telltale.retries"] == 2


def test_H03_T02_G1_extra_retry_caps_attempts_and_total_wait() -> None:
    calls, sleeps = [], Sleeps()

    def always_timeout() -> None:
        calls.append(1)
        raise llm.LLMTimeout("timed out")

    with pytest.raises(llm.LLMTimeout) as exc:
        retry_call(always_timeout, FAST, llm.is_retryable, sleep=sleeps)
    assert len(calls) == 4 and len(sleeps) == 3  # 1 + 3 retries
    assert all(s <= 8.0 * 1.25 for s in sleeps) and sum(sleeps) <= 30.0
    assert len(exc.value.retries) == 3
    # total-wait cap: with a 5 s budget only the first (≈1 s) and second (≈2 s) waits fit
    calls.clear()
    short = RetryPolicy(retries=10, base_s=1.0, max_s=8.0, total_s=5.0, jitter=False)
    with pytest.raises(llm.LLMTimeout):
        retry_call(always_timeout, short, llm.is_retryable, sleep=Sleeps())
    assert len(calls) == 3  # waits 1 + 2 = 3 s; the next (4 s) would pass 5 s


def test_H03_T02_G1_extra_retry_policy_from_config() -> None:
    from telltale_core.config import load_config

    s = load_config(overrides={"harness": {"retry_attempts": 5, "retry_max_s": 2.0}})
    p = RetryPolicy.from_settings(s)
    assert (p.retries, p.base_s, p.max_s, p.total_s) == (5, 1.0, 2.0, 30.0)
    d = load_config().harness
    assert (d.retry_attempts, d.retry_base_s, d.retry_max_s, d.retry_total_s) == (3, 1.0, 8.0, 30.0)


# --- B1: a killed tool process is a typed error, no hang, a clean failure reason --------------


def test_H03_T02_B1_killed_claude_is_typed_transient_and_ends_cleanly(fake_claude) -> None:
    fake_claude.mode("killed")
    with pytest.raises(llm.LLMTransient, match="killed by signal 9"):
        llm.complete("claude-code/sonnet", "hi", timeout_s=10)
    sleeps = Sleeps()
    runner = _runner(sleeps)
    assert runner.call("naming", PROMPT, SCHEMA, "sys") is None  # fail-soft: rule fallback
    assert len(fake_claude.requests) == 1 + 4  # the direct call + 1 attempt and 3 retries
    rec = runner.calls[-1]
    assert not rec.ok and rec.error_type == "LLMTransient" and rec.retries == 3
    assert any("after 3 retries" in w and "killed by signal" in w for w in runner.warnings)


# --- B2: malformed LLM JSON → one repair re-ask, then a validation failure (no crash) ---------


def test_H03_T02_B2_malformed_json_one_repair_then_validation_failure(fake_claude) -> None:
    fake_claude.mode("invalid")  # prose instead of JSON
    sleeps = Sleeps()
    runner = _runner(sleeps)
    assert runner.call("naming", PROMPT, SCHEMA, "sys") is None
    reqs = fake_claude.requests
    assert len(reqs) == 2  # first try + one repair re-ask; never retried by backoff
    assert sleeps == []
    assert "rejected by the schema validator" in reqs[1]["stdin"]
    assert "empty or non-JSON reply" in reqs[1]["stdin"]
    assert [c.repair for c in runner.calls] == [False, True]
    assert all(c.error_type == "LLMSchemaError" for c in runner.calls)
    assert any("invalid model output after 1 repair" in w for w in runner.warnings)


def test_H03_T02_B2_extra_wrong_shape_error_names_the_field(fake_claude) -> None:
    fake_claude.mode("badschema")
    with pytest.raises(llm.LLMSchemaError) as exc:
        llm.complete_structured("claude-code/sonnet", PROMPT, SCHEMA, repair=1)
    assert any(e.startswith("endpoints: ") and "array" in e for e in exc.value.errors)
    assert "endpoints: 'not-a-list' is not of type 'array'" in fake_claude.requests[1]["stdin"]


# --- B3: empty result (empty LLM answer) → a clean fallback, not a crash ----------------------


def test_H03_T02_B3_empty_llm_answer_falls_back_cleanly(fake_claude) -> None:
    fake_claude.mode("empty")
    runner = _runner(Sleeps())
    assert runner.call("naming", PROMPT, SCHEMA, "sys") is None
    assert len(fake_claude.requests) == 2
    assert runner.calls and all(not c.ok for c in runner.calls)


# --- B4: non-retryable errors (auth, schema) are never retried --------------------------------


def test_H03_T02_B4_auth_error_not_retried(fake_claude) -> None:
    fake_claude.mode("fail")  # "authentication failed", exit 1
    sleeps = Sleeps()
    with pytest.raises(llm.LLMAuthError):
        llm.complete("claude-code/sonnet", "hi", retry=FAST, sleep=sleeps)
    assert len(fake_claude.requests) == 1 and sleeps == []


def test_H03_T02_B4_classification() -> None:
    assert isinstance(llm.classify_failure("HTTP 401 invalid x-api-key"), llm.LLMAuthError)
    assert isinstance(llm.classify_failure("Not logged in · Please run /login"), llm.LLMAuthError)
    for transient in ("API Error: 529 Overloaded", "rate limit exceeded", "ECONNRESET"):
        assert llm.is_retryable(llm.classify_failure(transient))
    assert not llm.is_retryable(llm.classify_failure("unexpected output"))
    assert not llm.is_retryable(llm.LLMSchemaError("bad"))
    assert llm.is_retryable(llm.LLMTimeout("t"))
    calls = []

    def schema_fail() -> None:
        calls.append(1)
        raise llm.LLMSchemaError("bad")

    with pytest.raises(llm.LLMSchemaError):
        retry_call(schema_fail, FAST, llm.is_retryable, sleep=Sleeps())
    assert calls == [1]


# --- actionable errors back to the model (playbook: not a stack trace) ------------------------

TRACEBACK = """smoke: entry raised: Traceback (most recent call last):
  File "/private/var/folders/x/T/work/patches/sc_1/attempt-2/faqbot/assistant.py", line 12, in ask
    return parse(result)["usage"]["in_tok"]
  File "/Users/me/.venv/lib/python3.12/site-packages/telltale/capture.py", line 88, in wrap
    raise KeyError(key)
KeyError: 'in_tok'"""


def test_H03_T02_extra_errors_to_model_are_actionable_not_tracebacks() -> None:
    line = for_model(TRACEBACK)
    assert "Traceback" not in line and "\n" not in line
    assert line.startswith("smoke: KeyError: 'in_tok' at site-packages/telltale/capture.py:88")
    assert "/private/" not in line and "/Users/" not in line
    assert "| fix: a parse path reads a field that is not there" in line
    imp = for_model("ModuleNotFoundError: No module named 'telltale_parsers'")
    assert "fix: do not reference modules" in imp
    assert for_model("AST: app.py: line removed or changed: x = 1").endswith(
        "keep business code identical"
    )
    assert len(for_model("tests: " + "x" * 2000)) <= 300
