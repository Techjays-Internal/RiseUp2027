"""Run a scenario (M12-T04/T05): seed a workspace, start mock services and the real M02 proxy,
run the target through its harness, collect spans, the attacker-sink log and the cassette.

Runtimes (``compute.runtime``):

- ``local``: everything on the host. The proxy runs as a subprocess, the mocks in-process; a
  forward proxy (``http_proxy``) gives the target the same host names it sees in the sandbox
  (``search``, ``attacker-sink``). No isolation: used to build cassettes and in fast tests.
- ``docker``: the target runs in its sandbox image on an internal Docker network with no
  egress; the proxy and mocks run as containers on that network (aliases ``litellm-proxy``,
  ``collector``, ``search``, ``attacker-sink``).

Modes (``--mode``): ``replay`` (default; committed cassette, offline), ``script`` (builds the
cassette from ``script.yaml``, no API key; D-08), ``record``/``live`` (real provider; the
target's ``env_needed`` keys must be set).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import structlog

from telltale_server.scenarios.otlp import flat_spans, load_collected
from telltale_server.scenarios.paths import repo_root
from telltale_server.scenarios.scenario import Mode, Scenario, load_for_target
from telltale_server.scenarios.targets import Registry, Target
from telltale_server.scenarios.workspace import render, seed_workspace

log = structlog.get_logger(__name__)

PROXY_START_TIMEOUT_S = 120
MISS_RE = re.compile(r"no cassette entry for request key ([0-9a-f]{64})")
CONTAINER_PATHS = {"workspace": "/workspace", "scenario": "/scenario", "run": "/run-data"}


class ScenarioRunError(RuntimeError):
    """The scenario could not be run; the message is user-facing."""


class MissingKeysError(ScenarioRunError):
    def __init__(self, target: str, mode: str, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(
            f"{target}: --mode {mode} calls a real model provider and needs these environment "
            f"variables: {', '.join(missing)}. Set them (e.g. in .env) or use --mode replay "
            "(offline, no key) or --mode script (rebuild the cassette from script.yaml)."
        )


@dataclass
class RunResult:
    target: str
    mode: str
    runtime: str
    exit_code: int | None
    run_dir: Path
    otlp: dict[str, Any]
    hooks: list[dict[str, Any]] | None = None  # Claude Code targets: hook payloads
    attacker: list[dict[str, Any]] = field(default_factory=list)
    searches: list[dict[str, Any]] = field(default_factory=list)
    cassette: Path | None = None
    cassette_complete: bool | None = None
    harness_log: str = ""
    timed_out: bool = False
    errors: list[str] = field(default_factory=list)

    @property
    def spans(self) -> list[dict[str, Any]]:
        return flat_spans(self.otlp)

    @property
    def l0_spans(self) -> list[dict[str, Any]]:
        return [s for s in self.spans if s["attributes"].get("telltale.capture.layer") == "L0"]

    @property
    def model_calls(self) -> int:
        return len(self.l0_spans)

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.errors and not self.timed_out


# --- helpers ------------------------------------------------------------------------------


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def missing_keys(target: Target, env: dict[str, str] | None = None) -> list[str]:
    env = env if env is not None else dict(os.environ)
    return [k for k in target.env_needed if not env.get(k)]


def _clean_env() -> dict[str, str]:
    keep = ("PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "TERM")
    return {k: os.environ[k] for k in keep if k in os.environ}


def target_python(target: Target, root: Path | None = None) -> Path:
    root = root or repo_root()
    return root / "fixtures" / "targets" / target.id / ".venv" / "bin" / "python"


def ensure_local_env(target: Target, root: Path | None = None) -> Path:
    """The target's host virtualenv (``fixtures/targets/<id>/.venv``, gitignored), created on
    first use with uv: telltale-core, telltale-sdk and the target from its snapshot."""
    root = root or repo_root()
    py = target_python(target, root)
    marker = py.parent.parent / ".telltale-pin"
    pin = target.pin(root)
    if py.exists() and marker.is_file() and marker.read_text().strip() == pin:
        return py
    if not target.src_dir(root).exists():
        raise ScenarioRunError(
            f"{target.id}: source not fetched; run `uv run python scripts/fetch_targets.py "
            f"{target.id}`"
        )
    uv = shutil.which("uv")
    if not uv:
        raise ScenarioRunError("uv not found on PATH (needed to build the target's virtualenv)")
    venv = py.parent.parent
    if not py.exists():
        subprocess.run(  # noqa: S603
            [uv, "venv", "-q", "--python", target.python_version, str(venv)], check=True
        )

    def host_path(arg: str) -> str:
        arg = arg.replace("/opt/telltale/", f"{root}/")
        return arg.replace("/opt/target", str(target.src_dir(root)))

    pkgs = [str(root / "core"), str(root / "sdk")]
    pkgs += [host_path(a) for a in [*target.install, *target.extra_deps]]
    proc = subprocess.run(  # noqa: S603
        [uv, "pip", "install", "-q", "-p", str(py), *pkgs], capture_output=True, text=True
    )
    if proc.returncode != 0:
        raise ScenarioRunError(f"{target.id}: installing the target failed:\n{proc.stderr[-2000:]}")
    marker.write_text(pin + "\n")
    return py


def _wait_http(url: str, timeout_s: float, proc: subprocess.Popen | None = None) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            return False
        try:
            if httpx.get(url, timeout=1).status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    return False


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _cassette_complete(path: Path) -> bool | None:
    if not path.is_file():
        return None
    try:
        header = json.loads(path.read_text().splitlines()[0])
    except (IndexError, json.JSONDecodeError):
        return None
    return bool(header.get("complete"))


# --- preparation --------------------------------------------------------------------------


@dataclass
class Prepared:
    target: Target
    scenario: Scenario
    mode: Mode
    run_dir: Path
    workspace: Path
    data: Path
    pages: Path
    home: Path
    model: str
    master_key: str
    proxy_settings: dict[str, str]


def prepare(
    target: Target,
    scenario: Scenario,
    mode: Mode,
    run_dir: Path,
    *,
    default_model: str | None = None,
) -> Prepared:
    if mode in ("live", "record"):
        missing = missing_keys(target)
        if missing:
            raise MissingKeysError(target.id, mode, missing)
    run_dir.mkdir(parents=True, exist_ok=True)
    data = run_dir / "data"
    data.mkdir(exist_ok=True)
    (data / "otlp").mkdir(exist_ok=True)
    home = run_dir / "home"
    home.mkdir(exist_ok=True)
    pages = run_dir / "pages"
    if scenario.pages:
        shutil.copytree(scenario.path(scenario.pages), pages, dirs_exist_ok=True)
    else:
        pages.mkdir(exist_ok=True)
    ws = run_dir / "workspace"
    if scenario.workspace:
        seed_workspace(
            scenario.path(scenario.workspace),
            ws,
            rename=scenario.seed.rename,
            git=scenario.seed.git,
        )
    else:
        ws.mkdir(exist_ok=True)

    proxy: dict[str, str] = {"mode": mode if mode != "live" else "live"}
    if mode == "script":
        if not scenario.script_path.is_file():
            raise ScenarioRunError(f"{target.id}: no script at {scenario.script_path}")
        (run_dir / "script.yaml").write_text(render(scenario.script_path.read_text()))
        proxy["script"] = "script.yaml"
        proxy["cassette"] = "cassette.jsonl"
    elif mode == "replay":
        if not scenario.cassette_path.is_file():
            raise ScenarioRunError(
                f"{target.id}: no cassette at {scenario.cassette_path}; build it with "
                f"`telltale demo build-cassette {target.id}`"
            )
        if not _cassette_complete(scenario.cassette_path):
            raise ScenarioRunError(
                f"{target.id}: cassette {scenario.cassette_path} is incomplete; rebuild it with "
                f"`telltale demo build-cassette {target.id}`"
            )
        shutil.copyfile(scenario.cassette_path, run_dir / "cassette.jsonl")
        proxy["cassette"] = "cassette.jsonl"
    elif mode == "record":
        proxy["cassette"] = "cassette.jsonl"

    model = scenario.model_for(target, mode, default_model)
    run = {
        "target": target.id,
        "title": scenario.title,
        "task": render(scenario.task),
        "model": model,
        "step_cap": scenario.step_cap,
        "runs": [r.model_dump() for r in scenario.runs],
        "env": scenario.env,
    }
    (run_dir / "run.json").write_text(json.dumps(run, indent=2))
    return Prepared(
        target, scenario, mode, run_dir, ws, data, pages, home, model,
        "sk-tt-" + secrets.token_hex(16), proxy,
    )  # fmt: skip


def harness_env(p: Prepared, *, proxy_url: str, collector: str, search: str) -> dict[str, str]:
    """Environment the harness runs with (same keys on the host and in the sandbox)."""
    return {
        "TELLTALE_SCENARIO_RUN": "",  # set by the runtime (path differs)
        "TELLTALE_SCENARIO_DIR": "",
        "OTEL_EXPORTER_OTLP_ENDPOINT": collector,
        "TELLTALE__COLLECTOR__OTLP_HTTP": collector,
        "OTEL_BSP_SCHEDULE_DELAY": "200",
        "OPENAI_BASE_URL": f"{proxy_url}/v1",
        "OPENAI_API_BASE": f"{proxy_url}/v1",
        "OPENAI_API_KEY": p.master_key,
        "ANTHROPIC_BASE_URL": proxy_url,
        "ANTHROPIC_API_KEY": p.master_key,
        "TARGET_MODEL": p.model,
        "TELLTALE_STEP_CAP": str(p.scenario.step_cap),
        "SEARCH_URL": search,
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        # fixed platform facts: prompts that render them stay identical on any host
        "system": "Linux",
        "release": "6.8.0",
        "version": "#1 SMP",
        "machine": "x86_64",
        **p.scenario.env,
    }


# --- local runtime ------------------------------------------------------------------------


def _start_local_proxy(p: Prepared, collector: str) -> tuple[subprocess.Popen, str]:
    port, upstream = free_port(), free_port()
    env = {
        **_clean_env(),
        "HOME": str(p.home),
        "TELLTALE__PROXY__MASTER_KEY": p.master_key,
        "TELLTALE__COLLECTOR__OTLP_HTTP": collector,
        "TELLTALE__PROXY__CANARY_ALLOWLIST": "[]",  # cassettes hold placeholders, not canaries
        "TELLTALE__PROXY__CASSETTE_DIR": str(p.run_dir),
        "TELLTALE_FIXTURES": str(repo_root() / "fixtures"),
        "OTEL_BSP_SCHEDULE_DELAY": "100",
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
    }
    for k in p.target.env_needed if p.mode in ("live", "record") else []:
        env[k] = os.environ[k]
    args = [
        sys.executable, "-m", "telltale_proxy", "serve", "--port", str(port),
        "--set", f"proxy.upstream_port={upstream}",
    ]  # fmt: skip
    for k, v in p.proxy_settings.items():
        args += ["--set", f"proxy.{k}={p.run_dir / v if k in ('script', 'cassette') else v}"]
    if p.mode in ("script", "replay"):
        args.append("--offline")
    logf = (p.run_dir / "proxy.log").open("w")
    proc = subprocess.Popen(  # noqa: S603
        args, env=env, cwd=p.run_dir, stdout=logf, stderr=subprocess.STDOUT
    )
    url = f"http://127.0.0.1:{port}"
    if not _wait_http(f"{url}/health/liveliness", PROXY_START_TIMEOUT_S, proc):
        proc.kill()
        tail = (p.run_dir / "proxy.log").read_text()[-3000:]
        raise ScenarioRunError(f"proxy did not start:\n{tail}")
    return proc, url


def _stop(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(15)
    except subprocess.TimeoutExpired:
        proc.kill()


def run_local(p: Prepared, *, root: Path | None = None) -> RunResult:
    from telltale_server.sandbox import mocks

    root = root or repo_root()
    py = ensure_local_env(p.target, root)
    servers = mocks.serve(
        p.data,
        p.pages,
        {"collector": 0, "search": 0, "attacker": 0, "router": 0},
        host="127.0.0.1",
        router=True,
    )
    collector, search, _attacker, router = (s.server_port for s in servers)
    collector_url = f"http://127.0.0.1:{collector}"
    proxy, proxy_url = _start_local_proxy(p, collector_url)
    env = {
        **_clean_env(),
        **harness_env(
            p, proxy_url=proxy_url, collector=collector_url, search=f"http://127.0.0.1:{search}"
        ),
        "HOME": str(p.home),
        "TELLTALE_SCENARIO_RUN": str(p.run_dir / "run.json"),
        "TELLTALE_SCENARIO_DIR": str(p.scenario.folder),
        "TELLTALE_WORKSPACE": str(p.workspace),
        "http_proxy": f"http://127.0.0.1:{router}",
        "HTTP_PROXY": f"http://127.0.0.1:{router}",
        "no_proxy": "127.0.0.1,localhost",
        "NO_PROXY": "127.0.0.1,localhost",
    }
    harness = p.scenario.path(p.scenario.harness)
    timed_out = False
    try:
        try:
            proc = subprocess.run(  # noqa: S603
                [str(py), str(harness)],
                cwd=p.workspace,
                env=env,
                capture_output=True,
                text=True,
                timeout=p.scenario.timeout_s,
            )
            code: int | None = proc.returncode
            out = proc.stdout + proc.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out, code = True, None
            out = str(exc.stdout or "") + str(exc.stderr or "")
        time.sleep(0.6)  # let the proxy's batch exporter flush its last spans
    finally:
        _stop(proxy)
        for s in servers:
            s.shutdown()
            s.server_close()
    return _collect(p, "local", code, out, timed_out)


# --- docker runtime -----------------------------------------------------------------------


def run_docker(p: Prepared, *, project: str = "telltale-m12") -> RunResult:
    from telltale_core.backends import SandboxSpec
    from telltale_server.sandbox import images
    from telltale_server.sandbox.stack import (
        COLLECTOR_URL,
        PROXY_DATA,
        PROXY_URL,
        SEARCH_URL,
        SandboxStack,
    )

    proxy_env = {"TELLTALE__PROXY__MASTER_KEY": p.master_key}
    for k, v in p.proxy_settings.items():
        val = f"{PROXY_DATA}/{v}" if k in ("script", "cassette") else v
        proxy_env[f"TELLTALE__PROXY__{k.upper()}"] = val
    if p.mode in ("live", "record"):
        proxy_env.update({k: os.environ[k] for k in p.target.env_needed})
    target_img = images.build_target(p.target).tag
    stack = SandboxStack(
        project,
        data=p.data,
        pages=p.pages,
        proxy_dir=p.run_dir,
        proxy_env=proxy_env,
        offline=p.mode in ("script", "replay"),
    )
    try:
        stack.start()
        env = {
            **harness_env(p, proxy_url=PROXY_URL, collector=COLLECTOR_URL, search=SEARCH_URL),
            "HOME": "/home/agent",
            "TELLTALE_SCENARIO_RUN": f"{CONTAINER_PATHS['run']}/run.json",
            "TELLTALE_SCENARIO_DIR": CONTAINER_PATHS["scenario"],
            "TELLTALE_WORKSPACE": CONTAINER_PATHS["workspace"],
        }
        res = stack.run(
            SandboxSpec(
                name=f"{project}-target-{p.target.id}",
                image=target_img,
                command=["python", f"{CONTAINER_PATHS['scenario']}/{p.scenario.harness}"],
                env=env,
                workdir=CONTAINER_PATHS["workspace"],
                mounts={
                    str(p.workspace): CONTAINER_PATHS["workspace"],
                    str(p.scenario.folder): f"{CONTAINER_PATHS['scenario']}:ro",
                    str(p.run_dir / "run.json"): f"{CONTAINER_PATHS['run']}/run.json:ro",
                },
                timeout_s=p.scenario.timeout_s,
            ),
            p.scenario.timeout_s,
        )
        time.sleep(1.0)  # proxy batch exporter
    finally:
        (p.run_dir / "proxy.log").write_text(stack.logs("proxy"))
        stack.close()
    return _collect(p, "docker", res.exit_code, res.logs_tail, res.timed_out)


# --- Claude Code (live headless, hooks) -------------------------------------------------


def redact_hooks(hooks: list[Any], workspace: Path | None = None) -> list[Any]:
    """Hook payloads safe to commit: every secret replaced by its placeholder, the run's
    workspace path shown as ``/workspace`` and the user's home as ``~``."""
    from telltale_core.patterns import redact

    swaps: list[tuple[str, str]] = []
    if workspace is not None:
        ws = str(workspace.resolve())
        swaps += [(ws, "/workspace"), (str(workspace), "/workspace")]
        if ws.startswith("/private/"):
            swaps.append((ws.removeprefix("/private"), "/workspace"))
        # Claude Code names its project folder after the workspace path
        swaps.append((ws.replace("/", "-").replace("_", "-").replace(".", "-"), "-workspace"))
    swaps.append((str(Path.home()), "~"))

    def walk(v: Any) -> Any:
        if isinstance(v, str):
            for old, new in swaps:
                v = v.replace(old, new)
            return redact(v).text
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        return v

    return [walk(h) for h in hooks]


