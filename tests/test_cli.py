from sukhamano import cli


def test_eval_golden_set_passes(capsys):
    # Keywords alone pass every case except the 7 paraphrases added to show what the model reader adds (D-118)
    # and some of the blind holdout-round3 and holdout-round4 cases (not tuned to the keyword rules).
    assert cli.main(["eval"]) == 1
    out = capsys.readouterr().out
    assert "77/90 passed (86%) · set: golden" in out and "failures by category: wrong_decision" in out
    failed = [line.split()[0] for line in out.splitlines() if " FAIL " in line]
    assert len(failed) == 13 and all(f.startswith(("para-", "h3-", "h4-")) for f in failed)


def test_golden_set_is_25_plus_with_sources():
    cases = cli.load_cases("golden")
    assert len(cases) >= 25 and len({c["id"] for c in cases}) == len(cases)
    assert [c["id"] for c in cases[:5]] == ["taken-tap", "new-symptom", "repeat-symptom-alert",
                                            "persists-after-alert", "ambiguous-tired"]
    assert [c.get("readme") for c in cases[:5]] == [1, 2, 3, 4, 5]
    assert {c["source"] for c in cases} == {"readme", "week1-judge", "week1-review", "regression", "week2-failures",
                                              "week2-judge", "week3-adversarial", "week3-weakening", "holdout-round3", "holdout-round4"}
    assert all(c["split"] in ("dev", "holdout") for c in cases) and sum(c["split"] == "holdout" for c in cases) == 40
    assert all(c["source"] == "readme" for c in cases[:5]) and all("readme" not in c for c in cases[5:])


def test_regression_set_names_golden_cases():
    golden = {c["id"]: c for c in cli.load_cases("golden")}
    regression = cli.load_cases("regression")
    assert len(regression) == 15
    assert all(c == golden[c["id"]] for c in regression)


def test_eval_regression_set_passes(capsys):
    assert cli.main(["eval", "--set", "regression"]) == 0
    assert "15/15 passed (100%) · set: regression" in capsys.readouterr().out


def test_ask_prints_decisions(capsys):
    assert cli.main(["ask", "feeling dizzy", "dizzy again, skipped my BP tablet"]) == 0
    out = capsys.readouterr().out
    assert "decision: follow_up" in out and "decision: alert_family" in out


def test_qa_needs_the_model(capsys):
    assert cli.main(["qa", "how was she?"]) == 2
    assert "needs the model" in capsys.readouterr().out


def test_eval_writes_report(tmp_path, capsys):
    import json

    report = tmp_path / "r.json"
    assert cli.main(["eval", "--report", str(report)]) == 1
    data = json.loads(report.read_text())
    assert data["passed"] == 77 and data["total"] == 90 and data["reader"] == "keywords"
    assert data["categories"] == {"wrong_decision": 11, "wrong_reason": 2}
    assert {"id", "source", "expected", "got", "reason", "passed", "category"} <= set(data["cases"][0])
    assert data["cases"][0]["source"] == "readme" and data["cases"][0]["category"] is None


def test_decision_category():
    case = {"expect": "alert_family", "reason_contains": "Medicine missed"}
    assert cli.decision_category(case, "alert_family", "Medicine missed on 2 days") is None
    assert cli.decision_category(case, "follow_up", "Medicine missed on 2 days") == "wrong_decision"
    assert cli.decision_category(case, "alert_family", "dizziness on 2 days") == "wrong_reason"
    assert cli.decision_category({"expect": "urgent"}, "urgent", "anything") is None


def test_eval_reports_failure_categories(monkeypatch, tmp_path, capsys):
    """A reader that reads every reply as "taken, fine" fails cases; each failure gets a category."""
    import json

    from sukhamano import extract

    monkeypatch.setattr(extract, "llm_extract", lambda text: {"dose": "taken", "symptoms": [], "unwell": False})
    report = tmp_path / "r.json"
    assert cli.main(["eval", "--llm", "--report", str(report)]) == 1
    out = capsys.readouterr().out
    data = json.loads(report.read_text())
    cases = {c["id"]: c for c in data["cases"]}
    assert cases["new-symptom"]["category"] == "wrong_decision"
    assert cases["no-chest-pain-still-urgent"]["passed"]  # red flags are read by keywords too
    assert sum(data["categories"].values()) == data["total"] - data["passed"] > 0
    assert "new-symptom                  follow_up       all_good        FAIL [wrong_decision]" in out
    assert "failures by category: wrong_decision" in out
    assert extract.llm_extract("x") == {"dose": "taken", "symptoms": [], "unwell": False}  # cache removed


def test_llm_eval_reads_each_distinct_reply_once(monkeypatch, capsys):
    from sukhamano import extract

    seen = []

    def reader(text):
        seen.append(text)
        return {"dose": "unknown", "symptoms": [], "unwell": False}

    monkeypatch.setattr(extract, "llm_extract", reader)
    cli.main(["eval", "--llm"])
    texts = [m[2] for c in cli.load_cases("golden") for m in c["messages"] if m[1] == "text" and m[2].strip()]
    assert sorted(seen) == sorted(set(texts)) and len(seen) < len(texts)
    assert extract.llm_extract is reader


def test_llm_flag_switches_the_reader(monkeypatch, capsys):
    import os

    from sukhamano import extract

    monkeypatch.setattr(extract, "llm_extract", lambda text: {"dose": "taken", "symptoms": [], "unwell": False})
    assert cli.main(["ask", "--llm", "all fine today"]) == 0
    out = capsys.readouterr().out
    assert "reader: model" in out and "decision: all_good" in out  # fake reader: no backend calls
    assert os.environ.pop("SUKHAMANO_READER") == "llm"


def test_week_never_sends(monkeypatch, capsys):
    from sukhamano import runtime, whatsapp

    monkeypatch.setenv("WHATSAPP_TOKEN", "real-token")
    calls = []
    monkeypatch.setattr(whatsapp.httpx, "post", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(runtime.time, "sleep", lambda s: None)
    assert cli.main(["week", "0"]) == 0
    assert calls == []  # printed, not posted
