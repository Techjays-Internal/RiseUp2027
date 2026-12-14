"""Classical ML baseline: tiny synthetic data, no SR-BH needed."""
import pandas as pd
import pytest

pytest.importorskip("sklearn")
from baseline.ml_baseline import flagged_ips, grade_case, request_text, train_model   # noqa: E402


def frame(rows):
    return pd.DataFrame(rows, columns=["request_id", "src_ip", "method", "path", "body"])


def test_request_text_joins_method_path_and_body_and_ignores_the_user_agent():
    t = request_text(frame([("r1", "1.1.1.1", "GET", "/a?x=1", None)]).assign(user_agent="sqlmap"))
    assert t.iloc[0] == "GET /a?x=1 " and "sqlmap" not in t.iloc[0]


def test_the_model_separates_obvious_sqli_from_ordinary_pages():
    good = [f"GET /products/{i}?page={i % 5}" for i in range(60)] + [f"GET /blog/post-{i}/" for i in range(60)]
    bad = [f"GET /search?q=1' OR {i}={i}-- " for i in range(60)] + [f"GET /a?id={i} UNION SELECT user,pass FROM users" for i in range(60)]
    m = train_model(good + bad, [0] * len(good) + [1] * len(bad))
    p = m.predict(["GET /products/9?page=2", "GET /search?q=5' OR 7=7-- "])
    assert list(p) == [0, 1]


def test_an_ip_is_reported_only_with_enough_flagged_requests():
    df = frame([(f"r{i}", "9.9.9.9", "GET", "/x", None) for i in range(4)] + [(f"s{i}", "8.8.8.8", "GET", "/y", None) for i in range(2)])
    flags = pd.Series([True] * 6, index=df.index)
    assert flagged_ips(df, flags, min_flagged=3) == {"9.9.9.9"}
    assert flagged_ips(df, flags, min_flagged=1) == {"9.9.9.9", "8.8.8.8"}


def test_grade_case_counts_requests_and_ips_against_the_key():
    df = frame([("a1", "6.6.6.6", "GET", "/", None), ("a2", "6.6.6.6", "GET", "/", None), ("b1", "7.7.7.7", "GET", "/", None), ("c1", "5.5.5.5", "GET", "/", None)])
    key = {"expected_verdicts": ["attack"], "attacker_ips": ["6.6.6.6"], "attack_request_ids": ["a1", "a2"]}
    flags = pd.Series([True, False, True, False], index=df.index)     # one attack row found, one benign row wrongly flagged
    g = grade_case(key, df, flags, min_flagged=1)
    assert (g["tp"], g["fp"], g["fn"]) == (1, 1, 1)
    assert g["reported_ips"] == ["6.6.6.6", "7.7.7.7"] and g["ip_recall"] == 1.0 and g["ip_precision"] == 0.5
    assert g["verdict"] == "attack" and g["verdict_correct"] is True


def test_a_benign_case_with_a_flagged_ip_is_a_false_alarm():
    df = frame([("b1", "7.7.7.7", "GET", "/", None)] * 3)
    key = {"expected_verdicts": ["benign"], "attacker_ips": [], "attack_request_ids": []}
    g = grade_case(key, df, pd.Series([True] * 3, index=df.index), min_flagged=3)
    assert g["verdict"] == "attack" and g["verdict_correct"] is False and g["false_alarm"] is True
    g = grade_case(key, df, pd.Series([False] * 3, index=df.index), min_flagged=3)
    assert g["verdict"] == "benign" and g["verdict_correct"] is True and g["false_alarm"] is False


def test_ip_precision_is_taken_over_attack_cases_only_and_counts_silence_as_zero():
    """Same definition as the agent's scorecard: attack cases only; an attack case with nothing reported scores 0."""
    from baseline.ml_baseline import summarise_cases
    rows = [{"case": "a", "ip_recall": 1.0, "ip_precision": 1.0, "false_alarm": False, "verdict_correct": True, "tp": 1, "fp": 0, "fn": 0},
            {"case": "b", "ip_recall": 0.0, "ip_precision": None, "false_alarm": False, "verdict_correct": False, "tp": 0, "fp": 0, "fn": 3},
            {"case": "c", "ip_recall": None, "ip_precision": None, "false_alarm": True, "verdict_correct": False, "tp": 0, "fp": 5, "fn": 0}]
    s = summarise_cases(rows)
    assert s["ip_precision"] == 0.5 and s["ip_recall"] == 0.5
