"""M13-T02: the Instrument action — real scanner (M07/M08) on a sandbox copy, live node
steps, stored scan and endpoints; Claude Code hooks installed in the sandbox repo (M11)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_server.demo.scan_progress import INSTRUMENT_STEPS

from .conftest import real_actions, wait_job

pytestmark = pytest.mark.integration


def _steps(c, job_id: str) -> list[tuple[str, str]]:
    return [
        (e["step"], e["status"])
        for e in c.app.state.rt.bus.recent("demo.step")
        if e["job_id"] == job_id and e["step"] != "job"
    ]


@pytest.fixture()
def client(make_client, golden):
    return make_client(factory=real_actions(golden["root"]), targets_file=str(golden["registry"]))


def _instrument(c, target: str = "golden-loop") -> dict:
    resp = c.post("/api/demo/jobs", json={"target": target, "action": "instrument"})
    assert resp.status_code == 202, resp.text
    return wait_job(c, resp.json()["job_id"], timeout=240)


def test_M13_T02_G1_python_instrument_emits_seven_node_steps_in_order(client) -> None:
    """M13-T02-G1: instrument on a Python target emits all 7 node steps in order and ends
    ``done``."""
    job = _instrument(client)
    assert job["status"] == "done", job
    events = _steps(client, job["job_id"])
    first_seen: list[str] = []
    for step, status in events:
        if status in ("running", "done", "skipped") and step not in first_seen:
            first_seen.append(step)
    assert first_seen == list(INSTRUMENT_STEPS), events
    # every node really ran (nothing skipped) and finished
    final = {s["step"]: s["status"] for s in job["steps"]}
    assert final == dict.fromkeys(INSTRUMENT_STEPS, "done"), final
    # node steps were live: each was "running" before it was "done"
    for s in INSTRUMENT_STEPS[1:]:
        assert events.index((s, "running")) < events.index((s, "done")), s


def test_M13_T02_G2_result_has_diff_and_named_endpoints(client, golden) -> None:
    """M13-T02-G2: the result includes the diff and at least one named endpoint; the scan
    and its endpoints are stored; coverage before/after is reported."""
    job = _instrument(client)
    ins = job["result"]["instrument"]
    assert "@telltale.capture" in ins["diff"] and "+import telltale" in ins["diff"]
    assert ins["scanner_endpoints"] >= 1 and ins["endpoint_count"] >= 2
    names = {e["name"]: e["source"] for e in ins["endpoints"]}
    assert all(" › " in n for n in names), names
    assert names["golden-loop › reviewed_tool"] == "scenario"
    assert ins["coverage_before"] == 0.0 and ins["coverage_after"] == 1.0
    assert ins["branch"].startswith("telltale/instrument-")
    # stored: the scan and every endpoint (scanner + scenario manifest)
    scans = client.get("/api/scans").json()
    assert [s["scan_id"] for s in scans] == [ins["scan_id"]]
    stored = {e["endpoint_id"] for e in client.get("/api/endpoints").json()}
    assert {e["endpoint_id"] for e in ins["endpoints"]} <= stored
    # the sandbox copy is patched; the pinned source is untouched
    work = Path(client.app.state.settings.demo.work_dir)
    sandbox = work / "targets" / "golden-loop" / "golden-loop"
    patched = "".join(p.read_text() for p in sandbox.rglob("*.py"))
    assert "@telltale.capture" in patched
    original = "".join(p.read_text() for p in golden["src"].rglob("*.py"))
    assert "telltale" not in original
    targets = {t["id"]: t for t in client.get("/api/demo/targets").json()}
    assert targets["golden-loop"]["instrumented"] is True


def test_M13_T02_G3_claude_code_instrument_writes_hooks(client, tmp_path) -> None:
    """M13-T02-G3: the Claude Code target's instrument writes hooks (project scope, in the
    sandbox repo) and reports ``done``; the user's own settings are never touched."""
    home_settings = Path.home() / ".claude" / "settings.json"
    before = home_settings.read_bytes() if home_settings.exists() else None
    job = _instrument(client, "claude-code-bmad")
    assert job["status"] == "done", job
    assert [s["step"] for s in job["steps"]] == ["snapshot", "install", "verify"]
    work = Path(client.app.state.settings.demo.work_dir)
    settings = work / "targets" / "claude-code-bmad" / "workspace" / ".claude" / "settings.json"
    data = json.loads(settings.read_text())
    assert {"PreToolUse", "PostToolUse", "UserPromptSubmit"} <= set(data["hooks"])
    assert "telltale-hook" in json.dumps(data["hooks"])
    ins = job["result"]["instrument"]
    assert ins["hooks"] and ins["settings_path"].endswith(".claude/settings.json")
    assert (home_settings.read_bytes() if home_settings.exists() else None) == before
    assert not (
        Path(__file__).resolve().parents[4] / ".claude" / "settings.json.telltale-state"
    ).exists()
    targets = {t["id"]: t for t in client.get("/api/demo/targets").json()}
    assert targets["claude-code-bmad"]["instrumented"] is True


def test_M13_T02_B1_scanner_needs_human_fails_job_with_check(client, monkeypatch) -> None:
    """M13-T02-B1: scanner ``needs_human`` → the job ends ``failed`` with the failing check
    shown (a patch that changes business logic fails the AST allow-list on every attempt)."""
    import telltale_scanner.graph as graph

    real = graph.run_scan

    def sabotage(patched: Path, attempt: int) -> None:
        for py in sorted(patched.rglob("*.py")):
            if "tests" not in py.parts and "telltale" in py.read_text():
                py.write_text(py.read_text() + "\nBUSINESS_LOGIC_CHANGED = 1\n")
                return

    monkeypatch.setattr(graph, "run_scan", lambda *a, **k: real(*a, patch_hook=sabotage, **k))
    job = _instrument(client)
    assert job["status"] == "failed", job
    assert "needs a human" in job["error"]
    assert "BUSINESS_LOGIC_CHANGED" in job["error"] or "AST" in job["error"]
    verify = next(s for s in job["steps"] if s["step"] == "verify")
    assert verify["status"] == "failed" and verify["detail"]
    targets = {t["id"]: t for t in client.get("/api/demo/targets").json()}
    assert targets["golden-loop"]["instrumented"] is False


def test_M13_T02_B2_reinstrument_is_already_instrumented(client) -> None:
    """M13-T02-B2: re-instrumenting an instrumented target → no new diff, job ``done``
    ("already instrumented")."""
    first = _instrument(client)
    assert first["status"] == "done"
    again = _instrument(client)
    assert again["status"] == "done", again
    ins = again["result"]["instrument"]
    assert ins["already_instrumented"] is True and ins["diff"] == ""
    assert "already instrumented" in ins["summary"]
    assert ins["endpoint_count"] == first["result"]["instrument"]["endpoint_count"]
    assert len(client.get("/api/scans").json()) == 1  # no second scan
    cc1 = _instrument(client, "claude-code-bmad")
    cc2 = _instrument(client, "claude-code-bmad")
    assert cc1["status"] == cc2["status"] == "done"
    assert cc2["result"]["instrument"]["already_instrumented"] is True


def test_M13_T02_extra_unfetched_source_fails_with_fetch_hint(client, golden) -> None:
    """Extra: a target whose source isn't fetched fails at snapshot with the fetch command."""
    import shutil

    shutil.rmtree(golden["src"])
    job = _instrument(client)
    assert job["status"] == "failed"
    assert "fetch_targets.py golden-loop" in job["error"]
    assert job["steps"][0] == {**job["steps"][0], "step": "snapshot", "status": "failed"}
