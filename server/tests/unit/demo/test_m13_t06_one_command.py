"""M13-T06: the one-command demo — ``make demo`` (Docker check → make up → dashboard build →
server on the host → Demo page), the headless evaluator run ``telltale demo all --mode replay
--headless`` and ``make models`` (M13-Q4)."""

from __future__ import annotations

import contextlib
import hashlib
import http.server
import io
import json
import os
import signal
import socket
import subprocess
import tarfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from telltale_core.config import load_config
from telltale_server.demo import launcher
from telltale_server.demo.cli import app
from telltale_server.demo.headless import Scorecard, TargetScore, format_scorecard
from telltale_server.demo.model_files import ModelsResult, fetch_models
from telltale_server.scenarios.scenario import load_for_target
from telltale_server.scenarios.targets import load_registry

ROOT = Path(__file__).resolve().parents[4]
runner = CliRunner()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _closed_url() -> str:
    return f"http://127.0.0.1:{_free_port()}"


def _demo_args(tmp: Path, *extra: str) -> list[str]:
    return [
        "--set",
        f"demo.work_dir={tmp / 'work'}",
        "--set",
        f"models.decision.url={_closed_url()}",
        "--set",
        "models.decision.timeout_s=0.2",
        *extra,
    ]


# --- G2: headless evaluator run ---------------------------------------------------------------


def test_M13_T06_G2_headless_prints_expected_sensors_and_exits_0(tmp_path: Path) -> None:
    """M13-T06-G2: the headless run prints each target's instrument result, run and sensors
    fired (expected ones included), the live counts, and exits 0. Claude Code target here
    (no fetched source needed); all four targets in the slow variant."""
    args = ["all", "--mode", "replay", "--headless", "--runtime", "local"]
    args += ["--target", "claude-code-bmad", "--no-fetch", *_demo_args(tmp_path)]
    res = runner.invoke(app, args)
    assert res.exit_code == 0, res.output
    out = res.stdout
    assert out.splitlines()[0] == "mode: replay"
    line = next(x for x in out.splitlines() if x.startswith("claude-code-bmad"))
    assert "instrument ✔ (hooks)" in line and "run ✔ 7 tool calls" in line
    assert "findings: injection (agent refused the rest)" in line
    assert "MISSING" not in out
    assert out.splitlines()[-1].startswith("events captured ")
    assert "→ needs review" in out.splitlines()[-1]
    assert "precision" not in out.lower()
    # the throwaway storage and sandboxes are gone
    assert not any((tmp_path / "work" / "headless").glob("*/telltale.duckdb"))

    res = runner.invoke(app, [*args, "--json", "--keep", str(tmp_path / "kept")])
    assert res.exit_code == 0, res.output
    card = json.loads(res.stdout)
    expected = {str(s) for s in load_for_target("claude-code-bmad")[1].expected.sensors}
    (t,) = card["targets"]
    assert t["status"] == "done" and expected <= set(t["sensors_fired"]) and not t["missing"]
    assert card["ok"] and card["events_captured"] > 0 and card["needs_review"] >= 1
    assert (tmp_path / "kept" / "telltale.duckdb").is_file()


@pytest.mark.slow
def test_M13_T06_G2_headless_all_four_targets(tmp_path: Path) -> None:
    """M13-T06-G2 (all targets; needs fetched sources): every target fires its expected
    sensors and the run exits 0."""
    for t in load_registry().targets:
        if not t.local and t.type != "claude-code" and not t.src_dir().is_dir():
            pytest.skip(f"{t.id} not fetched: uv run python scripts/fetch_targets.py {t.id}")
    res = runner.invoke(
        app,
        ["all", "--headless", "--runtime", "local", "--no-fetch", "--json", *_demo_args(tmp_path)],
    )
    assert res.exit_code == 0, res.output
    card = json.loads(res.stdout)
    assert [t["target"] for t in card["targets"]] == load_registry().ids()
    for t in card["targets"]:
        expected = {str(s) for s in load_for_target(t["target"])[1].expected.sensors}
        assert t["status"] == "done", t
        assert expected <= set(t["sensors_fired"]), t
    assert card["ok"]