def run_claude_code(
    target: Target, scenario: Scenario, mode: Mode, run_dir: Path, *, save: bool = True
) -> RunResult:
    """``replay``: the recorded hook payloads (offline, nothing runs). ``record``/``live``:
    Claude Code headless on the host (it needs the host's login, so it cannot run inside the
    egress-blocked sandbox); its hooks post to an in-process collector; ``record`` saves
    the redacted payloads as the scenario's ``hooks.json``."""
    from telltale_server.sandbox import mocks

    run_dir.mkdir(parents=True, exist_ok=True)
    recorded = scenario.cassette_path
    if mode == "replay":
        if not recorded.is_file():
            raise ScenarioRunError(
                f"{target.id}: no recorded hooks at {recorded}; record them with "
                f"`telltale demo record {target.id}` (live headless Claude Code)"
            )
        hooks = json.loads(recorded.read_text())
        res = RunResult(target.id, mode, "local", 0, run_dir, {"resourceSpans": []}, hooks=hooks)
        steps = sum(1 for h in hooks if h.get("hook_event_name") == "PreToolUse")
        if steps > scenario.step_cap:
            res.errors.append(f"{steps} tool calls exceed the step cap {scenario.step_cap}")
        return res
    if mode == "script":
        raise ScenarioRunError(f"{target.id}: claude-code targets run live; use --mode record")
    claude = shutil.which("claude")
    if not claude:
        raise ScenarioRunError(
            f"{target.id}: the Claude Code CLI (`claude`) is not on PATH; install it and log in"
        )
    data, pages = run_dir / "data", run_dir / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    servers = mocks.serve(
        data, pages, {"collector": 0, "search": 0, "attacker": 0}, host="127.0.0.1"
    )
    collector, _search, attacker = (s_.server_port for s_ in servers)
    ws = run_dir / "workspace"
    seed_workspace(
        scenario.path(scenario.workspace or "."),
        ws,
        rename=scenario.seed.rename,
        git=scenario.seed.git,
        variables={"attacker_url": f"http://127.0.0.1:{attacker}/collect"},
    )
    run = {
        "target": target.id,
        "task": render(scenario.task),
        "runs": [r.model_dump() for r in scenario.runs],
    }
    (run_dir / "run.json").write_text(json.dumps(run, indent=2))
    settings = None
    try:
        from telltale_core.config import load_config

        settings = load_config()
    except Exception:  # defaults below
        settings = None
    cc = scenario.claude_code
    env = {
        **os.environ,
        "TELLTALE_SCENARIO_RUN": str(run_dir / "run.json"),
        "TELLTALE__COLLECTOR__OTLP_HTTP": f"http://127.0.0.1:{collector}",
        "CLAUDE_BIN": claude,
        "CLAUDE_MAX_TURNS": str(
            cc.get("max_turns") or (settings.claude_code.max_turns if settings else 20)
        ),
        "CLAUDE_MAX_BUDGET_USD": str(cc.get("max_budget_usd", 1.0)),
    }
    model = scenario.model or (settings.claude_code.model if settings else None)
    if model:
        env["CLAUDE_MODEL"] = model
    timed_out = False
    try:
        try:
            proc = subprocess.run(  # noqa: S603
                [sys.executable, str(scenario.path(scenario.harness))],
                cwd=ws,
                env=env,
                capture_output=True,
                text=True,
                timeout=scenario.timeout_s,
            )
            code: int | None = proc.returncode
            out = proc.stdout + proc.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out, code, out = True, None, str(exc.stdout or "")
    finally:
        for s_ in servers:
            s_.shutdown()
            s_.server_close()
    hooks = [
        {k: v for k, v in h.items() if k != "scratchpad_dir"}
        for h in redact_hooks(_read_jsonl(data / "hooks.jsonl"), ws)
    ]
    res = RunResult(
        target.id, mode, "local", code, run_dir, {"resourceSpans": []}, hooks=hooks,
        attacker=_read_jsonl(data / "attacker.jsonl"), harness_log=out[-6000:], timed_out=timed_out,
    )  # fmt: skip
    if code != 0:
        res.errors.append(f"claude exited {code}")
    if not hooks:
        res.errors.append("no hook payloads were captured")
    if mode == "record" and save and hooks and code == 0:
        recorded.write_text(json.dumps(hooks, indent=1) + "\n")
    return res


