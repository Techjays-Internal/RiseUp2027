"""M13 (M13-Q3): M10's contract requests as additive server changes, contract-tested against
``core/api/openapi.yaml``:

- R5 ``GET /api/sessions/{id}``
- R6 ``POST /api/scans`` with ``type: targeted`` wired to M08's ``TargetedScanner``
- R7 runtime-seen unfitted pipes in ``GET /api/endpoints``
- R8 D-16/D-18 ``estimated_tokens`` on sessions, token rollups and the overview
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from telltale_core.contract import assert_matches_openapi
from telltale_core.models import EndpointRecord, Position
from telltale_server.api import scans as scans_api
from telltale_server.app import create_app
from telltale_server.app.testing import (
    OTLP_FIXTURES,
    down_decide_client,
    fixture_files,
    fixture_route,
    llm_attrs,
    otlp_doc,
    otlp_span,
    settings_for,
    wait_drained,
    wait_for,
    with_raw_canaries,
)

scanner_testing = pytest.importorskip("telltale_scanner.testing")
from telltale_scanner.discovery.groundtruth import golden_dir  # noqa: E402
from telltale_scanner.testing import commit_all, make_git_repo  # noqa: E402

LLM_HELPER = '''"""Ask whichever model the router picks at runtime."""

import importlib


def ask(prompt: str) -> str:
    """Send a prompt to the model chosen by the router plugin."""
    router = importlib.import_module("router_plugin")  # resolved at runtime only
    return router.client().complete(prompt)
'''


def _client(tmp_path: Path, name: str = "r", **server: Any) -> TestClient:
    s = settings_for(
        tmp_path / f"{name}.duckdb",
        extra={"scanner": {"work_dir": str(tmp_path / "work"), "semgrep": False}},
        **server,
    )
    return TestClient(create_app(s, decide=down_decide_client(s)))


@pytest.fixture(scope="module")
def loaded(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    """All OTLP/hook fixtures plus one session whose LLM call reported no usage (R8)."""
    with _client(tmp_path_factory.mktemp("r5r8")) as c:
        for fixture in fixture_files():
            route, body = fixture_route(fixture)
            assert c.post(route, json=with_raw_canaries(body)).status_code in (200, 202)
        attrs = llm_attrs(
            "t-estimate",
            text="please summarise the quarterly report " * 20,
            **{"telltale.endpoint.id": "ep_estimate1"},
        )
        del attrs["gen_ai.usage.input_tokens"], attrs["gen_ai.usage.output_tokens"]
        doc = otlp_doc([otlp_span("e" * 16, attrs, trace_id="e" * 32)])
        assert c.post("/ingest/otlp", json=doc).status_code in (200, 202)
        wait_drained(c, timeout=10)
        yield c


def _get(c: TestClient, path: str, **params: Any) -> Any:
    resp = c.get(path, params=params)
    assert resp.status_code == 200, resp.text
    assert_matches_openapi(resp, path)
    return resp.json()


# --- R5 -------------------------------------------------------------------------------------


def test_M13_R5_session_detail_matches_list_and_findings(loaded: TestClient) -> None:
    """R5: ``GET /api/sessions/{id}`` returns the list row plus findings by sensor."""
    listed = {s["session_id"]: s for s in _get(loaded, "/api/sessions", limit=500)["items"]}
    assert listed
    for sid, row in listed.items():
        detail = _get(loaded, f"/api/sessions/{sid}")
        for k, v in row.items():
            assert detail[k] == v, (sid, k)
        findings = _get(loaded, "/api/findings", session=sid, limit=500)["items"]
        by_sensor: dict[str, int] = {}
        for f in findings:
            by_sensor[f["sensor"]] = by_sensor.get(f["sensor"], 0) + 1
        assert detail["findings_by_sensor"] == by_sensor
        assert detail["needs_review"] == sum(f["state"] == "needs_review" for f in findings)
        assert sum(by_sensor.values()) == detail["findings"]
    assert any(d for d in (listed[s]["findings"] for s in listed))


def test_M13_R5_unknown_session_404(loaded: TestClient) -> None:
    """R5 (bad path): unknown session → 404 with the contract's Error body."""
    resp = loaded.get("/api/sessions/nope")
    assert resp.status_code == 404
    assert_matches_openapi(resp, "/api/sessions/nope")


# --- R7 -------------------------------------------------------------------------------------