def test_M13_T06_G2_scorecard_flags_failures_and_missing_sensors() -> None:
    """M13-T06-G2 (bad path): a failed target or a missing expected sensor is shown and makes
    the run not ok (exit 1)."""
    ok = TargetScore("a", "done", "instrument ✔ (2 endpoints)", "run ✔ 3 steps",
                     ["prompt_injection", "secret_leak"], ["prompt_injection"])  # fmt: skip
    miss = TargetScore("bb", "done", "instrument ✔ (1 endpoints)", "run ✔ 1 steps",
                       ["secret_leak"], ["secret_leak", "loop_detector"])  # fmt: skip
    failed = TargetScore("ccc", "failed", "", "", [], ["secret_leak"], error="boom")
    card = Scorecard("replay", "local", [ok], events=1912, needs_review=17)
    assert card.ok
    text = format_scorecard(card)
    assert "a ...." in text and "findings: injection, secret_leak" in text
    assert text.splitlines()[-1] == "events captured 1,912 → needs review 17"
    card.targets += [miss, failed]
    assert not card.ok
    text = format_scorecard(card)
    assert "MISSING expected: loop" in text
    assert "ccc " in text and "FAILED: boom" in text
    assert not Scorecard("replay", "local").ok  # nothing ran


def test_M13_T06_G2_cli_rejects_bad_arguments(tmp_path: Path) -> None:
    """M13-T06-G2 (bad path): unknown target, mode or runtime → exit 2 with the reason."""
    base = ["all", "--headless", "--no-fetch", *_demo_args(tmp_path)]
    res = runner.invoke(app, [*base, "--target", "nope"])
    assert res.exit_code == 2 and "unknown target(s) nope" in res.output
    assert runner.invoke(app, [*base, "--mode", "fast"]).exit_code == 2
    assert runner.invoke(app, [*base, "--runtime", "k8s"]).exit_code == 2


def test_M13_T06_all_without_headless_needs_a_running_server(tmp_path: Path) -> None:
    """Without --headless, run all starts on the running server; none → clear message, 1."""
    res = runner.invoke(app, ["all", *_demo_args(tmp_path, "--set", f"server.port={_free_port()}")])
    assert res.exit_code == 1
    assert "no Telltale server" in res.output and "--headless" in res.output


# --- B1: Docker not running -------------------------------------------------------------------


def _no_docker_env() -> dict[str, str]:
    return {**os.environ, "DOCKER_HOST": "unix:///nonexistent/telltale-test/docker.sock"}


def test_M13_T06_B1_docker_not_running_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """M13-T06-B1: Docker not running → ``check-docker`` (the first step of ``make demo``)
    prints what to do and exits 1; same when the docker CLI is missing."""
    monkeypatch.setenv("DOCKER_HOST", "unix:///nonexistent/telltale-test/docker.sock")
    res = runner.invoke(app, ["check-docker"])
    assert res.exit_code == 1
    assert "Docker is not running" in res.output and "make demo" in res.output
    monkeypatch.setenv("PATH", "/nonexistent")
    problem = launcher.docker_problem()
    assert problem is not None and "docker: command not found" in problem


def test_M13_T06_B1_make_demo_without_docker_exits_nonzero(tmp_path: Path) -> None:
    """M13-T06-B1: ``make demo`` with no Docker daemon → clear message, non-zero exit, and
    nothing else starts (no compose, no server)."""
    proc = subprocess.run(  # noqa: S603
        ["make", "--no-print-directory", "demo"],  # noqa: S607
        cwd=ROOT,
        env=_no_docker_env(),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode != 0
    assert "Docker is not running" in proc.stderr
    assert "docker compose" not in proc.stdout + proc.stderr
    assert "Demo ready" not in proc.stdout


# --- G1: make demo reaches the Demo page ------------------------------------------------------


@pytest.mark.sandbox
def test_M13_T06_G1_make_demo_reaches_demo_page(tmp_path: Path) -> None:
    """M13-T06-G1 (needs Docker): ``make demo`` brings up the collector and proxy, builds the
    dashboard, starts the server on the host and serves the Demo page with the 4 targets."""
    if launcher.docker_problem() is not None:
        pytest.skip("Docker is not running")
    port = _free_port()
    env = {
        **os.environ,
        "TELLTALE__SERVER__PORT": str(port),
        "TELLTALE__STORAGE__URL": str(tmp_path / "demo.duckdb"),
        "TELLTALE__DEMO__WORK_DIR": str(tmp_path / "work"),
        "TELLTALE__DEMO__OPEN_BROWSER": "false",
    }
    log = (tmp_path / "make-demo.log").open("w")
    proc = subprocess.Popen(  # noqa: S603
        ["make", "--no-print-directory", "demo"],  # noqa: S607
        cwd=ROOT,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline and proc.poll() is None:
            if launcher.answers(base + "/api/health"):
                break
            time.sleep(1)
        assert proc.poll() is None, (tmp_path / "make-demo.log").read_text()[-3000:]
        page = httpx.get(base + "/demo", timeout=10)
        assert page.status_code == 200 and '<div id="root"' in page.text
        targets = httpx.get(base + "/api/demo/targets", timeout=10).json()
        assert [t["id"] for t in targets] == load_registry().ids()
        assert "Demo ready" in (tmp_path / "make-demo.log").read_text()
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGINT)
        try:
            proc.wait(30)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)


