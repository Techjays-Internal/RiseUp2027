"""Offline tests for the LLM judge: parsing, validation, agreement statistics, label loading."""
import csv
import json
from types import SimpleNamespace

import pytest

from evals import judge


def tool_msg(args, name="submit_judgement"):
    call = SimpleNamespace(function=SimpleNamespace(name=name, arguments=json.dumps(args)))
    return SimpleNamespace(tool_calls=[call], content=None)


class FakeClient:
    """Returns queued messages as chat completions; records the requests."""

    def __init__(self, messages):
        self.queue = list(messages)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.requests.append(kw)
        msg = self.queue.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                               usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=100))


def test_parse_tool_call():
    j = judge.parse_judgement(tool_msg({"summary_label": "Good", "fix_label": "partial", "reason": "ok"}))
    assert j == {"summary_label": "good", "fix_label": "partial", "reason": "ok"}


def test_parse_json_in_text_fallback():
    msg = SimpleNamespace(tool_calls=None,
                          content='Here: {"summary_label": "bad", "fix_label": "bad", "reason": "wrong cause"}')
    assert judge.parse_judgement(msg)["summary_label"] == "bad"


@pytest.mark.parametrize("args", [{"summary_label": "great", "fix_label": "good"}, {"fix_label": "good"}])
def test_invalid_labels_rejected(args):
    with pytest.raises(ValueError):
        judge.parse_judgement(tool_msg(args))


def test_judge_one_retries_malformed_reply_and_prices_it():
    client = FakeClient([SimpleNamespace(tool_calls=None, content="no json here"),
                         tool_msg({"summary_label": "good", "fix_label": "good", "reason": "fine"})])
    alert, expected = judge.case_inputs("s07_bad_code_deploy")
    out = judge.judge_one(client, "claude/sonnet", alert, expected, {"summary": "x", "suggested_fix": "y"})
    assert out["summary_label"] == "good" and len(client.requests) == 2
    assert out["prompt_tokens"] == 2000 and out["cost_usd"] > 0
    req = client.requests[0]
    assert req["tool_choice"] == "required" and "temperature" not in req and "max_tokens" not in req
    assert "bad_code_deploy" in req["messages"][1]["content"]  # answer key is in the prompt


def test_cohen_kappa():
    assert judge.cohen_kappa(["good", "bad"], ["good", "bad"]) == 1.0
    assert judge.cohen_kappa(["good", "good", "bad", "bad"], ["good", "bad", "good", "bad"]) == 0.0
    # 3/4 observed; marginals h=(g3,b1), j=(g2,b2) -> pe=(3*2+1*2)/16=0.5 -> kappa=0.5
    assert judge.cohen_kappa(["good", "good", "good", "bad"], ["good", "good", "bad", "bad"]) == 0.5
    assert judge.cohen_kappa([], []) is None


def test_confusion():
    m = judge.confusion(["good", "bad"], ["partial", "bad"])
    assert m["good"]["partial"] == 1 and m["bad"]["bad"] == 1 and m["good"]["good"] == 0


def write_csv(path, rows):
    cols = ["id", "run", "case", "summary_label", "fix_label", "label_note"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def test_empty_labels_refused(tmp_path):
    p = tmp_path / "l.csv"
    write_csv(p, [{"id": "L01", "run": "week2-raw", "case": "s07_bad_code_deploy__r1"}])
    with pytest.raises(judge.LabelsError, match="No hand labels yet"):
        judge.load_labels(p)


def test_bad_label_value_refused(tmp_path):
    p = tmp_path / "l.csv"
    write_csv(p, [{"id": "L01", "summary_label": "ok", "fix_label": "good"}])
    with pytest.raises(judge.LabelsError, match="L01"):
        judge.load_labels(p)


def test_shipped_label_sheet_is_well_formed():
    rows = list(csv.DictReader(open(judge.LABELS_DIR / "hand_labels.csv", newline="")))
    assert len(rows) >= 15
    for r in rows:
        result = judge.ROOT / "runs" / r["run"] / "results" / f"{r['case']}.json"
        assert result.exists() and json.loads(result.read_text())["report"], r["id"]


def test_run_labels_writes_agreement(tmp_path):
    p = tmp_path / "l.csv"
    write_csv(p, [{"id": "L01", "run": "week2-raw", "case": "s07_bad_code_deploy__r1",
                   "summary_label": "good", "fix_label": "good"},
                  {"id": "L02", "run": "week2-raw", "case": "s27_no_incident_b__r1",
                   "summary_label": "bad", "fix_label": "partial"}])
    client = FakeClient([tool_msg({"summary_label": "good", "fix_label": "good", "reason": "a"}),
                         tool_msg({"summary_label": "bad", "fix_label": "bad", "reason": "b"})])
    report = judge.run_labels(p, "claude/sonnet", client=client, parallel=1, out_dir=tmp_path)
    assert "summary | 2/2 (100%)" in report and "fix | 1/2 (50%)" in report
    assert "L02" in report and (tmp_path / "agreement.md").exists()
