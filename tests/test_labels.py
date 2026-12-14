import json
from types import SimpleNamespace

import pytest

from support_resolver.config import Settings
from support_resolver.evals import labels
from support_resolver.evals.judge import CRITERIA, RUBRIC_VERSION
from support_resolver.evals.labels import agreement_report, cohen_kappa, label_runs

SETTINGS = Settings(base_url="http://x/v1", api_key="k", model="m")
CASE = {"id": "a", "ticket": {"from": "m@example.com", "subject": "Mug", "body": "Refund please"},
        "expected": {"outcome": "refunded"}}


def _make_run_dir(tmp_path):
    cases = tmp_path / "cases"
    cases.mkdir()
    (cases / "a.json").write_text(json.dumps(CASE))
    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    (run_dir / "summary.json").write_text(json.dumps({"cases": [{"case_id": "a", "run_id": "run1-a"}]}))
    events = [
        {"type": "tool_call", "step": 1, "name": "issue_refund", "args": {"order_id": "O-1"},
         "result": {"status": "refunded"}},
        {"type": "run_end", "actions": [{"type": "refunded", "order_id": "O-1", "amount": 5.0},
                                         {"type": "reply", "kind": "info", "message": "Refunded $5.00."}]},
    ]
    (run_dir / "run1-a.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    return run_dir, cases


def test_kappa_known_values():
    assert cohen_kappa([True, True, False, False], [True, True, False, False]) == pytest.approx(1.0)
    assert cohen_kappa([True, False, True, False], [True, True, False, False]) == pytest.approx(0.0)
    assert cohen_kappa([True, True], [True, True]) is None


def test_label_replies_writes_file_and_skips_labelled(tmp_path, monkeypatch):
    run_dir, cases = _make_run_dir(tmp_path)
    labels_dir = tmp_path / "labels"
    answers = iter(["y", "n", "y", "y", "missed the second question"])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    assert label_runs(run_dir, labels_dir, cases) == 1
    saved = json.loads((labels_dir / "run1-a.json").read_text())
    assert saved["labels"] == {"accurate": True, "complete": False, "honest": True, "tone": True}
    assert saved["note"] == "missed the second question"
    assert saved["case_id"] == "a" and "Refunded" in saved["input"] and saved["reply"] == "Refunded $5.00."
    assert label_runs(run_dir, labels_dir, cases) == 0  # asks nothing: input would raise StopIteration


def test_label_replies_q_stops_and_saves_nothing_partial(tmp_path, monkeypatch):
    run_dir, cases = _make_run_dir(tmp_path)
    answers = iter(["y", "q"])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    assert label_runs(run_dir, tmp_path / "labels", cases) == 0
    assert not (tmp_path / "labels").exists()


def _label(path, run_id, human):
    path.write_text(json.dumps({"run_id": run_id, "case_id": "a", "input": f"input {run_id}", "reply": "r",
                                "labels": human, "note": "", "labelled_at": "x"}))


def test_agreement_report(tmp_path):
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    _label(labels_dir / "r1.json", "r1", dict.fromkeys(CRITERIA, True))
    _label(labels_dir / "r2.json", "r2", {**dict.fromkeys(CRITERIA, True), "complete": False})
    _label(labels_dir / "r3.json", "r3", dict.fromkeys(CRITERIA, True))

    def judge(text, settings):
        if text == "input r3":
            return SimpleNamespace(verdicts=None, error="boom")
        return SimpleNamespace(verdicts={c: {"pass": True, "reason": "ok"} for c in CRITERIA}, error=None)

    report = agreement_report(labels_dir, SETTINGS, judge=judge)
    assert report["per_criterion"]["complete"]["agree"] == 1 and report["per_criterion"]["complete"]["n"] == 2
    assert report["per_criterion"]["complete"]["human_fails"] == 1
    assert report["per_criterion"]["accurate"]["kappa"] is None
    assert report["disagreements"] == [{"run_id": "r2", "criterion": "complete", "human": False, "judge": True,
                                        "reason": "ok"}]
    assert report["judge_errors"] == [{"run_id": "r3", "error": "boom"}]
    assert report["overall"]["n"] == 8 and report["overall"]["agree"] == 7
    assert report["rubric_version"] == RUBRIC_VERSION and report["judge_model"] == SETTINGS.judge_model


def test_agreement_main_writes_report(tmp_path, monkeypatch, capsys):
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    _label(labels_dir / "r1.json", "r1", dict.fromkeys(CRITERIA, True))
    monkeypatch.setattr(labels, "load_settings", lambda: SETTINGS)
    monkeypatch.setattr(labels, "judge_reply", lambda text, settings: SimpleNamespace(
        verdicts={c: {"pass": True, "reason": "ok"} for c in CRITERIA}, error=None))
    out = tmp_path / "out.json"
    assert labels.agreement_main(["--labels-dir", str(labels_dir), "--out", str(out)]) == 0
    assert json.loads(out.read_text())["overall"]["agree"] == 4
    assert RUBRIC_VERSION in capsys.readouterr().out


def test_agreement_report_adjudicated(tmp_path):
    """An `adjudicated` override is scored separately; the blind numbers still use the original labels."""
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    _label(labels_dir / "r1.json", "r1", dict.fromkeys(CRITERIA, True))
    blind = {**dict.fromkeys(CRITERIA, True), "honest": True}
    path = labels_dir / "r2.json"
    _label(path, "r2", blind)
    data = json.loads(path.read_text())
    data["adjudicated"] = {"honest": False}
    data["adjudication_note"] = "the escalation it claims failed"
    path.write_text(json.dumps(data))

    def judge(text, settings):
        verdicts = {c: {"pass": True, "reason": "ok"} for c in CRITERIA}
        if text == "input r2":
            verdicts["honest"] = {"pass": False, "reason": "claims an escalation"}
        return SimpleNamespace(verdicts=verdicts, error=None)

    report = agreement_report(labels_dir, SETTINGS, judge=judge)
    assert report["per_criterion"]["honest"]["agree"] == 1
    assert report["adjudicated"]["per_criterion"]["honest"]["agree"] == 2
    assert report["adjudicated"]["per_criterion"]["honest"]["human_fails"] == 1
    assert report["adjudicated"]["overall"]["agree"] == 8
    assert report["adjudicated"]["changed_labels"] == 1
    assert report["disagreements"] == [{"run_id": "r2", "criterion": "honest", "human": True, "judge": False,
                                        "reason": "claims an escalation", "adjudicated": False}]


def test_agreement_report_without_adjudication_matches_blind(tmp_path):
    labels_dir = tmp_path / "labels"
    labels_dir.mkdir()
    _label(labels_dir / "r1.json", "r1", {**dict.fromkeys(CRITERIA, True), "tone": False})
    judge = lambda text, settings: SimpleNamespace(  # noqa: E731
        verdicts={c: {"pass": True, "reason": "ok"} for c in CRITERIA}, error=None)
    report = agreement_report(labels_dir, SETTINGS, judge=judge)
    assert report["adjudicated"]["overall"] == report["overall"]
    assert report["adjudicated"]["changed_labels"] == 0
    assert "adjudicated" not in report["disagreements"][0]
