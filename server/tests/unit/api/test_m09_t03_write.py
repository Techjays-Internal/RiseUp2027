"""M09-T03: write APIs — verdicts (training labels), endpoint renames with telltale.yaml
write-back, scan import and trigger (real M07 scanner on a golden repo)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from telltale_core.contract import assert_matches_openapi
from telltale_core.manifest import load_manifest
from telltale_server.api import scans as scans_api
from telltale_server.app import create_app
from telltale_server.app.testing import down_decide_client, settings_for, wait_for

from .conftest import ingest_all_fixtures, make_scan

scanner_testing = pytest.importorskip("telltale_scanner.testing")
from telltale_scanner.discovery.groundtruth import golden_dir  # noqa: E402
from telltale_scanner.testing import make_git_repo  # noqa: E402


def _first_finding(c: TestClient, **filters: Any) -> dict[str, Any]:
    items = c.get("/api/findings", params={"limit": 500, **filters}).json()["items"]
    assert items, filters
    return items[0]


# --- verdicts -------------------------------------------------------------------------------


def test_M09_T03_G1_verdict_sets_state_and_appears_in_label_export(client: TestClient) -> None:
    """M09-T03-G1: a verdict sets the finding's state and shows up as a training label."""
    ingest_all_fixtures(client)
    f = _first_finding(client, session="t-demo", sensor="secret_leak")
    path = f"/api/findings/{f['finding_id']}/verdict"
    resp = client.post(path, json={"verdict": "confirmed", "note": "real key"})
    assert resp.status_code == 200, resp.text
    assert_matches_openapi(resp, path, "post")
    body = resp.json()
    assert body["state"] == "confirmed" and body["verdict"] == "confirmed"
    assert body["verdict_note"] == "real key"
    fp = _first_finding(client, sensor="destructive_command")
    client.post(f"/api/findings/{fp['finding_id']}/verdict", json={"verdict": "false_positive"})
    stored = client.get(f"/api/findings/{fp['finding_id']}").json()
    assert stored["state"] == "false_positive"
    labels = client.get("/api/labels/export")
    assert_matches_openapi(labels, "/api/labels/export")
    by_id = {lab["finding_id"]: lab for lab in labels.json()}
    assert by_id[f["finding_id"]]["verdict"] == "confirmed"
    assert by_id[f["finding_id"]]["label"] == "secret.aws_access_key"
    assert "[SECRET:aws_access_key:" in by_id[f["finding_id"]]["context_redacted"]
    assert by_id[fp["finding_id"]]["verdict"] == "false_positive"
    events = client.app.state.rt.bus.recent("finding.updated")
    assert any(e["finding"]["finding_id"] == f["finding_id"] for e in events)


def test_M09_T03_B1_second_verdict_409_unless_force(client: TestClient) -> None:
    """M09-T03-B1: a verdict on an already-decided finding → 409 unless ``force=true``."""
    ingest_all_fixtures(client)
    f = _first_finding(client, session="t-demo")
    path = f"/api/findings/{f['finding_id']}/verdict"
    assert client.post(path, json={"verdict": "confirmed"}).status_code == 200
    again = client.post(path, json={"verdict": "false_positive"})
    assert again.status_code == 409
    assert_matches_openapi(again, path, "post")
    assert again.json()["error"] == "already_decided"
    assert client.get(f"/api/findings/{f['finding_id']}").json()["verdict"] == "confirmed"
    forced = client.post(path, json={"verdict": "false_positive", "force": True})
    assert forced.status_code == 200 and forced.json()["state"] == "false_positive"


def test_M09_T03_verdict_errors(client: TestClient) -> None:
    """M09-T03 (extra): unknown finding → 404; unknown verdict / extra field → 422."""
    ingest_all_fixtures(client)
    missing = client.post("/api/findings/fd_nope/verdict", json={"verdict": "confirmed"})
    assert missing.status_code == 404
    f = _first_finding(client)
    path = f"/api/findings/{f['finding_id']}/verdict"
    for body in ({"verdict": "maybe"}, {"verdict": "confirmed", "extra": 1}, {}):
        resp = client.post(path, json=body)
        assert resp.status_code == 422, body
        assert_matches_openapi(resp, path, "post")


