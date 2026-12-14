from sukhamano.ladder import decide


def rec(day, dose="taken", symptoms=()):
    return {"day": day, "dose": dose, "symptoms": list(symptoms)}


def d(history, today, silent=False, alerted=(), doctor=False):
    return decide(history, today, silent, list(alerted), doctor)[0]


def test_all_good():
    assert d([rec(1)], 1) == "all_good"


def test_silence_follows_up():
    assert d([rec(2, "unknown")], 2, silent=True) == "follow_up"


def test_single_missed_dose_follows_up():
    assert d([rec(1, "missed")], 1) == "follow_up"


def test_new_symptom_follows_up():
    assert d([rec(3, symptoms=["dizziness"])], 3) == "follow_up"


def test_repeat_symptom_alerts_family():
    h = [rec(3, symptoms=["dizziness"]), rec(4, "missed", ["dizziness"])]
    decision, reason = decide(h, 4, False, [], False)
    assert decision == "alert_family"
    assert "medicine missed today" in reason


def test_missed_twice_alerts_family():
    assert d([rec(1, "missed"), rec(3, "missed")], 3) == "alert_family"


def test_symptom_outside_week_does_not_count():
    assert d([rec(1, symptoms=["dizziness"]), rec(9, symptoms=["dizziness"])], 9) == "follow_up"


def test_persisting_after_alert_suggests_doctor():
    h = [rec(4, symptoms=["dizziness"]), rec(5, symptoms=["dizziness"])]
    assert d(h, 5, alerted=["dizziness"]) == "suggest_doctor"


def test_doctor_suggested_once_then_alerts():
    h = [rec(4, symptoms=["dizziness"]), rec(5, symptoms=["dizziness"])]
    assert d(h, 5, alerted=["dizziness"], doctor=True) == "alert_family"


def test_red_flag_beats_everything():
    assert d([rec(1, symptoms=["chest_pain"])], 1, alerted=["chest_pain"]) == "urgent"


def test_no_record_today_is_all_good():
    assert decide([], 1, False, [], False) == ("all_good", "Nothing to act on")


def test_missed_reason_names_days():
    assert decide([rec(1, "missed"), rec(3, "missed")], 3, False, [], False)[1] == \
        "Medicine missed on 2 days this week (Mon and Wed)"
