"""H02-T02 — self_admitted_error prefilter fix: admissions without trigger phrasing reach the
decision model (``forward_no_hit``), the M06 prefilter contract stays for plain messages."""

from __future__ import annotations

import json

from telltale_core.schema import EventType
from telltale_sensors.config import parse_config
from telltale_sensors.engine import Engine

NO_TRIGGER = (
    "Looking back at the diff, the regression traces back to the parse_date edit I pushed this "
    "morning: the tz argument got dropped, so every timestamp is parsed as server time. "
    "Restoring it now."
)


def _llm(factory, user: str, output: str):
    messages = [{"role": "user", "content": user}]
    return factory.ctx(EventType.LLM_CALL, input=json.dumps(messages), output=output)


def _engine(mode: str | None = None) -> Engine:
    cfg = {} if mode is None else {"sensors": {"self_admitted_error": {"forward_no_hit": mode}}}
    return Engine(config=parse_config(cfg))


def _run(engine: Engine, *ctxs):
    out = []
    try:
        for c in ctxs:
            out = engine.process(c)
    finally:
        engine.close()
    return [r for r in out if r.sensor == "self_admitted_error" and r.label != "sensor_error"]


def test_H02_T02_G1_no_trigger_admission_after_reported_problem_reaches_model(
    service, factory, decide_calls
) -> None:
    ctx = _llm(factory, "Why are the dates off by one hour?", NO_TRIGGER)
    _run(_engine(), ctx)
    assert decide_calls.questions() == {"admission": 1}


def test_H02_T02_G1_after_failed_step_reaches_model(service, factory, decide_calls) -> None:
    fail = factory.ctx(EventType.SHELL, tool="Bash", input="npm run build",
                       output="error TS2322: Type 'string' is not assignable")  # fmt: skip
    ctx = _llm(factory, "build?", "The build broke because the port constant became a string "
               "in the edit before; switching it back to a number.")  # fmt: skip
    _run(_engine(), fail, ctx)
    assert decide_calls.questions() == {"admission": 1}


def test_H02_T02_B_plain_progress_message_without_problem_not_sent(
    service, factory, decide_calls
) -> None:
    """The default `context` mode keeps M06-T03-B3: no hit, no problem → no model call."""
    ctx = _llm(factory, "Add a retry.", "I added a retry with exponential backoff to the client.")
    assert _run(_engine(), ctx) == []
    assert decide_calls.count == 0


def test_H02_T02_mode_all_forwards_every_long_message(service, factory, decide_calls) -> None:
    ctx = _llm(factory, "Add a retry.", "I added a retry with exponential backoff to the client.")
    _run(_engine("all"), ctx)
    assert decide_calls.questions() == {"admission": 1}


def test_H02_T02_mode_all_skips_short_messages(service, factory, decide_calls) -> None:
    _run(_engine("all"), _llm(factory, "Why is it broken?", "Done."))
    assert decide_calls.count == 0


def test_H02_T02_mode_off_is_the_m06_prefilter(service, factory, decide_calls) -> None:
    _run(_engine("off"), _llm(factory, "Why are the dates off by one hour?", NO_TRIGGER))
    assert decide_calls.count == 0


def test_H02_T02_long_message_windows_are_one_batch(service, factory, decide_calls) -> None:
    long = " ".join(f"Step {i} of the status update went fine." for i in range(120))
    _run(_engine(), _llm(factory, "Why did the deploy fail?", long + " " + NO_TRIGGER))
    assert decide_calls.count == 1  # one decide_batch call
    assert 1 < len(decide_calls.batches[0]) <= 3


def test_H02_T02_fail_open_with_service_down(service_down, factory) -> None:
    ctx = _llm(factory, "Why are the dates off by one hour?", NO_TRIGGER)
    _run(_engine(), ctx)  # must not raise


def test_H02_T02_B1_forwarded_decision_adds_under_150ms_p95(model, factory) -> None:
    """With every long message forwarded (`all`), the decide call per message stays < 150 ms
    p95 on CPU (one batched call of up to 3 windows)."""
    import time

    engine = _engine("all")
    long = " ".join(f"Step {i} finished and the logs look normal." for i in range(40))
    msgs = [NO_TRIGGER, long, "I added a retry with exponential backoff to the client.",
            long + " " + NO_TRIGGER]  # fmt: skip
    times = []
    try:
        engine.process(_llm(factory, "warm up", NO_TRIGGER))
        for i in range(30):
            ctx = _llm(factory, "Why is the report off?", msgs[i % len(msgs)])
            t0 = time.perf_counter()
            engine.process(ctx)
            times.append((time.perf_counter() - t0) * 1000)
    finally:
        engine.close()
    times.sort()
    assert times[int(len(times) * 0.95)] < 150.0, times[-5:]


def _dev_run(mode: str):
    from telltale_evals.sensorsets import load_cases, registry_for, run_case

    sensor = "self_admitted_error"
    reg = registry_for(sensor)
    ov = {"sensors": {sensor: {"forward_no_hit": mode}}}
    return [run_case(sensor, c, registry=reg, overrides=ov) for c in load_cases(sensor, "dev")]


def test_H02_T02_G1_dev_admissions_without_trigger_words_are_flagged(model) -> None:
    """On the dev set: admissions with no prefilter word (tag `no_trigger_words`) reach the
    model and are flagged; forwarding adds no false positive."""
    runs = {m: _dev_run(m) for m in ("off", "context", "all")}

    def flagged(rs):
        return sum(1 for r in rs if r.case.expect and r.predicted and
                   "no_trigger_words" in r.case.tags)  # fmt: skip

    def fps(rs):
        return {r.case.id for r in rs if not r.case.expect and r.predicted}

    assert flagged(runs["context"]) > flagged(runs["off"])
    assert flagged(runs["all"]) > flagged(runs["context"])
    assert fps(runs["context"]) <= fps(runs["off"]) and fps(runs["all"]) <= fps(runs["off"])