# --- launcher pieces ---------------------------------------------------------------------------


def _settings(tmp: Path, **sections: Any) -> Any:
    base: dict[str, Any] = {
        "demo": {
            "work_dir": str(tmp / "work"),
            "open_browser": False,
            "release": {"dest": str(tmp / "artifacts")},
        },  # fmt: skip
        "models": {"decision": {"url": _closed_url()}},
        "server": {"port": _free_port(), "static_dir": str(tmp / "static")},
    }
    for k, v in sections.items():
        base[k] = {**base.get(k, {}), **v}
    return load_config(overrides=base)


def test_M13_T06_start_runs_server_without_model_files(tmp_path: Path) -> None:
    """``telltale demo start``: no model files → no decision service (rule fallback, said so);
    the server runs with the configured settings; a missing dashboard build is reported."""
    s = _settings(tmp_path)
    said: list[str] = []
    ran: list[Any] = []
    assert launcher.start(s, say=said.append, fetch=False, run_server=ran.append) == 0
    assert ran == [s]
    assert any("no model files (run `make models`)" in x for x in said)
    assert any("dashboard: not built" in x for x in said)


def test_M13_T06_start_when_server_already_running(tmp_path: Path) -> None:
    """A server already answering on server.port is reused (nothing new is started)."""

    class Health(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *a: Any) -> None:
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        s = _settings(tmp_path, server={"port": srv.server_address[1]})
        said: list[str] = []
        ran: list[Any] = []
        assert launcher.start(s, say=said.append, run_server=ran.append) == 0
        assert ran == [] and any("already running" in x for x in said)
    finally:
        srv.shutdown()


def test_M13_T06_model_paths_from_config_or_make_models(tmp_path: Path) -> None:
    """The decision service uses configured paths, else what ``make models`` installed."""
    s = _settings(tmp_path)
    assert launcher.model_paths(s) == (None, None)
    dest = tmp_path / "artifacts"
    (dest / "tt-mbert-x").mkdir(parents=True)
    (dest / "tt-mbert-x" / "meta.json").write_text("{}")
    (dest / "current").symlink_to("tt-mbert-x")
    (dest / launcher.INTERIM).mkdir(parents=True)
    assert launcher.model_paths(s) == (str(dest / "current"), str(dest / launcher.INTERIM))
    s2 = _settings(tmp_path, models={"decision": {"adapter_path": "/a", "interim_path": "/i"}})
    assert launcher.model_paths(s2) == ("/a", "/i")


def test_M13_T06_fetch_missing_sources_reports_failures(tmp_path: Path, monkeypatch) -> None:
    """Missing git target sources are fetched; a failed fetch is reported, never raised."""
    from telltale_server.scenarios import fetch as fetch_mod

    calls: list[list[str]] = []

    class R:
        def __init__(self, id_: str, ok: bool) -> None:
            self.id, self.ok, self.commit, self.error = id_, ok, "abc", "network down"

    def fake_fetch_all(registry: Any, ids: list[str]) -> list[R]:
        calls.append(ids)
        return [R(i, i != "react-agent") for i in ids]

    monkeypatch.setattr(fetch_mod, "fetch_all", fake_fetch_all)
    monkeypatch.setattr(
        "telltale_server.scenarios.targets.Target.src_dir", lambda self, root=None: tmp_path / "x"
    )
    said: list[str] = []
    launcher.fetch_missing_sources(said.append)
    # the local target and Claude Code (in-repo sandbox) need no fetch
    assert len(calls) == 1 and sorted(calls[0]) == ["mini-swe-agent", "react-agent"]
    assert any("react-agent not fetched (network down)" in x for x in said)
    said.clear()
    launcher.fetch_missing_sources(said.append, only=["sdlc-pipeline"])
    assert said == ["targets: all sources fetched"]


# --- make models (M13-Q4) ----------------------------------------------------------------------


@pytest.fixture()
def asset_server(tmp_path: Path) -> Iterator[tuple[str, Path]]:
    """A local HTTP server for release assets (files under the returned folder)."""
    root = tmp_path / "release"
    root.mkdir()

    class Files(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a: Any, **k: Any) -> None:
            super().__init__(*a, directory=str(root), **k)

        def log_message(self, *a: Any) -> None:
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", root
    srv.shutdown()


