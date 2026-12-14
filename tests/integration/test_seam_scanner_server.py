"""Cross-module seam: scanner (M07 discovery/naming + M08 patch/verify) -> running server (M09)
-> storage (M03).

A real `telltale scan` instruments a golden repo while the server is up. The scan report must
reach the server (`/api/scans/import`), and the server's endpoints must agree with the
manifest the scanner committed on the instrument branch (IDs, names, kinds, sensor profiles),
and the user's current branch must be untouched. (Rename write-back: M09-T03-G2.)
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from ruamel.yaml import YAML

from telltale_scanner.testing import golden_dir, make_git_repo
from telltale_server.app.main import create_app
from telltale_server.app.testing import LiveServer, settings_for

TELLTALE = [sys.executable, "-m", "telltale_cli.main"]


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    return make_git_repo(golden_dir() / "custom_loop", tmp_path / "repos" / "custom_loop")


@pytest.mark.integration
def test_scan_reports_into_the_running_server(repo: Path, tmp_path: Path) -> None:
    settings = settings_for(tmp_path / "scan.duckdb")
    with LiveServer(create_app(settings)) as server:
        env = {
            **os.environ,
            "TELLTALE__SERVER__HOST": "127.0.0.1",
            "TELLTALE__SERVER__PORT": str(server.port),
            "TELLTALE__SCANNER__WORK_DIR": str(tmp_path / "work"),
            "TELLTALE__SDK__EXPORTER": "none",  # the scanner traces itself; keep it local
        }
        env.pop("TELLTALE__MODELS__SCANNER", None)  # rule-based names: no LLM cost in tests
        proc = subprocess.run(
            # H03-Q3: a non-interactive scan must confirm writes explicitly.
            [*TELLTALE, "scan", str(repo), "--json", "--yes"],
            capture_output=True,
            text=True,
            env=env,
            timeout=600,
        )
        assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]

        scans = httpx.get(f"{server.url}/api/scans").json()
        assert scans, "scan report never reached the server"
        scan = scans[0]
        assert scan["status"] == "succeeded"
        assert scan["coverage_after"] == 1.0

        branch = f"telltale/instrument-{scan['scan_id']}"
        manifest_text = subprocess.run(
            ["git", "-C", str(repo), "show", f"{branch}:telltale.yaml"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        manifest = YAML(typ="safe").load(manifest_text)
        expected = {e["id"]: e for e in manifest["endpoints"]}
        assert expected, "manifest lists no endpoints"

        server_eps = {e["endpoint_id"]: e for e in httpx.get(f"{server.url}/api/endpoints").json()}
        for eid, ep in expected.items():
            assert eid in server_eps, f"{eid} ({ep['name']}) not synced to the server"
            got = server_eps[eid]
            assert got["name"] == ep["name"]
            assert got["kind"] == ep["kind"]
            if ep.get("sensors"):
                assert got["sensor_profile"] == ep["sensors"], eid

        # The user's current branch was never touched.
        current = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert current != branch