# --- renames and scans (real scanner) -------------------------------------------------------


@pytest.fixture()
def scan_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # No `claude` on PATH: the scanner names endpoints with its rules (offline, fast).
    monkeypatch.setenv("PATH", scanner_testing._path_without_claude())
    s = settings_for(
        tmp_path / "scan.duckdb",
        extra={"scanner": {"work_dir": str(tmp_path / "work"), "semgrep": False}},
    )
    decide = down_decide_client(s)
    with TestClient(create_app(s, decide=decide)) as c:
        yield c
    decide.close()


def _scan(c: TestClient, repo: Path) -> dict[str, Any]:
    resp = c.post("/api/scans", json={"repo_path": str(repo), "type": "full"})
    assert resp.status_code == 202, resp.text
    assert_matches_openapi(resp, "/api/scans", "post")
    scan_id = resp.json()["scan_id"]
    bus = c.app.state.rt.bus

    def finished() -> bool:
        return any(
            e["scan_id"] == scan_id
            and e["status"] in ("done", "failed")
            and e["node"] == "write"
            or (e["scan_id"] == scan_id and e["status"] == "failed")
            for e in bus.recent("scan.progress")
        )

    wait_for(finished, timeout=120, interval=0.1)
    detail = c.get(f"/api/scans/{scan_id}")
    assert detail.status_code == 200, detail.text
    return detail.json()


def test_M09_T03_G2_rename_writes_back_and_survives_rescan(
    scan_client: TestClient, tmp_path: Path
) -> None:
    """M09-T03-G2: renaming an endpoint locks it, records history, writes the name to the
    repo's telltale.yaml, and a rescan keeps the human name."""
    repo = make_git_repo(golden_dir() / "langgraph_support", tmp_path / "repo")
    report = _scan(scan_client, repo)
    assert report["status"] == "succeeded", report
    eps = scan_client.get("/api/endpoints", params={"repo": report["repo_id"]}).json()
    assert eps
    target = eps[0]
    path = f"/api/endpoints/{target['endpoint_id']}"
    resp = scan_client.patch(path, json={"name": "Order lookup", "description": "Finds orders"})
    assert resp.status_code == 200, resp.text
    assert_matches_openapi(resp, path, "patch")
    assert resp.json()["name"] == "Order lookup" and resp.json()["name_locked"] is True
    st = scan_client.app.state.rt.storage
    history = st.query(
        "SELECT * FROM endpoint_name_history WHERE endpoint_id = ? ORDER BY changed_at",
        [target["endpoint_id"]],
    )
    assert history and history[-1]["new_name"] == "Order lookup"
    manifest = load_manifest(repo / "telltale.yaml")
    entry = manifest.endpoint(target["endpoint_id"])
    assert entry is not None and entry.name == "Order lookup" and entry.name_locked

    rescan = _scan(scan_client, repo)
    assert rescan["status"] in ("succeeded", "no_change"), rescan
    eps = {e["endpoint_id"]: e for e in scan_client.get("/api/endpoints").json()}
    assert eps[target["endpoint_id"]]["name"] == "Order lookup"
    assert eps[target["endpoint_id"]]["name_locked"] is True
    entry = load_manifest(repo / "telltale.yaml").endpoint(target["endpoint_id"])
    assert entry is not None and entry.name == "Order lookup"


def test_M09_T03_scan_progress_events_per_node(scan_client: TestClient, tmp_path: Path) -> None:
    """M09-T03 (extra): a triggered scan publishes ``scan.progress`` events (contract node
    names; starts with snapshot running, ends with write done)."""
    repo = make_git_repo(golden_dir() / "raw_openai", tmp_path / "repo2")
    report = _scan(scan_client, repo)
    events = [
        e
        for e in scan_client.app.state.rt.bus.recent("scan.progress")
        if e["scan_id"] == report["scan_id"]
    ]
    nodes = set(scans_api.SCAN_NODES)
    assert all(e["node"] in nodes for e in events)
    assert (events[0]["node"], events[0]["status"]) == ("snapshot", "running")
    assert (events[-1]["node"], events[-1]["status"]) == ("write", "done")
    assert len({e["node"] for e in events}) >= 2


