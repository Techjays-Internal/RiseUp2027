"""M04-T03 — Token counter sensor."""

from __future__ import annotations

from telltale_sensors.builtin.token_counter import rollup_tokens
from telltale_sensors.config import parse_config
from telltale_sensors.engine import Engine
from telltale_sensors.history import Baseline, NoHistory, StaticHistory

AGENT = {"telltale.agent": "support-agent"}


def _engine(history=None) -> Engine:
    return Engine(config=parse_config({}), history=history or NoHistory())


def _words_engine(history=None, factor: float = 1.5) -> Engine:
    """The D-16 words estimator (D-18 keeps it as `estimator: words`)."""
    cfg = parse_config(
        {"sensors": {"token_counter": {"estimator": "words", "estimate_factor": factor}}}
    )
    return Engine(config=cfg, history=history or NoHistory())


def _llm(factory, tokens, session="s1", **kw):
    return factory.ctx("llm_call", input="hi", session=session, attrs=AGENT, tokens=tokens, **kw)


def test_M04_T03_G1_session_at_4x_median_flags_spike(factory) -> None:
    history = StaticHistory({"support-agent": {"tokens": [900, 1000, 1000, 1100, 1000, 950]}})
    engine = _engine(history)
    for step in range(1, 5):  # 4 x 1000 tokens = 4x the median of 1000
        engine.process(_llm(factory, {"input": 800, "output": 200}, step=step))
    found = [g for g in engine.findings() if g.finding.label == "token_spike"]
    assert len(found) == 1
    g = found[0]
    assert g.finding.severity == "medium"
    assert g.finding.sensor == "token_counter"
    assert g.value == 4.0
    assert g.finding.step == 4  # crossed 3x on the 4th call
    assert "4.0x" in g.finding.text.what


def test_M04_T03_G1_spike_flagged_once_per_session(factory) -> None:
    history = StaticHistory({"support-agent": {"tokens": [100] * 5}})
    engine = _engine(history)
    for _ in range(10):
        engine.process(_llm(factory, {"input": 100}))
    spikes = [g for g in engine.findings() if g.finding.label == "token_spike"]
    assert len(spikes) == 1 and spikes[0].finding.occurrences == 1


def test_M04_T03_G2_info_readings_sum_to_session_totals(factory) -> None:
    engine = _engine()
    spans = []
    total = 0
    for i, tokens in enumerate(
        [
            {"input": 640, "output": 80, "cache_read": 0, "cache_write": 0},
            {"input": 950, "output": 120, "cache_read": 300},
            {"input": 10, "output": 5, "cache_write": 40},
        ]
    ):
        ctx = _llm(factory, tokens, step=i + 1)
        spans.append(ctx.span)
        readings = engine.process(ctx)
        token_readings = [r for r in readings if r.label == "tokens"]
        assert len(token_readings) == 1 and token_readings[0].severity == "info"
        total += token_readings[0].value
    assert total == 640 + 80 + 950 + 120 + 300 + 10 + 5 + 40
    assert total == rollup_tokens(spans).session.total
    assert total == engine.session_stats.get("s1").tokens
    assert engine.findings() == []  # info readings never become findings


def test_M04_T03_B1_three_prior_sessions_no_spike(factory) -> None:
    history = StaticHistory({"support-agent": {"tokens": [100, 100, 100]}})
    engine = _engine(history)
    for _ in range(5):
        engine.process(_llm(factory, {"input": 1000}))  # 50x the median
    assert [g for g in engine.findings() if g.finding.label == "token_spike"] == []


def test_M04_T03_B1_no_history_no_spike(factory) -> None:
    engine = _engine()
    for _ in range(5):
        engine.process(_llm(factory, {"input": 100_000}))
    assert engine.findings() == []


def test_M04_T03_B2_missing_token_fields_no_exact_reading(factory) -> None:
    """Amended by D-16: no *exact* token reading (an estimated one when text exists), no error."""
    engine = _engine()
    readings = engine.process(factory.ctx("llm_call", input="hi there", attrs=AGENT))
    mine = [r for r in readings if r.sensor == "token_counter"]
    assert [r for r in mine if r.label == "tokens"] == []
    assert [r.label for r in mine] == ["tokens.estimated"]
    assert engine.session_stats.get("s1").tokens == 0  # exact total stays exact-only


def test_M04_T03_B2_missing_token_fields_and_no_text_no_reading(factory) -> None:
    engine = _engine()
    readings = engine.process(factory.ctx("llm_call", attrs=AGENT))
    assert [r for r in readings if r.sensor == "token_counter"] == []
    assert engine.session_stats.get("s1").tokens == 0
    assert engine.session_stats.get("s1").estimated_tokens == 0


def test_M04_T03_D16_estimate_is_words_times_factor(factory) -> None:
    engine = _words_engine()
    ctx = factory.ctx("llm_call", input="one two three four", output="five six", attrs=AGENT)
    (r,) = [r for r in engine.process(ctx) if r.sensor == "token_counter"]
    assert r.label == "tokens.estimated" and r.severity == "info"
    assert r.value == 9.0  # 6 words x 1.5
    assert "≥ ≈9" in r.evidence.excerpt and "lower bound" in r.evidence.excerpt
    assert engine.session_stats.get("s1").estimated_tokens == 9
    assert engine.findings() == []  # info readings never become findings