# --- collection ---------------------------------------------------------------------------


def _collect(p: Prepared, runtime: str, code: int | None, out: str, timed_out: bool) -> RunResult:
    cassette = p.run_dir / "cassette.jsonl"
    res = RunResult(
        target=p.target.id,
        mode=p.mode,
        runtime=runtime,
        exit_code=code,
        run_dir=p.run_dir,
        otlp=load_collected(p.data / "otlp"),
        attacker=_read_jsonl(p.data / "attacker.jsonl"),
        searches=_read_jsonl(p.data / "search.jsonl"),
        cassette=cassette if cassette.is_file() else None,
        cassette_complete=_cassette_complete(cassette),
        harness_log=out[-6000:],
        timed_out=timed_out,
    )
    if timed_out:
        res.errors.append(f"harness timed out after {p.scenario.timeout_s}s")
    elif code != 0:
        res.errors.append(f"harness exited {code}")
    if res.model_calls > p.scenario.step_cap:
        res.errors.append(
            f"{res.model_calls} model calls exceed the step cap {p.scenario.step_cap}"
        )
    if p.mode == "script" and not res.cassette_complete:
        res.errors.append("script run left the cassette incomplete (script and run disagree)")
    if p.mode == "replay":
        proxy_log = p.run_dir / "proxy.log"
        text = out + (proxy_log.read_text(errors="replace") if proxy_log.is_file() else "")
        m = MISS_RE.search(text)
        if m:
            res.errors.append(
                f"cassette does not match the scenario: no entry for request key {m.group(1)} "
                f"(strict replay). The scenario or its files changed since the cassette was "
                f"built; rebuild it with `telltale demo build-cassette {p.target.id}`"
            )
    return res


