"""M09-T02: read APIs (overview, findings, sessions, span tree, payloads, endpoints, scans,
tokens), contract-tested against ``core/api/openapi.yaml``."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from telltale_core.canary import load_canaries
from telltale_core.contract import assert_matches_openapi
from telltale_server.app.testing import OTLP_FIXTURES


def _get(c: TestClient, path: str, **params: Any) -> Any:
    resp = c.get(path, params=params)
    assert resp.status_code == 200, resp.text
    assert_matches_openapi(resp, path)
    return resp.json()


def _all_get_paths(c: TestClient) -> list[tuple[str, dict[str, Any]]]:
    """Every read endpoint, with concrete IDs from the loaded server."""
    findings = c.get("/api/findings", params={"limit": 500}).json()["items"]
    sessions = c.get("/api/sessions", params={"limit": 500}).json()["items"]
    scans = c.get("/api/scans").json()
    paths: list[tuple[str, dict[str, Any]]] = [
        ("/api/health", {}),
        ("/api/overview", {}),
        ("/api/findings", {"limit": 500}),
        ("/api/sessions", {"limit": 500}),
        ("/api/endpoints", {}),
        ("/api/scans", {}),
        ("/api/labels/export", {}),
    ]
    paths += [("/api/tokens", {"group_by": g}) for g in ("session", "endpoint", "model")]
    paths += [(f"/api/findings/{f['finding_id']}", {}) for f in findings]
    paths += [(f"/api/sessions/{s['session_id']}/spans", {}) for s in sessions]
    paths += [(f"/api/scans/{s['scan_id']}", {}) for s in scans]
    rt = c.app.state.rt
    with_payload = rt.storage.query("SELECT span_id FROM spans WHERE payload_hash IS NOT NULL")
    paths += [(f"/api/spans/{r['span_id']}/payload", {}) for r in with_payload]
    return paths


def test_M09_T02_G1_every_endpoint_matches_openapi(loaded: TestClient) -> None:
    """M09-T02-G1: every read endpoint's response passes ``assert_matches_openapi``."""
    paths = _all_get_paths(loaded)
    assert any("/payload" in p for p, _ in paths) and any("/scans/" in p for p, _ in paths)
    for path, params in paths:
        _get(loaded, path, **params)
    # filtered and paged variants
    _get(loaded, "/api/findings", state="needs_review", severity="high", limit=1, offset=0)
    _get(loaded, "/api/findings", sensor="secret_leak", session="t-demo")
    _get(loaded, "/api/findings", q="credential", sort="recent")
    _get(loaded, "/api/endpoints", status="active")
    _get(loaded, "/api/tokens", group_by="model", since="2026-01-01T00:00:00Z")


def test_M09_T02_G1_error_responses_match_openapi(loaded: TestClient) -> None:
    """M09-T02-G1 (extra): 404/422 bodies match the contract's Error shape."""
    for path in ("/api/findings/fd_nope", "/api/scans/sc_nope", "/api/spans/sp_nope/payload"):
        resp = loaded.get(path)
        assert resp.status_code == 404
        assert_matches_openapi(resp, path)
    resp = loaded.get("/api/findings", params={"severity": "urgent"})
    assert resp.status_code == 422
    assert_matches_openapi(resp, "/api/findings")


def test_M09_T02_G2_overview_counts_match_storage(loaded: TestClient) -> None:
    """M09-T02-G2: "events captured vs needing review" equals the storage counts."""
    ov = _get(loaded, "/api/overview")
    st = loaded.app.state.rt.storage
    events = st.query("SELECT count(*) AS n FROM spans")[0]["n"]
    needs = st.query("SELECT count(*) AS n FROM findings WHERE state = 'needs_review'")[0]["n"]
    assert ov["events_captured"] == events > 0
    assert ov["needs_review"] == needs > 0
    assert ov["attention_ratio"] == round(events / needs, 2)
    by_sensor = st.query(
        "SELECT sensor, count(*) AS n FROM findings WHERE state IN ('needs_review', "
        "'suspicious') GROUP BY sensor"
    )
    assert ov["findings_by_sensor"] == {r["sensor"]: r["n"] for r in by_sensor}
    tok = st.query("SELECT sum(input_tokens) AS i, sum(output_tokens) AS o FROM sessions")[0]
    assert (ov["input_tokens"], ov["output_tokens"]) == (tok["i"], tok["o"])