def test_M04_T03_D16_json_payload_counts_string_values_only(factory) -> None:
    from telltale_sensors.builtin.token_counter import captured_words

    msgs = '[{"role": "user", "content": "fix the failing test please"}]'
    assert captured_words(msgs) == 1 + 5  # "user" + five content words; keys not counted
    assert captured_words("not json [at all") == 4
    assert captured_words(None) == 0 and captured_words("   ") == 0


def test_M04_T03_D16_factor_and_switch_from_config(factory) -> None:
    cfg = parse_config(
        {"sensors": {"token_counter": {"estimator": "words", "estimate_factor": 2.0}}}
    )
    engine = Engine(config=cfg, history=NoHistory())
    (r,) = engine.process(factory.ctx("llm_call", input="a b c", attrs=AGENT))
    assert r.value == 6.0
    off = Engine(
        config=parse_config({"sensors": {"token_counter": {"estimate": False}}}),
        history=NoHistory(),
    )
    assert off.process(factory.ctx("llm_call", input="a b c", attrs=AGENT)) == []


def test_M04_T03_D16_exact_spans_get_no_estimate(factory) -> None:
    engine = _engine()
    readings = engine.process(_llm(factory, {"input": 10, "output": 2}))
    assert [r.label for r in readings if r.sensor == "token_counter"] == ["tokens"]
    assert engine.session_stats.get("s1").estimated_tokens == 0


def test_M04_T03_D16_spike_with_estimates_says_so(factory) -> None:
    history = StaticHistory({"support-agent": {"tokens": [100] * 5}})
    engine = _words_engine(history)
    words = " ".join(["word"] * 100)  # 150 estimated tokens per call
    readings = []
    for step in range(1, 4):
        readings += engine.process(factory.ctx("llm_call", input=words, attrs=AGENT, step=step))
    spikes = [g for g in engine.findings() if g.finding.label == "token_spike"]
    assert len(spikes) == 1
    assert spikes[0].value == 4.5  # 450 estimated / median 100
    assert engine.session_stats.get("s1").tokens == 0  # exact total untouched
    (spike,) = [r for r in readings if r.label == "token_spike"]
    assert "spike computed with estimated tokens" in spike.evidence.excerpt
    assert "lower bound" in spike.evidence.excerpt


def test_M04_T03_D16_exact_spike_evidence_has_no_estimate_note(factory) -> None:
    history = StaticHistory({"support-agent": {"tokens": [100] * 5}})
    engine = _engine(history)
    readings = []
    for _ in range(4):
        readings += engine.process(_llm(factory, {"input": 100}))
    (spike,) = [r for r in readings if r.label == "token_spike"]
    assert "estimated" not in spike.evidence.excerpt


def test_M04_T03_D18_default_estimator_is_the_local_tokenizer(factory) -> None:
    from telltale_sensors.tokenize import TOKENIZER_NAME, tokenizer_count

    engine = _engine()
    text = "Refactor the parser so that nested lists are handled, then run the tests."
    (r,) = engine.process(factory.ctx("llm_call", input=text, attrs=AGENT))
    assert r.label == "tokens.estimated"
    expected = tokenizer_count(text)
    assert expected and r.value == float(expected)
    assert f"tokenizer {TOKENIZER_NAME}" in r.evidence.excerpt  # method recorded
    assert engine.session_stats.get("s1").tokens == 0  # exact stays exact-only
    cfg = parse_config({}).sensor("token_counter")
    assert cfg.estimator == "tokenizer" and cfg.estimate_factor == 2.0


def test_M04_T03_D18_tokenizer_counts_json_string_values(factory) -> None:
    from telltale_sensors.tokenize import tokenizer_count

    engine = _engine()
    msgs = '[{"role": "user", "content": "fix the failing test please"}]'
    (r,) = engine.process(factory.ctx("llm_call", input=msgs, attrs=AGENT))
    assert r.value == float(tokenizer_count("user\nfix the failing test please"))


def test_M04_T03_D18_tokenizer_unavailable_fails_open_to_words(factory, monkeypatch) -> None:
    from telltale_sensors import tokenize

    monkeypatch.setattr(tokenize, "TOKENIZER_FILE", tokenize.TOKENIZER_FILE.with_name("nope.gz"))
    holder = tokenize._TokenizerHolder()
    monkeypatch.setattr(tokenize, "TOKENIZER", holder)
    engine = _engine()
    (r,) = engine.process(factory.ctx("llm_call", input="a b c d", attrs=AGENT))
    assert r.value == 8.0  # 4 words x default factor 2.0
    assert "words x 2 (tokenizer unavailable)" in r.evidence.excerpt
    assert holder.error


