from datetime import datetime, timezone

import pytest

from agent.timewindow import resolve_window

LO = datetime(2020, 7, 16, 0, 0, tzinfo=timezone.utc)
HI = datetime(2020, 7, 18, 23, 59, tzinfo=timezone.utc)
NO_LLM = lambda *a: None  # noqa: E731


def w(msg):
    return resolve_window(msg, LO, HI, llm=NO_LLM)


def t(day, h, m=0):
    return datetime(2020, 7, day, h, m, tzinfo=timezone.utc)


@pytest.mark.parametrize("msg,start,end", [
    ("how is my last 6 hours looking?", HI.replace(hour=17, minute=59), HI),
    ("check last two days logs", t(16, 23, 59), HI),
    ("check the last hour", t(18, 22, 59), HI),
    ("past 30 minutes", t(18, 23, 29), HI),
    ("between Jul 17 10:00 and Jul 17 14:00", t(17, 10), t(17, 14)),
    ("from July 16 14:00 to 15:30", t(16, 14), t(16, 15, 30)),
    ("between Jul 18 10pm and 11:30pm", t(18, 22), t(18, 23, 30)),
    ("check Jul 16 2pm to 5pm", t(16, 14), t(16, 17)),
    ("between 2020-07-17 00:00 and 2020-07-17 06:00", t(17, 0), t(17, 6)),
    ("what happened yesterday", t(17, 0), t(18, 0)),
    ("on july 17", t(17, 0), t(18, 0)),
])
def test_phrasings(msg, start, end):
    r = w(msg)
    assert r.clarify is None and (r.start, r.end) == (start, end)


def test_date_only_range_includes_the_whole_end_day():
    r = w("check between 2020-07-17 and 2020-07-18")
    assert r.start == t(17, 0) and r.end == HI  # end-of-day is clamped to the data


def test_out_of_range_and_backwards_ask_instead_of_guessing():
    assert "no data" in w("between Jul 20 and Jul 21").clarify
    assert "before it starts" in w("from 18 July 9am to 12 July").clarify


def test_no_time_given_defaults_to_last_6_hours_and_says_so():
    r = w("is anything wrong?")
    assert r.end == HI and (r.end - r.start).total_seconds() == 6 * 3600 and "no time range" in r.note


def test_model_fallback_is_used_only_when_rules_do_not_match():
    called = []
    resolve_window("anything odd lately", LO, HI, llm=lambda *a: called.append(1) or None)
    assert called  # rules found no time, so the model was asked
    called.clear()
    resolve_window("last 6 hours", LO, HI, llm=lambda *a: called.append(1))
    assert not called