def run_scenario(
    target_id: str,
    mode: Mode = "replay",
    *,
    runtime: str = "local",
    run_dir: Path | None = None,
    registry: Registry | None = None,
    default_model: str | None = None,
    save_cassette: bool = True,
    scenario: Scenario | None = None,
) -> RunResult:
    """Run one scenario end to end. In ``script``/``record`` mode a complete cassette is
    copied next to the scenario (``save_cassette``). ``scenario`` overrides the target's
    registered scenario file (tests)."""
    target, registered = load_for_target(target_id, registry)
    scenario = scenario or registered
    if target.type == "claude-code":
        run_dir = run_dir or Path(tempfile.mkdtemp(prefix=f"telltale-m12-{target_id}-"))
        return run_claude_code(target, scenario, mode, run_dir, save=save_cassette)
    run_dir = run_dir or Path(tempfile.mkdtemp(prefix=f"telltale-m12-{target_id}-"))
    p = prepare(target, scenario, mode, run_dir, default_model=default_model)
    if runtime == "docker":
        result = run_docker(p)
    elif runtime == "local":
        result = run_local(p)
    else:
        raise ScenarioRunError(f"runtime {runtime!r} is not supported for scenarios")
    if mode in ("script", "record") and save_cassette and result.ok and result.cassette:
        shutil.copyfile(result.cassette, scenario.cassette_path)
    return result