def test_M04_T03_D18_anthropic_api_off_without_key_uses_tokenizer(factory, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg = parse_config(
        {"sensors": {"token_counter": {"estimator": "anthropic_api", "anthropic_model": "m"}}}
    )
    engine = Engine(config=cfg, history=NoHistory())
    (r,) = engine.process(factory.ctx("llm_call", input="hello there", attrs=AGENT))
    assert "tokenizer" in r.evidence.excerpt and "anthropic_api off" in r.evidence.excerpt


def test_M04_T03_D18_anthropic_api_never_blocks_and_updates_total(factory, monkeypatch) -> None:
    import threading
    import time

    from telltale_sensors.builtin import token_counter as tc
    from telltale_sensors.tokenize import ApiCounter

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    release = threading.Event()
    seen = {}

    def slow_post(url, headers, body, timeout):  # noqa: ANN001, ANN202
        seen.update(url=url, model=body["model"], key=headers["x-api-key"])
        release.wait(5)
        return 42

    real_init = ApiCounter.__init__

    def init(self, **kw):  # noqa: ANN001, ANN202
        real_init(self, **kw, post=slow_post)

    monkeypatch.setattr(ApiCounter, "__init__", init)
    monkeypatch.setattr(tc.TokenCounter, "_api_counter", None)
    cfg = parse_config(
        {"sensors": {"token_counter": {"estimator": "anthropic_api", "anthropic_model": "m-1"}}}
    )
    engine = Engine(config=cfg, history=NoHistory())
    t0 = time.perf_counter()
    (r,) = engine.process(factory.ctx("llm_call", input="count these words", attrs=AGENT))
    assert time.perf_counter() - t0 < 0.5  # the API call is in the background
    assert "anthropic_api count pending" in r.evidence.excerpt
    state = engine.session_stats.get("s1")
    assert state.estimated_tokens == int(r.value)  # tokenizer count until the API answers
    release.set()
    deadline = time.monotonic() + 5
    while state.estimated_tokens != 42 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert state.estimated_tokens == 42
    assert seen["url"].endswith("/v1/messages/count_tokens") and seen["model"] == "m-1"
    assert state.tokens == 0


def test_M04_T03_D18_tokenizer_p95_under_1ms_for_a_typical_span() -> None:
    """D-18 requirement; D-09: p95 over many iterations, GC-overlapping samples excluded."""
    import gc
    import time

    from telltale_sensors.tokenize import payload_text, tokenizer_count

    msg = (
        '[{"role": "user", "content": "The export button on the reports page does nothing '
        "when the date range spans two months. Please find the bug in reports/export.py, "
        'fix it, and add a regression test."}, {"role": "assistant", "content": "'
        + "I will read the file and check the date handling. " * 12
        + '"}]'
    )  # ≈ 1 KB, a typical model-call payload
    tokenizer_count("warm up")
    pauses: list[tuple[float, float]] = []
    start: list[float] = []

    def cb(phase, info):  # noqa: ANN001, ANN202
        if phase == "start":
            start.append(time.perf_counter())
        elif start:
            pauses.append((start.pop(), time.perf_counter()))

    gc.callbacks.append(cb)
    try:
        times = []
        for _ in range(500):
            t0 = time.perf_counter()
            tokenizer_count(payload_text(msg))
            t1 = time.perf_counter()
            if not any(a < t1 and b > t0 for a, b in pauses):
                times.append((t1 - t0) * 1000)
    finally:
        gc.callbacks.remove(cb)
    times.sort()
    p95 = times[int(len(times) * 0.95)]
    print(f"\ntokenizer p95 {p95:.3f} ms, worst {times[-1]:.3f} ms, n={len(times)}")
    assert p95 < 1.0


def test_M04_T03_extra_rollups_by_endpoint_and_model(factory) -> None:
    a = factory.span("llm_call", endpoint_id="ep_aaaaaa", tokens={"input": 10, "output": 1})
    b = factory.span("llm_call", endpoint_id="ep_bbbbbb", tokens={"input": 20})
    c = factory.span("llm_call", endpoint_id="ep_aaaaaa", tokens={"input": 5})
    d = factory.span("tool_call")  # no tokens
    a.model, b.model, c.model = "claude-sonnet", "gpt-4o", "claude-sonnet"
    r = rollup_tokens([a, b, c, d])
    assert r.session.total == 36 and r.session.calls == 3
    assert r.by_endpoint["ep_aaaaaa"].total == 16 and r.by_endpoint["ep_aaaaaa"].calls == 2
    assert r.by_model["gpt-4o"].input == 20
    assert r.by_model["claude-sonnet"].output == 1


def test_M04_T03_extra_custom_factor_from_config(factory) -> None:
    history = StaticHistory({"support-agent": {"tokens": [100] * 5}})
    cfg = parse_config({"sensors": {"token_counter": {"spike_factor": 10}}})
    engine = Engine(config=cfg, history=history)
    for _ in range(5):
        engine.process(_llm(factory, {"input": 100}))  # 5x < 10x
    assert engine.findings() == []


def test_M04_T03_extra_baselines_are_per_agent(factory) -> None:
    class OneAgent:
        def baseline(self, agent, metric):
            return Baseline(100, 10) if agent == "other-agent" else None

    engine = _engine(OneAgent())
    for _ in range(5):
        engine.process(_llm(factory, {"input": 1000}))
    assert engine.findings() == []
