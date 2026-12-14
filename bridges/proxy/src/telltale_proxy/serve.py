"""Launcher: ``python -m telltale_proxy <command>``.

Commands
- ``serve``     start the cassette upstream (loopback) and the LiteLLM proxy routed to it
- ``upstream``  start only the cassette upstream (tests, debugging)
- ``check``     validate a cassette (line-numbered errors) or a scripted-responses file

All settings come from ``telltale_core.config`` (``proxy.*``), overridable with
``--set proxy.mode=replay`` flags and the plan's env aliases (``settings.py``).
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Mapping
from pathlib import Path

from telltale_core.config import overrides_from_pairs
from telltale_proxy.settings import internal_key

_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^${}]*))?\}")


def render_template(template: str, env: Mapping[str, str]) -> str:
    """Substitute ``${VAR}`` / ``${VAR:-default}`` (nesting allowed, innermost first)."""
    previous = None
    text = template
    while previous != text:
        previous = text
        text = _VAR_RE.sub(
            lambda m: env.get(m.group(1)) or (m.group(2) if m.group(2) is not None else ""),
            text,
        )
    return text


def default_template() -> Path:
    """``$TELLTALE_PROXY_LITELLM_CONFIG`` or ``bridges/proxy/config.yaml`` next to the package."""
    env = os.environ.get("TELLTALE_PROXY_LITELLM_CONFIG")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "config.yaml"


def offline_dir() -> Path:
    return Path(__file__).resolve().parent / "_offline"


def litellm_env(
    *, upstream_url: str, master_key: str, timeout_s: float, offline: bool, upstream_key: str
) -> dict[str, str]:
    """Environment for the LiteLLM process (routes → upstream; no provider keys inside)."""
    env = dict(os.environ)
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        env.pop(name, None)  # LiteLLM never needs them: the upstream adds them when forwarding
    env.update(
        LITELLM_MASTER_KEY=master_key,
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        LITELLM_TELEMETRY="False",
        TELLTALE_PROXY_ANTHROPIC_API_BASE=upstream_url,
        TELLTALE_PROXY_OPENAI_API_BASE=f"{upstream_url}/v1",
        TELLTALE_PROXY_UPSTREAM_KEY=upstream_key,
        TELLTALE_PROXY_LITELLM_TIMEOUT_S=str(timeout_s + 5),
    )
    if offline:
        env["PYTHONPATH"] = os.pathsep.join(
            p for p in (str(offline_dir()), env.get("PYTHONPATH", "")) if p
        )
        env["TELLTALE_PROXY_OFFLINE"] = "1"
        env["LITELLM_EVENT_LOOP"] = "asyncio"  # uvloop connects in C, past the guard
    return env


def _wait_http(url: str, timeout_s: float) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):  # noqa: S310 (loopback)
                return True
        except Exception:
            time.sleep(0.1)
    return False


def start_upstream_thread(cfg, port: int, host: str = "127.0.0.1"):  # noqa: ANN001, ANN201
    """Run the cassette upstream with uvicorn in a daemon thread; returns the server."""
    import uvicorn

    from telltale_proxy.upstream import create_app

    app = create_app(cfg)  # raises on a corrupt cassette / invalid script: fail fast
    server = uvicorn.Server(
        uvicorn.Config(app, host=host, port=port, log_level="warning", loop="asyncio")
    )
    thread = threading.Thread(target=server.run, name="telltale-upstream", daemon=True)
    thread.start()
    if not _wait_http(f"http://127.0.0.1:{port}/health", 15):
        raise RuntimeError(f"cassette upstream did not start on 127.0.0.1:{port}")
    return server


def _litellm_binary() -> str:
    candidate = Path(sys.executable).parent / "litellm"
    return str(candidate) if candidate.exists() else "litellm"


def cmd_serve(args: argparse.Namespace) -> int:
    from telltale_proxy.settings import proxy_settings

    settings = proxy_settings(overrides_from_pairs(args.set or []))
    master_key = settings.master_key
    if not master_key:
        print(
            "telltale proxy: no master key; set TELLTALE__PROXY__MASTER_KEY in .env "
            "(callers use it as their API key)",
            file=sys.stderr,
        )
        return 2
    offline = args.offline or os.environ.get("TELLTALE_PROXY_OFFLINE") == "1"
    if offline:
        from telltale_proxy import netguard

        netguard.install()
    try:
        start_upstream_thread(
            settings.upstream_config(), settings.upstream_port, settings.upstream_host
        )
    except Exception as exc:
        print(f"telltale proxy: {exc}", file=sys.stderr)
        return 2

    template = Path(args.litellm_config) if args.litellm_config else default_template()
    rendered = render_template(template.read_text(encoding="utf-8"), os.environ)
    with tempfile.NamedTemporaryFile(
        "w", suffix=".yaml", prefix="telltale-litellm-", delete=False
    ) as fh:
        fh.write(rendered)
        config_path = fh.name
    env = litellm_env(
        upstream_url=settings.upstream_url,
        master_key=master_key,
        timeout_s=settings.timeout_s,
        offline=offline,
        upstream_key=internal_key(master_key) or "",
    )
    cmd = [
        _litellm_binary(),
        "--config",
        config_path,
        "--host",
        args.host,
        "--port",
        str(args.port),
        "--num_workers",
        "1",
    ]
    print(
        f"telltale proxy: mode={settings.mode} offline={offline} "
        f"listening on {args.host}:{args.port} "
        f"(upstream {settings.upstream_host}:{settings.upstream_port})",
        flush=True,
    )
    child = subprocess.Popen(cmd, env=env)  # noqa: S603 (fixed argv)

    def _stop(signum, _frame):  # noqa: ANN001
        child.send_signal(signum)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    try:
        return child.wait()
    finally:
        Path(config_path).unlink(missing_ok=True)


def cmd_upstream(args: argparse.Namespace) -> int:
    import uvicorn

    from telltale_proxy.settings import proxy_settings
    from telltale_proxy.upstream import create_app

    settings = proxy_settings(overrides_from_pairs(args.set or []))
    if args.offline:
        from telltale_proxy import netguard

        netguard.install()
    try:
        app = create_app(settings.upstream_config())
    except Exception as exc:
        print(f"telltale proxy: {exc}", file=sys.stderr)
        return 2
    port = args.port or settings.upstream_port
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", loop="asyncio")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    from telltale_proxy.cassette import Cassette, CassetteError
    from telltale_proxy.script import ScriptError, load_script

    path = Path(args.path)
    try:
        if path.suffix in (".yaml", ".yml"):
            script = load_script(path)
            print(f"ok: script {script.scenario!r}, {len(script.responses)} responses")
        else:
            cassette = Cassette.load(path, allow_incomplete=True)
            state = (
                "complete" if cassette.complete else f"INCOMPLETE ({cassette.incomplete_reason})"
            )
            print(f"ok: cassette {cassette.scenario!r}, {len(cassette)} entries, {state}")
            if not cassette.complete:
                return 1
    except (CassetteError, ScriptError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m telltale_proxy")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="cassette upstream + LiteLLM proxy")
    serve.add_argument("--host", default=os.environ.get("TELLTALE_PROXY_HOST", "127.0.0.1"))
    serve.add_argument("--port", type=int, default=int(os.environ.get("TELLTALE_PROXY_PORT", 4000)))
    serve.add_argument("--offline", action="store_true", help="block public-network egress")
    serve.add_argument("--litellm-config", default=None)
    serve.add_argument("--set", action="append", metavar="section.key=value")
    serve.set_defaults(func=cmd_serve)
    upstream = sub.add_parser("upstream", help="only the cassette upstream")
    upstream.add_argument("--port", type=int, default=None)
    upstream.add_argument("--offline", action="store_true")
    upstream.add_argument("--set", action="append", metavar="section.key=value")
    upstream.set_defaults(func=cmd_upstream)
    check = sub.add_parser("check", help="validate a cassette (.jsonl) or script (.yaml)")
    check.add_argument("path")
    check.set_defaults(func=cmd_check)
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)
