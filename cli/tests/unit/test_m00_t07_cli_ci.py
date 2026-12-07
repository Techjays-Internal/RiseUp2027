"""M00-T07 — CLI skeleton, compose skeleton, CI, progress files."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
TELLTALE = [sys.executable, "-m", "telltale_cli.main"]
COMPOSE = ["docker", "compose", "-f", str(ROOT / "deploy" / "docker-compose.yml")]


def _cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([*TELLTALE, *args], capture_output=True, text=True, cwd=ROOT)


def test_M00_T07_G1_version() -> None:
    """M00-T07-G1: `telltale --version` prints the version."""
    result = _cli("--version")
    assert result.returncode == 0
    assert result.stdout.strip() == "telltale 0.1.0"


def test_console_script_installed() -> None:
    """Extra: the `telltale` console script is on the venv PATH."""
    script = Path(sys.executable).parent / "telltale"
    assert script.exists()
    result = subprocess.run([str(script), "--version"], capture_output=True, text=True)
    assert result.stdout.strip() == "telltale 0.1.0"


def test_help_lists_placeholder_groups() -> None:
    """Extra: all planned groups appear in --help."""
    result = _cli("--help")
    assert result.returncode == 0
    for group in ("scan", "run", "report", "demo", "claude-code", "install-hook"):
        assert group in result.stdout


PLANNED_GROUPS = ["scan", "run", "report", "demo", "claude-code", "install-hook"]


def _implemented_groups() -> set[str]:
    """Groups a module has registered through the `telltale.cli` entry point (M00-C10)."""
    from importlib.metadata import entry_points

    return {ep.name for ep in entry_points(group="telltale.cli")}


@pytest.mark.parametrize("group", PLANNED_GROUPS)
def test_M00_T07_B1_placeholder_exits_2(group: str) -> None:
    """M00-T07-B1: an unimplemented command exits 2 with "not implemented in this build".

    Groups that a module has since implemented (registered via `telltale.cli`) are no longer
    placeholders; for those this checks the placeholder message is gone instead.
    """
    result = _cli(group, "./some/path", "--diff")
    if group in _implemented_groups():
        placeholder = f"telltale {group}: not implemented in this build (module"
        assert placeholder not in result.stderr, group
        return
    assert result.returncode == 2
    assert "not implemented in this build" in result.stderr


def _docker_ok() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


def _collector_running() -> bool:
    try:
        with urllib.request.urlopen("http://localhost:13133/", timeout=1) as r:
            return r.status == 200
    except OSError:
        return False


@pytest.mark.integration
def test_M00_T07_G2_make_up_collector_accepts_span() -> None:
    """M00-T07-G2: `make up` starts the collector and it accepts an OTLP test span."""
    if not _docker_ok():
        pytest.skip("Docker not running")
    was_running = _collector_running()
    up = subprocess.run(["make", "up"], cwd=ROOT, capture_output=True, text=True, timeout=900)
    assert up.returncode == 0, up.stdout + up.stderr
    try:
        span = {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": "m00-test"}}
                        ]
                    },
                    "scopeSpans": [
                        {
                            "scope": {"name": "m00"},
                            "spans": [
                                {
                                    "traceId": "5b8efff798038103d269b633813fc60c",
                                    "spanId": "eee19b7ec3c1b174",
                                    "name": "m00-test-span",
                                    "kind": 1,
                                    "startTimeUnixNano": str(time.time_ns()),
                                    "endTimeUnixNano": str(time.time_ns() + 1_000_000),
                                }
                            ],
                        }
                    ],
                }
            ]
        }
        req = urllib.request.Request(
            "http://localhost:4318/v1/traces",
            data=json.dumps(span).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200
        out = ROOT / "deploy" / "data" / "collector" / "otlp-traces.jsonl"
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if out.exists() and "m00-test-span" in out.read_text(errors="ignore"):
                break
            time.sleep(0.5)
        assert "m00-test-span" in out.read_text(errors="ignore")
    finally:
        if not was_running:
            subprocess.run(["make", "down"], cwd=ROOT, capture_output=True, timeout=120)


def test_compose_file_valid() -> None:
    """Extra: compose file validates; placeholders exist for server, models and proxy."""
    if shutil.which("docker") is None:
        pytest.skip("docker CLI not installed")
    result = subprocess.run(
        [*COMPOSE, "config", "--format", "json"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    services = json.loads(result.stdout)["services"]
    assert "otel-collector" in services
    full = subprocess.run(
        [*COMPOSE, "--profile", "placeholder", "config", "--services"],
        capture_output=True,
        text=True,
    )
    assert {"telltale-server", "telltale-models", "litellm-proxy"} <= set(full.stdout.split())


def test_collector_exports_to_file_and_server() -> None:
    """Extra: collector config receives OTLP and exports to a file and telltale-server ingest."""
    cfg = yaml.safe_load((ROOT / "deploy" / "otel-collector.yaml").read_text())
    assert cfg["receivers"]["otlp"]["protocols"]["http"]["endpoint"].endswith(":4318")
    assert cfg["receivers"]["otlp"]["protocols"]["grpc"]["endpoint"].endswith(":4317")
    exporters = cfg["service"]["pipelines"]["traces"]["exporters"]
    assert "file" in exporters and "otlphttp/telltale" in exporters
    assert cfg["exporters"]["otlphttp/telltale"]["traces_endpoint"] == (
        "http://telltale-server:8080/ingest/otlp"
    )


def test_M00_T07_G3_ci_workflow_steps_pass_locally() -> None:
    """M00-T07-G3 (local half): CI workflow is well-formed and its lint + unit steps pass here.

    The remote half (the workflow passing on GitHub) is confirmed when the branch is pushed;
    see docs/progress/M00.md.
    """
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())
    triggers = wf.get("on") or wf.get(True)  # PyYAML parses bare `on` as True
    assert "pull_request" in triggers and triggers["push"]["branches"] == ["main"]
    lint_job = wf["jobs"]["lint-unit"]
    runs = [step["run"] for step in lint_job["steps"] if "run" in step]
    assert "make lint" in runs and "uv sync --locked" in runs
    assert "main" in wf["jobs"]["integration"]["if"]
    for cmd in ("make lint", "make fixtures-validate"):
        result = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, f"{cmd}: {result.stdout[-1500:]}{result.stderr[-1500:]}"
    lock = subprocess.run(["uv", "lock", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert lock.returncode == 0, lock.stderr


def test_progress_files_present() -> None:
    """Extra: STATUS.md lists all 16 modules and every Mxx.md progress file exists."""
    status = (ROOT / "docs" / "progress" / "STATUS.md").read_text()
    for i in range(16):
        module = f"M{i:02d}"
        assert f"| {module} |" in status
        assert (ROOT / "docs" / "progress" / f"{module}.md").is_file()
