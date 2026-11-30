from sukhamano import cli


def test_eval_golden_set_passes(capsys):
    assert cli.main(["eval"]) == 0
    assert "15/15 passed (100%) · set: golden" in capsys.readouterr().out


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
    assert cli.main(["eval", "--report", str(report)]) == 0
    data = json.loads(report.read_text())
    assert data["passed"] == data["total"] == 15 and data["reader"] == "keywords"
    assert {"id", "expected", "got", "reason", "passed"} <= set(data["cases"][0])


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
