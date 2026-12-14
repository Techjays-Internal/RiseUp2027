"""M08-T06: targeted scans for unfitted pipes (events from M03's real IngestService)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_core.config import load_config
from telltale_core.manifest import load_manifest
from telltale_scanner.diff.targeted import PROVISIONAL_AFTER, TargetedScanner, map_frame
from telltale_scanner.testing import commit_all, git, instrument, instrument_settings
from telltale_scanner.writer import MANIFEST_FILE

pytestmark = pytest.mark.usefixtures("quiet_sdk", "no_claude")

FIXTURE = Path(__file__).resolve().parents[4] / "fixtures" / "otlp" / "unfitted.json"

LLM_HELPER = '''"""Ask whichever model the router picks at runtime."""

import importlib


def ask(prompt: str) -> str:
    """Send a prompt to the model chosen by the router plugin."""
    router = importlib.import_module("router_plugin")  # resolved at runtime only
    return router.client().complete(prompt)
'''


@pytest.fixture
def ingest(tmp_path: Path):  # noqa: ANN201
    from telltale_server.ingest.service import IngestService
    from telltale_server.storage.duckdb_store import DuckDBStorage

    with DuckDBStorage(tmp_path / "ingest.duckdb") as storage:
        yield IngestService(storage, None, load_config())


def _otlp(frame: dict | None, model: str = "gpt-4o-mini", span: str = "1") -> bytes:
    doc = json.loads(FIXTURE.read_text())
    rs = doc["resourceSpans"][0]
    s = next(
        s
        for s in rs["scopeSpans"][0]["spans"]
        if any(a["key"] == "telltale.unfitted.frame" for a in s["attributes"])
    )
    s = json.loads(json.dumps(s))
    s["spanId"] = f"{int(span):016x}"
    attrs = [a for a in s["attributes"] if a["key"] != "telltale.unfitted.frame"]
    attrs = [
        {"key": a["key"], "value": {"stringValue": model}}
        if a["key"] == "gen_ai.request.model"
        else a
        for a in attrs
    ]
    if frame is not None:
        attrs.append(
            {"key": "telltale.unfitted.frame", "value": {"stringValue": json.dumps(frame)}}
        )
    s["attributes"] = attrs
    rs = {**rs, "scopeSpans": [{**rs["scopeSpans"][0], "spans": [s]}]}
    return json.dumps({"resourceSpans": [rs]}).encode()


def test_M08_T06_G1_unfitted_frame_endpoint_created_and_decorated(
    golden_git, work_dir, ingest, tmp_path
) -> None:
    repo = golden_git("custom_loop")
    (repo / "utils").mkdir()
    (repo / "utils/__init__.py").write_text("")
    (repo / "utils/llm.py").write_text(LLM_HELPER)
    commit_all(repo, "runtime-routed helper")
    full = instrument(repo, work_dir)  # the full scan can't see a runtime-routed model call
    assert all(e.symbol != "ask" for e in full.report.endpoints)
    git(repo, "merge", "-q", "--ff-only", full.report.branch)

    scanner = TargetedScanner(
        repo, settings=instrument_settings(work_dir / "t"), confirm=True
    ).attach(ingest)
    # frame as M03 records it at runtime: an absolute path inside the deployed repo
    frame = {"file": f"/srv/app/{repo.name}/utils/llm.py", "function": "ask", "line": 9}
    ingest.ingest_otlp_sync(_otlp(frame), "application/json")
    outcomes = scanner.drain(timeout_s=300)
    assert [o.action for o in outcomes] == ["patched"], [o.reason for o in outcomes]
    out = outcomes[0]
    assert out.report.type == "targeted" and out.report.verify.passed
    branch = out.report.branch
    src = git(repo, "show", f"{branch}:utils/llm.py")
    # custom client, unknown response shape → a parse= mapping too
    assert f'@telltale.capture(endpoint="{out.endpoint_id}", kind="llm", parse="ask")' in src
    (tmp_path / "m.yaml").write_text(git(repo, "show", f"{branch}:{MANIFEST_FILE}"))
    m = load_manifest(tmp_path / "m.yaml")
    ep = m.endpoint(out.endpoint_id)
    assert ep.location.file == "utils/llm.py" and ep.location.symbol == "ask"
    assert ep.kind == "llm" and ep.status == "active"
    assert len([e for e in m.endpoints if e.status == "active"]) == 4  # 3 earlier + ask
    assert "ask" in m.parsers
    # the targeted scan rescanned only that file, its importers (none) and one anchor file
    files = out.scan.state["files"]
    assert "utils/llm.py" in files and len(files) <= 2, files


def test_M08_T06_B1_frame_outside_repo_provisional_endpoint_no_patch(
    golden_git, work_dir, ingest
) -> None:
    repo = golden_git("custom_loop")
    scanner = TargetedScanner(repo, settings=instrument_settings(work_dir), confirm=True).attach(
        ingest
    )
    for i in range(PROVISIONAL_AFTER):
        frame = {
            "file": "/usr/lib/python3.12/site-packages/router_plugin/core.py",
            "function": f"dispatch_{i}",  # M03 sends one event per distinct frame
            "line": 10 + i,
        }
        ingest.ingest_otlp_sync(
            _otlp(frame, model="router-pick", span=str(i + 1)), "application/json"
        )
    outcomes = scanner.drain(timeout_s=60)
    assert [o.action for o in outcomes] == ["counting", "counting", "provisional"]
    prov = outcomes[-1]
    assert "router-pick" in prov.reason and "no patch" in prov.reason
    assert "telltale/" not in git(repo, "branch", "--list")  # nothing patched
    stored = json.loads((repo / ".telltale" / "provisional.json").read_text())
    rec = stored[prov.endpoint_id]
    assert rec["status"] == "provisional" and rec["file"] is None and rec["calls"] == 3
    assert rec["name"] == "runtime › router-pick"
    # synced to M03 storage as a provisional endpoint
    ep = ingest.storage.get_endpoint(prov.endpoint_id)
    assert ep is not None and ep.status.value == "provisional"
    assert prov.report.type == "targeted" and prov.report.endpoints[0].status == "provisional"


def test_M08_T06_extra_frame_mapping() -> None:
    files = ["utils/llm.py", "pkg/utils/llm.py", "a.py"]
    assert map_frame(files, {"file": "/srv/x/pkg/utils/llm.py", "function": "ask"}) == (
        "pkg/utils/llm.py",
        "ask",
    )
    assert map_frame(files, {"file": "utils/llm.py", "function": "ask"}) == ("utils/llm.py", "ask")
    assert map_frame(files, {"file": "/usr/lib/site-packages/x.py", "function": "f"}) is None
    assert map_frame(files, None) is None


def test_M08_T06_extra_listener_never_raises_into_ingest(golden_git, ingest) -> None:
    repo = golden_git("custom_loop")
    scanner = TargetedScanner(repo, background=False, confirm=True)

    class Broken:
        @property
        def frame(self):  # noqa: ANN202
            raise RuntimeError("bad event")

    scanner.on_unfitted(Broken())  # queued, not processed on the ingest thread
    with pytest.raises(RuntimeError):
        scanner.drain()