def _shape(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    return {n["span_id"]: _shape(n["children"]) for n in nodes}


def test_M09_T02_G3_langgraph_session_tree_nested(loaded: TestClient) -> None:
    """M09-T02-G3: ``/api/sessions/{id}/spans`` nests the LangGraph fixture's spans as sent
    (root graph span with its model and tool calls as children, in start order)."""
    doc = json.loads((OTLP_FIXTURES / "clean_session.json").read_text(encoding="utf-8"))
    spans = [s for rs in doc["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"]]
    children: dict[str, list[dict[str, Any]]] = {}
    for s in sorted(spans, key=lambda x: int(x["startTimeUnixNano"])):
        children.setdefault(s.get("parentSpanId") or "", []).append(s)

    def expected(parent: str) -> dict[str, Any]:
        return {s["spanId"]: expected(s["spanId"]) for s in children.get(parent, [])}

    tree = _get(loaded, "/api/sessions/t-clean/spans")
    assert tree["session_id"] == "t-clean"
    assert _shape(tree["roots"]) == expected("")
    root = tree["roots"][0]
    assert len(root["children"]) == 3
    assert [c["started_at"] for c in root["children"]] == sorted(
        c["started_at"] for c in root["children"]
    )
    tool = next(c for c in root["children"] if c["event_type"] == "tool_call")
    assert tool["endpoint_name"]


def test_M09_T02_findings_ranked_and_paged(loaded: TestClient) -> None:
    """M09-T02 (extra): findings ranked severity → confidence → recency (M04-D4); paging
    walks the same order; filters narrow it."""
    full = _get(loaded, "/api/findings", limit=500)
    items = full["items"]
    sev = {"high": 0, "medium": 1, "low": 2, "info": 3}
    keys = [(sev[f["severity"]], -f["confidence"]) for f in items]
    assert keys == sorted(keys)
    paged = []
    for offset in range(0, full["total"], 2):
        paged += _get(loaded, "/api/findings", limit=2, offset=offset)["items"]
    assert [f["finding_id"] for f in paged] == [f["finding_id"] for f in items]
    high = _get(loaded, "/api/findings", severity="high")["items"]
    assert high and all(f["severity"] == "high" for f in high)
    demo = _get(loaded, "/api/findings", session="t-demo", sensor="secret_leak")["items"]
    assert demo and all(f["session_id"] == "t-demo" for f in demo)
    recent = _get(loaded, "/api/findings", sort="recent", limit=500)["items"]
    stamps = [f["updated_at"] or f["created_at"] for f in recent]
    assert stamps == sorted(stamps, reverse=True)


def test_M09_T02_list_views_carry_no_payload_content(loaded: TestClient) -> None:
    """M09-T02 (extra): list views carry no payload text; detail views carry it redacted."""
    for path, params in (("/api/findings", {"limit": 500}), ("/api/sessions", {"limit": 500})):
        body = json.dumps(loaded.get(path, params=params).json())
        assert "input_redacted" not in body and "output_redacted" not in body
    fid = _get(loaded, "/api/findings", session="t-demo", sensor="secret_leak")["items"][0]
    detail = _get(loaded, f"/api/findings/{fid['finding_id']}")
    assert detail["readings"] and detail["linked_spans"]
    assert "[SECRET:aws_access_key:" in json.dumps(detail["evidence_payload"])


def test_M09_T02_B1_unknown_finding_404(loaded: TestClient) -> None:
    """M09-T02-B1: unknown finding ID → 404 with the error shape."""
    resp = loaded.get("/api/findings/fd_does_not_exist")
    assert resp.status_code == 404
    assert resp.json() == {"error": "not_found", "detail": "finding fd_does_not_exist not found"}
    assert loaded.get("/api/sessions/nope/spans").status_code == 404


@pytest.mark.parametrize(
    ("path", "params", "field"),
    [
        ("/api/findings", {"severity": "urgent"}, "severity"),
        ("/api/findings", {"state": "open"}, "state"),
        ("/api/findings", {"limit": 0}, "limit"),
        ("/api/findings", {"sort": "random"}, "sort"),
        ("/api/sessions", {"offset": -1}, "offset"),
        ("/api/endpoints", {"status": "gone"}, "status"),
        ("/api/tokens", {"group_by": "planet"}, "group_by"),
        ("/api/tokens", {}, "group_by"),
        ("/api/tokens", {"group_by": "model", "since": "yesterday"}, "since"),
    ],
)
def test_M09_T02_B2_invalid_filter_422_with_message(
    loaded: TestClient, path: str, params: dict[str, Any], field: str
) -> None:
    """M09-T02-B2: an invalid filter value → 422 with a message naming the field."""
    resp = loaded.get(path, params=params)
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"] == "invalid" and field in body["detail"]
    assert_matches_openapi(resp, path)


def test_M09_T02_B3_no_raw_canary_in_any_response(loaded: TestClient) -> None:
    """M09-T02-B3: fixtures are ingested with their raw canary values restored; no raw
    canary appears in any API response (grep over every read endpoint)."""
    canaries = [v for v in load_canaries().values() if len(v) >= 8]
    st = loaded.app.state.rt.storage
    assert st.query("SELECT count(*) AS n FROM findings WHERE sensor = 'secret_leak'")[0]["n"]
    checked = 0
    for path, params in _all_get_paths(loaded):
        text = loaded.get(path, params=params).text
        leaked = [c[:6] + "…" for c in canaries if c in text]
        assert not leaked, f"{path} leaks canaries {leaked}"
        checked += 1
    assert checked > 20
