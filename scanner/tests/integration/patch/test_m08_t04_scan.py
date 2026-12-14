"""M08-T04: Write node and full `telltale scan`."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from telltale_core.manifest import load_manifest
from telltale_core.models import ScanReport
from telltale_scanner.patch import git_ops
from telltale_scanner.testing import git, instrument, instrument_settings
from telltale_scanner.writer import MANIFEST_FILE

pytestmark = pytest.mark.usefixtures("quiet_sdk", "no_claude")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _cli(*args: str, work_dir: Path, port: int | None = None) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "TELLTALE__SCANNER__WORK_DIR": str(work_dir),
        "TELLTALE__SCANNER__SEMGREP": "false",
        "TELLTALE__COMPUTE__RUNTIME": "local",
        "TELLTALE__SDK__EXPORTER": "none",
        "TELLTALE__SERVER__PORT": str(port or _free_port()),
    }
    return subprocess.run(
        [sys.executable, "-m", "telltale_cli.main", *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=600,
    )


@pytest.mark.parametrize("name", ["custom_loop", "raw_openai", "langgraph_support"])
def test_M08_T04_G1_full_scan_on_golden_repos(golden_git, work_dir, tmp_path, name) -> None:
    repo = golden_git(name)
    head = git(repo, "rev-parse", "HEAD").strip()
    res = instrument(repo, work_dir)
    rep = res.report
    assert rep.status == "succeeded", rep.verify
    assert rep.verify is not None and rep.verify.passed
    assert rep.branch == f"telltale/instrument-{rep.scan_id}"
    sha = git(repo, "rev-parse", rep.branch).strip()
    assert git(repo, "rev-parse", f"{sha}^").strip() == head  # one commit on top of HEAD
    assert git(repo, "rev-parse", "HEAD").strip() == head  # current branch untouched
    assert git(repo, "status", "--porcelain").strip() == ""  # .telltale/ is excluded
    msg = git(repo, "log", "-1", "--format=%s", sha).strip()
    assert msg.startswith("telltale: instrument ") and msg.endswith(f"(scan {rep.scan_id})")
    # the committed manifest is valid and lists the endpoints, with parse= mappings
    (tmp_path / "m.yaml").write_text(git(repo, "show", f"{sha}:{MANIFEST_FILE}"))
    manifest = load_manifest(tmp_path / "m.yaml")
    assert {e.id for e in manifest.endpoints} == {e.endpoint_id for e in rep.endpoints}
    changed = git(repo, "show", "--name-only", "--format=", sha).split()
    assert MANIFEST_FILE in changed and sorted(changed) == sorted(p.file for p in rep.patches)
    if name == "custom_loop":
        assert "local_generate" in manifest.parsers
        assert msg == f"telltale: instrument 3 endpoints (scan {rep.scan_id})"


def test_M08_T04_G2_scan_report_json_validates(golden_git, work_dir) -> None:
    repo = golden_git("custom_loop")
    out = _cli("scan", str(repo), "--yes", "--json", work_dir=work_dir)
    assert out.returncode == 0, out.stderr
    report = ScanReport.model_validate_json(out.stdout)
    assert report.type == "full" and report.status == "succeeded"
    assert report.coverage_before == 0.0 and report.coverage_after == 1.0
    assert report.verify is not None and report.verify.passed
    assert report.patches and report.endpoints and report.agent_reports
    agents = [r.agent for r in report.agent_reports]
    assert agents[-4:] == ["plan", "patch", "verify", "write"]
    stored = repo / ".telltale" / "scans" / f"{report.scan_id}.json"
    assert ScanReport.model_validate_json(stored.read_text()) == report
    state = json.loads((repo / ".telltale" / "state.json").read_text())
    assert state["last_scanned_sha"] == report.commit_sha
    assert state["branch"] == report.branch


def test_M08_T04_B1_server_down_report_file_and_import_hint(golden_git, work_dir) -> None:
    repo = golden_git("custom_loop")
    port = _free_port()
    out = _cli("scan", str(repo), "--yes", work_dir=work_dir, port=port)
    assert out.returncode == 0, out.stderr
    assert f"server not running at http://127.0.0.1:{port}" in out.stdout
    assert f"http://127.0.0.1:{port}/api/scans/import" in out.stdout
    files = list((repo / ".telltale" / "scans").glob("sc_*.json"))
    assert len(files) == 1 and str(files[0]) in out.stdout
    lines = out.stdout.splitlines()
    assert lines[1].startswith("plan: init() in loop.py, @capture on 3 functions")
    assert lines[2].startswith("patch: branch telltale/instrument-sc_")
    assert lines[3].startswith("verify: AST ok | tests 2/2 | smoke spans")
    assert "coverage: 0.00 → 1.00" in lines


def test_M08_T04_extra_server_running_report_imported(golden_git, work_dir) -> None:
    got: list[dict] = []

    class Api(BaseHTTPRequestHandler):
        def log_message(self, *a) -> None:  # noqa: ANN002
            return None

        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200 if self.path == "/api/health" else 404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            body = self.rfile.read(int(self.headers["Content-Length"]))
            got.append(json.loads(body))
            self.send_response(201)
            self.end_headers()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        settings = instrument_settings(work_dir, server={"port": httpd.server_address[1]})
        res = instrument(golden_git("custom_loop"), work_dir, settings=settings)
    finally:
        httpd.shutdown()
    assert res.import_message is None
    assert len(got) == 1 and ScanReport.model_validate(got[0]).scan_id == res.report.scan_id


def test_M08_T04_B2_interrupted_scan_leaves_no_half_applied_branch(
    golden_git, work_dir, monkeypatch
) -> None:
    repo = golden_git("custom_loop")
    head = git(repo, "rev-parse", "HEAD").strip()
    real = git_ops._git
    calls = {"n": 0}

    def flaky(cwd, *args, **kw):  # noqa: ANN001, ANN002, ANN003, ANN202
        if args and args[0] == "update-index":
            calls["n"] += 1
            if calls["n"] == 3:  # interrupt half-way through staging the patched files
                raise KeyboardInterrupt
        return real(cwd, *args, **kw)

    monkeypatch.setattr(git_ops, "_git", flaky)
    with pytest.raises(KeyboardInterrupt):
        instrument(repo, work_dir)
    monkeypatch.setattr(git_ops, "_git", real)
    assert calls["n"] == 3
    assert "telltale/" not in git(repo, "branch", "--list")
    assert git(repo, "rev-parse", "HEAD").strip() == head
    assert git(repo, "status", "--porcelain", "--untracked-files=no").strip() == ""

    # an interrupt after the commit object exists but before the ref is published: same
    def no_publish(*a, **kw) -> None:  # noqa: ANN002, ANN003
        raise KeyboardInterrupt

    monkeypatch.setattr(git_ops, "publish_branch", no_publish)
    with pytest.raises(KeyboardInterrupt):
        instrument(repo, work_dir / "2")
    assert "telltale/" not in git(repo, "branch", "--list")
    assert git(repo, "rev-parse", "HEAD").strip() == head


def test_M08_T04_extra_no_entry_point_exit_1_and_entry_flag(golden_git, work_dir) -> None:
    repo = golden_git("raw_anthropic")
    out = _cli("scan", str(repo), "--yes", work_dir=work_dir)
    assert out.returncode == 1 and "no entry point detected" in out.stdout
    assert "faqbot/assistant.py:ask" in out.stdout
    out = _cli("scan", str(repo), "--yes", "--entry", "faqbot/assistant.py:ask", work_dir=work_dir)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "status: succeeded" in out.stdout


def test_M08_T04_extra_needs_human_exit_3_nothing_committed(golden_git, work_dir) -> None:
    def tamper(patched: Path, attempt: int) -> None:
        f = patched / "taskrunner/notes.py"
        f.write_text(f.read_text().replace('f"{name}.md"', 'f"{name}.txt"'))

    repo = golden_git("custom_loop")
    res = instrument(repo, work_dir, patch_hook=tamper)
    assert res.report.status == "needs_human" and res.report.branch is None
    assert "telltale/" not in git(repo, "branch", "--list")
    assert not (repo / ".telltale" / "state.json").exists()  # last_scanned_sha not advanced
    assert (repo / ".telltale" / "scans" / f"{res.report.scan_id}.json").is_file()