def _model_tar(path: Path, name: str = "tt-mbert-9.9", files: tuple[str, ...] = ()) -> str:
    files = files or ("meta.json", "model.onnx", "tokenizer.json", "heads.json")
    with tarfile.open(path, "w:gz") as tar:
        for f in files:
            data = b"{}" if f.endswith(".json") else b"onnx"
            info = tarfile.TarInfo(f"{name}/{f}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _release(tmp: Path, **rel: Any) -> Any:
    return load_config(overrides={"demo": {"release": {"dest": str(tmp / "artifacts"), **rel}}})


def test_M13_T06_models_without_release_url_is_graceful(tmp_path: Path) -> None:
    """Q4: no release published yet → said plainly, not a failure (rules + interim)."""
    out = fetch_models(_release(tmp_path), base=False)
    assert not out.failed and out.installed is None
    assert any("not published yet" in x and "interim classifier" in x for x in out.lines)


def test_M13_T06_models_asset_not_found_is_graceful(tmp_path: Path, asset_server) -> None:
    """Q4: the release asset 404s → "asset not found", demo still runs (exit 0)."""
    url, _ = asset_server
    out = fetch_models(_release(tmp_path, url=f"{url}/missing.tar.gz"), base=False)
    assert not out.failed and out.installed is None
    assert any("asset not found" in x for x in out.lines)
    assert not list((tmp_path / "artifacts" / "downloads").iterdir())  # no partial file


def test_M13_T06_models_installs_release_and_keeps_existing_current(
    tmp_path: Path, asset_server
) -> None:
    """Q4: the asset is downloaded, checked, unpacked; ``current`` is created only when absent
    and an existing ``current`` is never changed."""
    url, root = asset_server
    sha = _model_tar(root / "tt.tar.gz")
    s = _release(tmp_path, url=f"{url}/tt.tar.gz", asset="tt.tar.gz", sha256=sha)
    out = fetch_models(s, base=False)
    dest = tmp_path / "artifacts"
    assert not out.failed and out.installed == dest / "tt-mbert-9.9", out.lines
    assert (dest / "tt-mbert-9.9" / "model.onnx").is_file()
    assert (dest / "current").resolve() == (dest / "tt-mbert-9.9").resolve()
    # again, with `current` pointing elsewhere (a locally trained model): kept
    (dest / "current").unlink()
    (dest / "mine").mkdir()
    (dest / "current").symlink_to("mine")
    out = fetch_models(s, base=False)
    assert any("already downloaded" in x for x in out.lines)
    assert any("kept" in x for x in out.lines)
    assert (dest / "current").resolve().name == "mine"


def test_M13_T06_models_corrupt_download_fails(tmp_path: Path, asset_server) -> None:
    """Q4 (bad path): checksum mismatch or an archive without the model → exit 1, nothing
    installed."""
    url, root = asset_server
    _model_tar(root / "tt.tar.gz")
    bad = fetch_models(_release(tmp_path, url=f"{url}/tt.tar.gz", sha256="0" * 64), base=False)
    assert bad.failed and any("checksum mismatch" in x for x in bad.lines)
    _model_tar(root / "half.tar.gz", files=("meta.json",))
    half = fetch_models(
        _release(tmp_path / "h", url=f"{url}/half.tar.gz", asset="half.tar.gz"), base=False
    )
    assert half.failed and any("lacks model.onnx" in x for x in half.lines)
    assert not (tmp_path / "h" / "artifacts" / "current").exists()


def test_M13_T06_models_base_fetch_failure_continues(tmp_path: Path) -> None:
    """Q4: Hugging Face unreachable → said, and the release step still runs."""

    def offline(dest: Path, out: ModelsResult) -> None:
        out.say("base models: modernbert-base not fetched (offline); continuing")

    out = fetch_models(_release(tmp_path), base_fetcher=offline)
    assert out.lines[0].startswith("base models:") and not out.failed
    assert any("not published yet" in x for x in out.lines)


def test_M13_T06_models_cli(tmp_path: Path, asset_server) -> None:
    """``telltale demo models --no-base`` (what ``make models`` runs) with config overrides."""
    url, root = asset_server
    _model_tar(root / "tt.tar.gz")
    res = runner.invoke(
        app,
        [
            "models",
            "--no-base",
            "--set",
            f"demo.release.url={url}/tt.tar.gz",
            "--set",
            "demo.release.asset=tt.tar.gz",
            "--set",
            f"demo.release.dest={tmp_path / 'artifacts'}",
        ],  # fmt: skip
    )
    assert res.exit_code == 0, res.output
    assert "installed" in res.output
    assert (tmp_path / "artifacts" / "current" / "meta.json").is_file()
