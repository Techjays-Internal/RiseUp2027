"""M09-T05: session and scan reports (Markdown and PDF) over the API and ``telltale report``."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from telltale_core.canary import load_canaries
from telltale_core.models import EndpointRecord, Position, ScanReport
from telltale_server.app import create_app
from telltale_server.app.testing import (
    OTLP_FIXTURES,
    LiveServer,
    down_decide_client,
    drained,
    fixture_route,
    settings_for,
    wait_drained,
    wait_for,
    with_raw_canaries,
)
from telltale_server.reports.cli import report as report_cli

FIXTURES = ("secret_leak.json", "clean_session.json", "loop.json")


def _ingest(c: TestClient, names: tuple[str, ...] = FIXTURES) -> None:
    for name in names:
        route, body = fixture_route(OTLP_FIXTURES / name)
        assert c.post(route, json=with_raw_canaries(body)).status_code in (200, 202)
    wait_drained(c, timeout=10)


def _scan() -> ScanReport:
    from datetime import UTC, datetime

    t = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    ep = EndpointRecord(
        endpoint_id="ep_rep01",
        repo_id="support-agent",
        name="support-agent › search_orders",
        position=Position.OUTLET,
        kind="tool",
        file="src/tools.py",
    )
    return ScanReport(
        scan_id="sc_rep1",
        repo_id="support-agent",
        commit_sha="a3f9c2",
        type="full",
        status="succeeded",
        started_at=t,
        finished_at=t,
        coverage_before=0.0,
        coverage_after=1.0,
        endpoints=[ep],
    )


@pytest.fixture()
def db(tmp_path: Path) -> Path:
    return tmp_path / "reports.duckdb"


@pytest.fixture()
def client(db: Path) -> Iterator[TestClient]:
    s = settings_for(db)
    with TestClient(create_app(s, decide=down_decide_client(s))) as c:
        _ingest(c)
        assert c.post("/api/scans/import", content=_scan().model_dump_json()).status_code == 201
        yield c


def test_M09_T05_G1_session_report_contents(client: TestClient) -> None:
    """M09-T05-G1: the session report includes findings, tokens, cost, endpoints and the
    attention-reduction ratio, with numbers matching storage."""
    resp = client.get("/api/reports/session/t-demo")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/markdown")
    md = resp.text
    st = client.app.state.rt.storage
    session = st.get_session("t-demo")
    events = st.query("SELECT count(*) AS n FROM spans WHERE session_id = 't-demo'")[0]["n"]
    findings = st.list_findings(session_id="t-demo")
    needs = sum(1 for f in findings if f.state.value == "needs_review")
    assert "# Telltale session report — t-demo" in md
    assert "## Findings" in md and "secret.aws_access_key" in md and "HIGH" in md
    assert "Credential sent to a model" in md  # finding text (what)
    assert f"| Events captured | {events} |" in md
    assert f"| Needing review | {needs} |" in md
    assert (
        f"| Attention reduction (events per finding to review) | {events / needs:.1f} : 1 |" in md
    )
    assert f"| Input tokens | {session.input_tokens:,} |" in md
    assert f"| Output tokens | {session.output_tokens:,} |" in md
    assert "| Cost |" in md and "## Tokens and cost by model" in md
    assert "## Endpoints" in md and "support-agent › llm" in md
    assert "[SECRET:aws_access_key:" in md  # redacted evidence


def test_M09_T05_G1_pdf_export(client: TestClient) -> None:
    """M09-T05-G1 (extra): the same report as PDF (fpdf2), session and scan."""
    for path in ("/api/reports/session/t-demo", "/api/reports/scan/sc_rep1"):
        resp = client.get(path, params={"format": "pdf"})
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/pdf"
        assert resp.content.startswith(b"%PDF-") and len(resp.content) > 1500
        assert resp.content.rstrip().endswith(b"%%EOF")


def test_M09_T05_B1_no_findings_session_still_renders(client: TestClient) -> None:
    """M09-T05-B1: a session with no findings renders with "no findings"."""
    md = client.get("/api/reports/session/t-clean").text
    assert "No findings" in md
    assert "| Findings | 0 |" in md
    assert "n/a (nothing needs review)" in md
    assert "## Endpoints" in md
    pdf = client.get("/api/reports/session/t-clean", params={"format": "pdf"})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")


def test_M09_T05_scan_report(client: TestClient) -> None:
    """M09-T05 (extra): scan report lists endpoints, coverage and status."""
    md = client.get("/api/reports/scan/sc_rep1").text
    assert "# Telltale scan report — sc_rep1" in md
    assert "support-agent › search_orders" in md and "0% → 100%" in md
    assert "succeeded" in md


def test_M09_T05_reports_never_contain_raw_canaries(client: TestClient) -> None:
    """M09-T05 (extra): reports carry redacted evidence only (fixtures ingested with raw
    canaries)."""
    canaries = [v for v in load_canaries().values() if len(v) >= 8]
    for sid in ("t-demo", "t-clean", "t-loop"):
        md = client.get(f"/api/reports/session/{sid}").text
        assert not [c for c in canaries if c in md], sid


def test_M09_T05_report_errors(client: TestClient) -> None:
    """M09-T05 (extra): unknown session/scan → 404; unknown format → 422."""
    assert client.get("/api/reports/session/nope").status_code == 404
    assert client.get("/api/reports/scan/nope").status_code == 404
    bad = client.get("/api/reports/session/t-demo", params={"format": "docx"})
    assert bad.status_code == 422 and "format" in bad.json()["detail"]


# --- CLI --------------------------------------------------------------------------------------


def test_M09_T05_cli_report_from_storage(db: Path, tmp_path: Path) -> None:
    """M09-T05 (extra): ``telltale report --session <id> --format md|pdf`` with no server
    running reads the storage file read-only."""
    s = settings_for(db)
    with TestClient(create_app(s, decide=down_decide_client(s))) as c:
        _ingest(c, ("secret_leak.json",))
    runner = CliRunner()
    out_md = tmp_path / "out" / "r.md"
    args = ["--set", f"storage.url={db}", "--set", "server.port=9", "--session", "t-demo"]
    res = runner.invoke(report_cli, [*args, "--out", str(out_md)])
    assert res.exit_code == 0, res.output
    assert "secret.aws_access_key" in out_md.read_text(encoding="utf-8")
    res = runner.invoke(
        report_cli,
        [*args, "--format", "pdf", "--set", f"server.reports_dir={tmp_path / 'reps'}"],
    )
    assert res.exit_code == 0, res.output
    pdf = tmp_path / "reps" / "session-t-demo.pdf"
    assert pdf.read_bytes().startswith(b"%PDF-")
    missing = runner.invoke(report_cli, ["--set", f"storage.url={db}", "--session", "nope"])
    assert missing.exit_code == 1 and "not found" in missing.output


def test_M09_T05_cli_report_via_running_server(db: Path, tmp_path: Path) -> None:
    """M09-T05 (extra): with the server running (it owns DuckDB), the CLI asks its API."""
    s = settings_for(db)
    with LiveServer(create_app(s, decide=down_decide_client(s))) as srv:
        import httpx

        route, body = fixture_route(OTLP_FIXTURES / "loop.json")
        assert httpx.post(srv.url + route, json=body).status_code in (200, 202)
        wait_for(lambda: drained(srv.app), timeout=10)
        out = tmp_path / "loop.md"
        res = CliRunner().invoke(
            report_cli,
            ["--set", f"server.port={srv.port}", "--session", "t-loop", "--out", str(out)],
        )
        assert res.exit_code == 0, res.output
        assert re.search(r"loop\.repeat", out.read_text(encoding="utf-8"))


def test_M09_T05_cli_usage_errors() -> None:
    """M09-T05 (extra): neither/both IDs, stray args or a bad format → exit 2."""
    runner = CliRunner()
    for args in (
        [],
        ["--session", "a", "--scan", "b"],
        ["extra"],
        ["--session", "a", "--format", "x"],
    ):
        assert runner.invoke(report_cli, args).exit_code == 2, args