def test_M09_T03_B2_rename_empty_or_too_long_422(client: TestClient) -> None:
    """M09-T03-B2: renaming to an empty or 60-char name → 422 (name unchanged)."""
    client.post("/api/scans/import", content=make_scan().model_dump_json())
    path = "/api/endpoints/ep_scan01"
    for name in ("", "   ", "x" * 60):
        resp = client.patch(path, json={"name": name})
        assert resp.status_code == 422, name
        assert_matches_openapi(resp, path, "patch")
        assert "name" in resp.json()["detail"]
    eps = {e["endpoint_id"]: e for e in client.get("/api/endpoints").json()}
    assert eps["ep_scan01"]["name"] == "support-agent › search_orders"
    assert client.patch("/api/endpoints/ep_nope", json={"name": "ok"}).status_code == 404


def test_M09_T03_rename_without_repo_path_still_persists(client: TestClient) -> None:
    """M09-T03 (extra): with no known repo path the rename is stored and locked (no
    write-back), and a re-imported scan doesn't overwrite the locked name."""
    client.post("/api/scans/import", content=make_scan().model_dump_json())
    resp = client.patch("/api/endpoints/ep_scan01", json={"name": "Order search"})
    assert resp.status_code == 200 and resp.json()["name_locked"] is True
    client.post("/api/scans/import", content=make_scan("sc_test2").model_dump_json())
    eps = {e["endpoint_id"]: e for e in client.get("/api/endpoints").json()}
    assert eps["ep_scan01"]["name"] == "Order search"


def test_M09_T03_G3_imported_offline_scan_listed(client: TestClient) -> None:
    """M09-T03-G3: an imported offline scan report shows in ``/api/scans``."""
    report = make_scan("sc_offline1", repo_id="coder")
    resp = client.post("/api/scans/import", content=report.model_dump_json())
    assert resp.status_code == 201, resp.text
    assert_matches_openapi(resp, "/api/scans/import", "post")
    listed = client.get("/api/scans")
    assert_matches_openapi(listed, "/api/scans")
    row = next(s for s in listed.json() if s["scan_id"] == "sc_offline1")
    assert row["repo_id"] == "coder" and row["endpoints"] == 1
    detail = client.get("/api/scans/sc_offline1")
    assert_matches_openapi(detail, "/api/scans/sc_offline1")
    assert detail.json()["endpoints"][0]["endpoint_id"] == "ep_scan01"
    bad = client.post("/api/scans/import", content=b'{"scan_id": "x"}')
    assert bad.status_code == 422 and "scan report" in bad.json()["detail"]
    assert_matches_openapi(bad, "/api/scans/import", "post")


def test_M09_T03_B3_scan_without_scanner_501(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """M09-T03-B3: triggering a scan when telltale-scanner isn't installed → 501 + message."""

    def missing() -> Any:
        raise ImportError("No module named 'telltale_scanner'")

    monkeypatch.setattr(scans_api, "load_scanner", missing)
    resp = client.post("/api/scans", json={"repo_path": str(tmp_path), "type": "full"})
    assert resp.status_code == 501
    assert_matches_openapi(resp, "/api/scans", "post")
    assert resp.json()["error"] == "scanner_unavailable"
    assert "telltale-scanner" in resp.json()["detail"]


def test_M09_T03_scan_bad_request_422(client: TestClient, tmp_path: Path) -> None:
    """M09-T03 (extra): scan of a missing directory or unknown type → 422."""
    for body in (
        {"repo_path": str(tmp_path / "nope")},
        {"repo_path": str(tmp_path), "type": "everything"},
        {},
    ):
        resp = client.post("/api/scans", json=body)
        assert resp.status_code == 422, body
        assert_matches_openapi(resp, "/api/scans", "post")
