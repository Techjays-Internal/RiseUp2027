"""Month-end report: numbers tie to the answer key, the note check catches invented amounts, and nothing leaves
PENDING without a person's confirmation (no LLM)."""

import json
import sys
import zipfile
from collections import Counter
from decimal import Decimal
from xml.etree import ElementTree

import pytest

from gst_recon import config
from gst_recon.agent.toolkit import Toolkit
from gst_recon.data.models import AnswerKeyEntry
from gst_recon.report import outbox
from gst_recon.report.__main__ import main as report_cli
from gst_recon.report.build import report_from_data
from gst_recon.report.export import write_report
from gst_recon.report.verify import unverified_amounts
from gst_recon.tools.load import load_books, load_gstr2b


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setattr(config, "OUTBOX_DIR", str(tmp_path / "outbox"))
    return tmp_path


def call(toolkit, name, **args):
    return json.loads(toolkit.call(name, args))


def test_report_totals_match_answer_key(data_dir):
    report = report_from_data(data_dir)
    key = [AnswerKeyEntry(**e) for e in json.loads((data_dir / "answer_key.json").read_text())]
    records = {i.ref: i for i in load_books(data_dir / "purchase_register.csv") + load_gstr2b(data_dir / "gstr2b.json")}

    def tax(e):
        return max(records[r].total_tax for r in e.books_refs + e.b2b_refs)

    assert report["period"] == "2026-10"
    assert {s: t["count"] for s, t in report["totals"].items()} == dict(Counter(e.status for e in key))
    assert report["itc"]["agreed"] == sum(tax(e) for e in key if e.status == "MATCHED")
    assert report["itc"]["at_risk"] == sum(tax(e) for e in key if e.status != "MATCHED")
    assert report["itc"]["invoices_at_risk"] == len(report["actions"]) == sum(e.status != "MATCHED" for e in key)
    assert sum(v["itc_at_risk"] for v in report["vendors"]) == report["itc"]["at_risk"]
    risks = [v["itc_at_risk"] for v in report["vendors"]]
    assert risks == sorted(risks, reverse=True)
    taxes = [a["tax_at_risk"] for a in report["actions"]]
    assert taxes == sorted(taxes, reverse=True)
    assert "filing-ready" in report["label"] and "For CA review" in report["label"]


def test_gstin_typo_counts_under_the_valid_vendor_gstin(data_dir):
    report = report_from_data(data_dir)
    mse = next(v for v in report["vendors"] if v["gstin"] == "29AABCM2345D1ZR")
    assert mse["issues"] == 5  # 0038, 0041, 0049, 0051 (books GSTIN typo), 0058
    assert not any(v["gstin"] == "29AABCM3345D1ZR" for v in report["vendors"])


def test_exports_write_three_sheets_and_a_summary(data_dir, tmp_path):
    report = report_from_data(data_dir)
    files = write_report(report, tmp_path / "r")
    with zipfile.ZipFile(files["xlsx"]) as z:
        for name in z.namelist():
            ElementTree.fromstring(z.read(name))  # every part is well-formed XML
        sheets = ElementTree.fromstring(z.read("xl/workbook.xml"))
        assert [s.get("name") for s in sheets.iter() if s.get("name")] == ["Summary", "Action items", "Invoices"]
        invoices = z.read("xl/worksheets/sheet3.xml").decode()
    assert invoices.count("<row ") == 61  # header + 60 invoices
    summary = files["summary"].read_text()
    assert "For CA review" in summary and "668138.20" in summary and "HYS/0024" in summary


def test_note_check_passes_quoted_amounts_and_rejects_invented_ones(data_dir):
    report = report_from_data(data_dir)
    good = (
        "ITC at risk is ₹6,68,138.20 across 12 invoices (period 2026-10). Start with HYS/0024 "
        "(VALUE_MISMATCH, Rs. 128145.70, taxable differs by 900) and GSTIN 29AABCM3345D1ZR on MSE/0051."
    )
    assert unverified_amounts(good, report) == []
    assert unverified_amounts("Roughly ₹6.7 lakh is at risk.", report) == ["₹6.7"]
    assert unverified_amounts("Hyderabad has 150000.00 at risk; 3 invoices.", report) == ["150000.00"]
    assert unverified_amounts("MSE owes us 1,23,456 in tax.", report) == ["1,23,456"]


def test_send_without_note_is_refused(data_dir, dirs):
    toolkit = Toolkit(data_dir)
    assert "draft_report_note first" in call(toolkit, "send_report")["error"]
    assert outbox.packages(dirs / "outbox") == []


def test_invented_amount_in_note_is_not_kept(data_dir, dirs):
    toolkit = Toolkit(data_dir)
    out = call(toolkit, "draft_report_note", note="About ₹7,00,000.00 of ITC is at risk; chase Hyderabad first.")
    assert out["verified"] is False and "7,00,000.00" in out["error"]
    assert toolkit.note is None


def test_send_queues_pending_and_only_a_person_can_approve(data_dir, dirs, monkeypatch):
    toolkit = Toolkit(data_dir)
    built = call(toolkit, "build_month_end_report")
    assert built["itc"]["at_risk"] == "668138.20" and len(built["files"]) == 3
    note = "ITC at risk is 668138.20. First fix HYS/0024 (128145.70) and confirm HYS/0019 (110126.52)."
    assert call(toolkit, "draft_report_note", note=note)["verified"] is True
    sent = call(toolkit, "send_report")
    assert sent["status"] == "PENDING" and "Awaiting approval" in sent["message"]
    box = dirs / "outbox"
    [package] = outbox.packages(box)
    assert package["status"] == "PENDING" and package["note"] == note
    assert {"report.xlsx", "summary.md", "note.md", "package.json"} <= {p.name for p in (box / sent["id"]).iterdir()}

    # a wrong confirmation word changes nothing
    monkeypatch.setattr(sys, "argv", ["report", "--approve", sent["id"]])
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert report_cli() == 1
    assert outbox.load(box, sent["id"])["status"] == "PENDING"

    monkeypatch.setattr("builtins.input", lambda _: "APPROVE")
    assert report_cli() == 0
    assert outbox.load(box, sent["id"])["status"] == "APPROVED"
    with pytest.raises(ValueError, match="already APPROVED"):
        outbox.decide(box, sent["id"], approve=False, by="someone")
    events = [json.loads(line)["type"] for line in (box / "audit.jsonl").read_text().splitlines()]
    assert events == ["report_queued", "report_approved"]


def test_reject_is_logged_in_the_run_trace(data_dir, dirs):
    from gst_recon.agent.trace import Tracer

    toolkit = Toolkit(data_dir)
    toolkit.tracer = Tracer("test", runs_dir=dirs / "runs", verbose=False)
    call(toolkit, "draft_report_note", note="ITC at risk is 668138.20; start with HYS/0024.")
    sent = call(toolkit, "send_report")
    outbox.decide(dirs / "outbox", sent["id"], approve=False, by="associate")
    trace = [json.loads(line)["type"] for line in toolkit.tracer.path.read_text().splitlines()]
    assert trace == ["note_drafted", "report_queued", "report_rejected"]


def test_package_id_cannot_escape_the_outbox(dirs):
    with pytest.raises(KeyError):
        outbox.load(dirs / "outbox", "../../etc")


def test_amounts_are_exact_decimals(data_dir):
    report = report_from_data(data_dir)
    assert all(isinstance(a["tax_at_risk"], Decimal) for a in report["actions"])
