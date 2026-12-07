"""``make demo`` (M13-T06, M13-Q2): the one-command demo, after ``make up``.

``make demo`` = Docker check → ``make up`` (collector + proxy) → build the dashboard →
``telltale demo start``, which:

1. fetches any demo target source that isn't fetched yet (pinned, license-checked);
2. starts the decision service on the host when model files exist (``make models``) and none
   answers at ``models.decision.url``; without model files the server uses its rule fallback;
3. runs the server on the host (``server.host:server.port``) and, once it answers, opens the
   Demo page (``demo.open_browser``). Ctrl+C stops the server and the decision service.

Docker not running → a clear message and exit 1 (``telltale demo check-docker``).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

from telltale_core.config import Settings

INTERIM = "interim/protectai-deberta-v3-injection-v2"
DOCKER_HINT = (
    "Docker is not running (or not installed). `make demo` runs the collector, the LLM proxy "
    "and the target sandboxes in Docker: start Docker Desktop (or the docker daemon) and run "
    "`make demo` again. Without Docker, evaluators can run `uv run telltale demo all --mode "
    "replay --headless --runtime local`."
)


def docker_problem(timeout_s: float = 15.0) -> str | None:
    """None when the Docker daemon answers, else a message saying what to do."""
    if shutil.which("docker") is None:
        return "docker: command not found. " + DOCKER_HINT
    try:
        proc = subprocess.run(  # noqa: S603 - fixed argv
            ["docker", "info", "--format", "{{.ServerVersion}}"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"docker info failed ({exc}). " + DOCKER_HINT
    if proc.returncode != 0 or not proc.stdout.strip():
        lines = (proc.stderr or proc.stdout).strip().splitlines()
        detail = lines[-1].strip() if lines else "docker info failed"
        return detail + ("" if detail[-1:] in ".?!" else ".") + " " + DOCKER_HINT
    return None


def answers(url: str, timeout_s: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout_s) as resp:  # noqa: S310 - local URL
            return resp.status < 500
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except (urllib.error.URLError, OSError, TimeoutError):
        return False


def wait_until(url: str, timeout_s: float, stop: threading.Event | None = None) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if stop is not None and stop.is_set():
            return False
        if answers(url):
            return True
        time.sleep(0.5)
    return False


def server_url(settings: Settings) -> str:
    host = settings.server.host
    host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host  # noqa: S104 - display only
    return f"http://{host}:{settings.server.port}"


def fetch_missing_sources(
    say: Callable[[str], None], registry: Any = None, only: list[str] | None = None
) -> None:
    """Fetch pinned sources of git Python targets that aren't fetched yet (the Claude Code
    target uses an in-repo sandbox). A failed fetch is reported, never raised."""
    from telltale_server.scenarios.fetch import fetch_all
    from telltale_server.scenarios.targets import load_registry

    registry = registry or load_registry()
    missing = [
        t.id
        for t in registry.targets
        if (only is None or t.id in only)
        and not t.local
        and t.type != "claude-code"
        and not t.src_dir().is_dir()
    ]
    if not missing:
        say("targets: all sources fetched")
        return
    say(f"targets: fetching {', '.join(missing)} (pinned snapshots)…")
    for r in fetch_all(registry, missing):
        if r.ok:
            say(f"targets: {r.id} fetched {(r.commit or '')[:12]}")
        else:
            say(f"targets: {r.id} not fetched ({r.error}); its card will say how to fetch it")


def model_paths(settings: Settings, root: Path | None = None) -> tuple[str | None, str | None]:
    """(adapter dir, interim dir) for the decision service: config values, else what
    ``make models`` installed under ``demo.release.dest``."""
    from telltale_server.demo.model_files import resolve_dest

    cfg = settings.models.decision
    dest = resolve_dest(settings, root)
    adapter = cfg.adapter_path
    if adapter is None and (dest / "current" / "meta.json").is_file():
        adapter = str(dest / "current")
    interim = cfg.interim_path
    if interim is None and (dest / INTERIM).is_dir():
        interim = str(dest / INTERIM)
    return adapter, interim


def start_decision_service(
    settings: Settings, say: Callable[[str], None], root: Path | None = None
) -> subprocess.Popen[bytes] | None:
    url = settings.models.decision.url.rstrip("/")
    if answers(url + "/v1/health"):
        say(f"decision model: already running at {url}")
        return None
    adapter, interim = model_paths(settings, root)
    if adapter is None and interim is None:
        say("decision model: no model files (run `make models`); sensors use their rule fallback")
        return None
    argv = [sys.executable, "-m", "telltale_models", "serve"]
    if adapter:
        argv += ["--set", f"models.decision.adapter_path={adapter}"]
    if interim:
        argv += ["--set", f"models.decision.interim_path={interim}"]
    log_dir = Path(settings.demo.work_dir).expanduser()
    log_dir.mkdir(parents=True, exist_ok=True)
    log = (log_dir / "decision-service.log").open("ab")
    proc = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT)  # noqa: S603
    which = "trained model" if adapter else "interim classifier"
    if wait_until(url + "/v1/health", 90):
        say(f"decision model: started at {url} ({which})")
    else:
        say(f"decision model: did not answer at {url}; sensors use their rule fallback")
    return proc


def open_when_ready(settings: Settings, say: Callable[[str], None], stop: threading.Event) -> None:
    base = server_url(settings)
    if not wait_until(base + "/api/health", 120, stop):
        return
    page = base + "/demo"
    say(f"Demo ready: {page}  (Ctrl+C stops the server)")
    if settings.demo.open_browser:
        try:
            webbrowser.open(page)
        except Exception as exc:  # no browser on this machine: the URL is printed above
            say(f"could not open a browser ({exc})")


def start(
    settings: Settings,
    *,
    say: Callable[[str], None] = print,
    fetch: bool = True,
    run_server: Callable[[Settings], Any] | None = None,
) -> int:
    base = server_url(settings)
    if answers(base + "/api/health"):
        say(f"server: already running at {base}")
        if settings.demo.open_browser:
            webbrowser.open(base + "/demo")
        say(f"Demo: {base}/demo")
        return 0
    if not (Path(settings.server.static_dir) / "index.html").is_file():
        say(
            f"dashboard: not built in {settings.server.static_dir} (run `make demo`, or "
            "`npm --prefix dashboard run build`); the API still runs"
        )
    if fetch:
        try:
            fetch_missing_sources(say)
        except Exception as exc:
            say(f"targets: could not fetch sources ({str(exc)[:200]}); continuing")
    decision = start_decision_service(settings, say)
    stop = threading.Event()
    threading.Thread(
        target=open_when_ready, args=(settings, say, stop), daemon=True, name="open-demo"
    ).start()
    if run_server is None:
        from telltale_server.app.main import main as run_server
    try:
        run_server(settings)
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        if decision is not None:
            decision.terminate()
            try:
                decision.wait(10)
            except subprocess.TimeoutExpired:
                decision.kill()
    return 0


__all__ = ["DOCKER_HINT", "docker_problem", "model_paths", "start", "start_decision_service"]