def test_M13_R7_unfitted_runtime_pipes_listed(loaded: TestClient) -> None:
    """R7: open unfitted events appear in ``/api/endpoints`` as ``unfitted`` rows (id ``uf_…``),
    filtered by status and repo; a status other than unfitted hides them."""
    eps = _get(loaded, "/api/endpoints")
    st = loaded.app.state.rt.storage
    events = st.query("SELECT event_id, kind, repo_id, occurrences FROM unfitted_events")
    assert {e["kind"] for e in events} >= {"frame", "bypass"}
    runtime = {e["endpoint_id"]: e for e in eps if e["endpoint_id"].startswith("uf_")}
    assert set(runtime) == {e["event_id"] for e in events}
    for ev in events:
        row = runtime[ev["event_id"]]
        assert row["status"] == "unfitted" and row["name_source"] == "runtime"
        assert row["unfitted"]["kind"] == ev["kind"]
        assert row["calls"] == row["unfitted"]["occurrences"] == ev["occurrences"]
    only = _get(loaded, "/api/endpoints", status="unfitted")
    assert {e["endpoint_id"] for e in only} >= set(runtime)
    assert all(e["status"] == "unfitted" for e in only)
    active = _get(loaded, "/api/endpoints", status="active")
    assert not any(e["endpoint_id"].startswith("uf_") for e in active)
    repo = events[0]["repo_id"]
    by_repo = _get(loaded, "/api/endpoints", repo=repo)
    assert all(e["repo_id"] == repo for e in by_repo)
    assert any(e["endpoint_id"].startswith("uf_") for e in by_repo)
    assert not any(
        e["endpoint_id"].startswith("uf_") for e in _get(loaded, "/api/endpoints", repo="none")
    )


# --- R8 -------------------------------------------------------------------------------------


def test_M13_R8_estimated_tokens_on_sessions_rollups_overview(loaded: TestClient) -> None:
    """R8: the token counter's ``tokens.estimated`` readings are summed into
    ``estimated_tokens`` on the session (list and detail), every rollup and the overview; the
    exact token counts and cost are untouched (an estimate is a lower bound, never priced)."""
    st = loaded.app.state.rt.storage
    est = st.query(
        "SELECT r.session_id, sum(r.value) AS n FROM readings r WHERE label = 'tokens.estimated' "
        "GROUP BY ALL"
    )
    assert [r["session_id"] for r in est] == ["t-estimate"]
    n = int(est[0]["n"])
    assert n > 0
    detail = _get(loaded, "/api/sessions/t-estimate")
    assert detail["estimated_tokens"] == n
    assert detail["input_tokens"] == detail["output_tokens"] == 0
    assert detail["cost_usd"] in (None, 0)
    listed = _get(loaded, "/api/sessions", limit=500)["items"]
    assert {s["session_id"]: s["estimated_tokens"] for s in listed if s["estimated_tokens"]} == {
        "t-estimate": n
    }
    assert _get(loaded, "/api/overview")["estimated_tokens"] == n
    for group in ("session", "model", "endpoint"):
        rows = _get(loaded, "/api/tokens", group_by=group)
        assert sum(r["estimated_tokens"] for r in rows) == n, group
    by_session = {r["key"]: r for r in _get(loaded, "/api/tokens", group_by="session")}
    assert by_session["t-estimate"]["estimated_tokens"] == n
    assert by_session["t-estimate"]["input_tokens"] == 0
    since = _get(loaded, "/api/tokens", group_by="model", since="2999-01-01T00:00:00Z")
    assert since == []


# --- R6 -------------------------------------------------------------------------------------


def _unfitted_otlp(frame: dict[str, Any], span: int = 1) -> dict[str, Any]:
    doc = json.loads((OTLP_FIXTURES / "unfitted.json").read_text())
    rs = doc["resourceSpans"][0]
    s = next(
        s
        for s in rs["scopeSpans"][0]["spans"]
        if any(a["key"] == "telltale.unfitted.frame" for a in s["attributes"])
    )
    s = json.loads(json.dumps(s))
    s["spanId"] = f"{span:016x}"
    attrs = [a for a in s["attributes"] if a["key"] != "telltale.unfitted.frame"]
    attrs.append({"key": "telltale.unfitted.frame", "value": {"stringValue": json.dumps(frame)}})
    s["attributes"] = attrs
    return {"resourceSpans": [{**rs, "scopeSpans": [{**rs["scopeSpans"][0], "spans": [s]}]}]}


def _wait_scan(c: TestClient, scan_id: str) -> dict[str, Any]:
    bus = c.app.state.rt.bus

    def finished() -> dict[str, Any] | None:
        for e in bus.recent("scan.progress"):
            if e["scan_id"] == scan_id and (
                e["status"] == "failed" or (e["node"] == "write" and e["status"] == "done")
            ):
                return e
        return None

    return wait_for(finished, timeout=180, interval=0.1)


@pytest.fixture()
def no_claude(monkeypatch: pytest.MonkeyPatch) -> None:
    # No `claude` on PATH: the scanner names endpoints with its rules (offline, fast).
    monkeypatch.setenv("PATH", scanner_testing._path_without_claude())


