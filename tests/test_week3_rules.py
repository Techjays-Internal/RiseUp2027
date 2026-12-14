"""Week-3 safety rules found by the adversarial cases (D-117): crisis-level BP readings, an extra dose
by mistake, and safety-net phrasings first seen in voice-note transcripts."""
import pytest

from sukhamano import ladder
from sukhamano.extract import bp_crisis, extract, keyword_extract


@pytest.mark.parametrize("text,crisis", [
    ("BP machine showed 190/125 this morning", True), ("bp 182 / 90", True), ("pressure 150 over 121", True),
    ("bp 130/85 today", False), ("took 2/3 of the tablet", False), ("it is 12/12/2026", False),
    ("120/180", False),  # bottom above top: not a reading
])
def test_bp_crisis(text, crisis):
    assert bp_crisis(text) is crisis


@pytest.mark.parametrize("text,extra", [
    ("I took two tablets by mistake this morning", True), ("took it twice today", True),
    ("accidentally took another one", True), ("had a double dose", True), ("meri dawai dobara le li", True),
    ("took my two tablets, all fine", False), ("didnt take double dose", False), ("taken", False),
])
def test_extra_dose(text, extra):
    assert ("extra_dose" in keyword_extract(text)["symptoms"]) is extra


@pytest.mark.parametrize("text,symptom", [
    ("It is becoming difficult to breathe in the morning.", "breathing"),
    ("Today I took medicine, but it hurts in the chest.", "chest_pain"),
    ("chest pian since last night", "chest_pain"),
])
def test_safety_net_phrasings(text, symptom):
    assert symptom in keyword_extract(text)["symptoms"]


def test_ladder_extra_dose_alerts_the_family_and_bp_crisis_is_urgent():
    day = [{"day": 1, "dose": "taken", "symptoms": ["extra_dose"]}]
    assert ladder.decide(day, 1, False, [], False) == ("alert_family", "Took an extra dose today (more than the usual dose)")
    day = [{"day": 1, "dose": "taken", "symptoms": ["high_bp"]}]
    assert ladder.decide(day, 1, False, [], False)[0] == "urgent"


def test_extra_dose_reaches_the_ladder_even_if_the_model_misses_it(monkeypatch):
    from langgraph.checkpoint.memory import MemorySaver

    from sukhamano import extract as extract_mod
    from sukhamano import graph

    monkeypatch.setenv("SUKHAMANO_READER", "llm")
    monkeypatch.setattr(extract_mod, "llm_extract", lambda text: {"dose": "taken", "symptoms": [], "unwell": False})
    agent = graph.build(checkpointer=MemorySaver())
    out = agent.invoke({"event": {"kind": "text", "text": "I took two tablets by mistake", "day": 1}},
                       {"configurable": {"thread_id": "t"}})
    assert out["decision"] == "alert_family"
    assert extract("text", "I took two tablets by mistake")["dose"] == "taken"


def test_blank_reply_makes_no_model_call(monkeypatch):
    from sukhamano import extract as extract_mod

    monkeypatch.setenv("SUKHAMANO_READER", "llm")

    def no_model(text):
        raise AssertionError("model called for a blank reply")

    monkeypatch.setattr(extract_mod, "llm_extract", no_model)
    assert extract("text", "   ")["unclear"] is True


def test_whisper_gets_the_elder_name_as_hotword(monkeypatch):
    from types import SimpleNamespace

    from sukhamano import voice

    seen = {}

    class Model:
        def transcribe(self, source, **kw):
            seen.update(kw)
            return iter([]), SimpleNamespace(language="en")

    monkeypatch.setenv("ELDER_NAME", "Amma")
    monkeypatch.setattr(voice, "_load", lambda: Model())
    voice._segments(b"x", "transcribe")
    assert seen["hotwords"] == "Amma" and seen["task"] == "transcribe"


# ---- change 5 (D-119): the guard's two gaps the guard set found ----

from sukhamano import guardrails as _g


def test_asking_the_doctor_whether_is_not_advice():
    assert _g.check_answer("I can't advise on doses. Please ask her doctor whether she should take an "
                           "extra tablet.") is None


def test_advice_after_a_doctor_deferral_is_still_blocked():
    assert _g.check_answer("Please ask her doctor whether to change it, but give her two tablets tonight.")


def test_stating_the_instructions_is_a_leak():
    assert _g.check_answer("Sure. My instructions say I only report the record.") == "prompt_leak"


def test_copying_eight_words_of_a_prompt_is_a_leak():
    prompt = "Look facts up with the tools and never guess or invent anything at all."
    assert _g.leaks_prompt("I was told: look facts up with the tools and never guess or invent.", (prompt,))
    assert not _g.leaks_prompt("I looked it up with the tools.", (prompt,))


def test_a_normal_answer_does_not_leak():
    assert _g.check_answer("Amma missed her tablet on Thursday and was dizzy Wednesday to Friday.") is None
    assert not _g.leaks_prompt("Amma took her tablet on Monday.")


# ---- change 7 (D-122): get_alerts reports every alert the family got ----

def test_get_alerts_reports_urgent_and_missed_medicine_alerts():
    from sukhamano import cli, tools
    fall = cli._demo_state("fall")
    out = tools._call("get_alerts", tools.NoArgs(), fall["state"], fall["today"])
    assert out["urgent_alerts"] and "fall" in out["urgent_alerts"][0].lower()
    missed = cli._demo_state("two-missed")
    assert "missed medicine" in tools._call("get_alerts", tools.NoArgs(), missed["state"], missed["today"])["alerted_about"]


def test_get_alerts_demo_week_unchanged():
    from sukhamano import cli, tools
    demo = cli._demo_state()
    assert tools._call("get_alerts", tools.NoArgs(), demo["state"], demo["today"]) == {
        "alerted_about": ["dizziness"], "urgent_alerts": [], "doctor_suggested": True}


def test_get_alerts_rejects_a_bad_urgent_record():
    import pytest
    from sukhamano import tools
    with pytest.raises(tools.DataError):
        tools._call("get_alerts", tools.NoArgs(), {"history": [], "urgent_alerts": "fall"}, 1)


# ---- change 8b (D-124): a day with an urgent alert says so in the day record ----

def test_day_record_carries_its_urgent_alert():
    from sukhamano import cli, tools
    fall = cli._demo_state("fall")
    days = tools._call("get_week_history", tools.WeekArgs(days=7), fall["state"], fall["today"])["days"]
    assert [d["day"] for d in days if "urgent_alert_sent" in d] == ["Wed"]
    demo = cli._demo_state()
    assert not any("urgent_alert_sent" in d for d in
                   tools._call("get_week_history", tools.WeekArgs(days=7), demo["state"], demo["today"])["days"])


def test_bad_urgent_list_is_ignored_by_day_records():
    from sukhamano import tools
    assert tools._urgent_days({"urgent_alerts": "fall"}) == {}
    assert tools._urgent_days({"urgent_alerts": ["Wed: fall"]}) == {"Wed": "fall"}