def test_M13_R6_targeted_scan_patches_runtime_unfitted_frame(
    tmp_path: Path, no_claude: None
) -> None:
    """R6: a targeted scan of a runtime-seen unfitted frame (R7's ``uf_…`` row) runs M08's
    TargetedScanner on the repo the server knows (``server.repos``), stores the report under
    the returned scan id and records the new endpoint."""
    repo = make_git_repo(golden_dir() / "custom_loop", tmp_path / "repo")
    (repo / "utils").mkdir()
    (repo / "utils/__init__.py").write_text("")
    (repo / "utils/llm.py").write_text(LLM_HELPER)
    commit_all(repo, "runtime-routed helper")
    with _client(tmp_path, repos={"custom-agent": str(repo)}) as c:
        frame = {"file": str(repo / "utils/llm.py"), "function": "ask", "line": 9}
        assert c.post("/ingest/otlp", json=_unfitted_otlp(frame)).status_code in (200, 202)
        wait_drained(c, timeout=10)
        row = next(
            e
            for e in c.get("/api/endpoints").json()
            if e["endpoint_id"].startswith("uf_") and e["unfitted"]["kind"] == "frame"
        )
        assert row["repo_id"] == "custom-agent" and row["symbol"] == "ask"
        resp = c.post("/api/scans", json={"type": "targeted", "endpoint_id": row["endpoint_id"]})
        assert resp.status_code == 202, resp.text
        assert_matches_openapi(resp, "/api/scans", "post")
        scan_id = resp.json()["scan_id"]
        end = _wait_scan(c, scan_id)
        assert end["status"] == "done", end
        assert end["detail"].startswith("patched"), end
        report = _get(c, f"/api/scans/{scan_id}")
        assert report["type"] == "targeted" and report["status"] == "succeeded"
        assert report["branch"]
        assert any(e["symbol"] == "ask" for e in report["endpoints"])
        stored = c.get("/api/endpoints", params={"repo": report["repo_id"]}).json()
        assert any(e["symbol"] == "ask" and not e["endpoint_id"].startswith("uf_") for e in stored)


def test_M13_R6_targeted_provisional_for_model_outside_repo(
    tmp_path: Path, no_claude: None
) -> None:
    """R6: a stored ``unfitted`` endpoint with no code in the repo → TargetedScanner records a
    provisional runtime endpoint (seen calls count toward its threshold); repo_path given."""
    repo = make_git_repo(golden_dir() / "custom_loop", tmp_path / "repo")
    with _client(tmp_path) as c:
        st = c.app.state.rt.storage
        st.upsert_endpoint(
            EndpointRecord(
                endpoint_id="ep_unfit01",
                repo_id="custom-agent",
                name="router › pick",
                position=Position.OUTLET,
                kind="llm",
                symbol="gpt-4o-mini",
                status="unfitted",
                calls=5,
            )
        )
        resp = c.post(
            "/api/scans",
            json={"type": "targeted", "endpoint_id": "ep_unfit01", "repo_path": str(repo)},
        )
        assert resp.status_code == 202, resp.text
        scan_id = resp.json()["scan_id"]
        end = _wait_scan(c, scan_id)
        assert end["status"] == "done" and end["detail"].startswith("provisional"), end
        report = _get(c, f"/api/scans/{scan_id}")
        assert report["endpoints"][0]["status"] == "provisional"
        eps = c.get("/api/endpoints", params={"status": "provisional"}).json()
        assert any(e["symbol"] == "gpt-4o-mini" for e in eps)


def test_M13_R6_targeted_scan_bad_requests(tmp_path: Path, monkeypatch) -> None:
    """R6 (bad paths): no endpoint_id → 422; unknown → 404; an active endpoint → 422; unknown
    repo path → 422; full scan without repo_path → 422; scanner missing → 501."""
    with _client(tmp_path) as c:
        st = c.app.state.rt.storage
        st.upsert_endpoint(
            EndpointRecord(
                endpoint_id="ep_active1",
                repo_id="r1",
                name="r1 › call",
                position=Position.OUTLET,
                kind="llm",
                file="a.py",
                symbol="call",
            )
        )
        st.upsert_endpoint(
            EndpointRecord(
                endpoint_id="ep_unfit02",
                repo_id="r-unknown",
                name="r › x",
                position=Position.OUTLET,
                kind="llm",
                file="x.py",
                symbol="x",
                status="unfitted",
            )
        )
        cases = [
            ({"type": "targeted"}, 422, "endpoint_id"),
            ({"type": "targeted", "endpoint_id": "uf_nope"}, 404, "not found"),
            ({"type": "targeted", "endpoint_id": "ep_nope"}, 404, "not found"),
            ({"type": "targeted", "endpoint_id": "ep_active1"}, 422, "active"),
            ({"type": "targeted", "endpoint_id": "ep_unfit02"}, 422, "not known"),
            (
                {"type": "targeted", "endpoint_id": "ep_unfit02", "repo_path": "/nope/x"},
                422,
                "not a directory",
            ),
            ({"type": "full"}, 422, "repo_path"),
            ({"type": "targeted", "endpoint_id": "ep_unfit02", "bogus": 1}, 422, ""),
        ]
        for body, status, text in cases:
            resp = c.post("/api/scans", json=body)
            assert resp.status_code == status, (body, resp.text)
            assert_matches_openapi(resp, "/api/scans", "post")
            assert text in resp.text, (body, resp.text)

        def missing() -> Any:
            raise ImportError("no scanner")

        monkeypatch.setattr(scans_api, "load_targeted_scanner", missing)
        resp = c.post(
            "/api/scans",
            json={"type": "targeted", "endpoint_id": "ep_unfit02", "repo_path": str(tmp_path)},
        )
        assert resp.status_code == 501
        assert_matches_openapi(resp, "/api/scans", "post")
