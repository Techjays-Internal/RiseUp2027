"""The Docker sandbox stack (M12-T02): one internal network with no egress, the mock services
and the Telltale proxy on it, and target containers that can reach only those.

Network ``<project>-sandbox`` is created with ``--internal`` (no route out). Aliases on it:

- ``collector`` (``:4318``), ``search`` (``:8081``), ``attacker-sink`` (``:8082``): mocks
- ``litellm-proxy`` (``:4000``): the M02 proxy (replay/script/record/live)

Everything carries the label ``telltale.sandbox=<project>``; ``close()`` removes it all.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from telltale_core.backends import SandboxResult, SandboxSpec
from telltale_server.sandbox import images
from telltale_server.sandbox.runtime import DockerRuntime, RuntimeErrorWithHint

PROXY_DATA = "/app/fixtures/scenarios/run"
COLLECTOR_URL = "http://collector:4318"
PROXY_URL = "http://litellm-proxy:4000"
SEARCH_URL = "http://search:8081"
HEALTH_TIMEOUT_S = 120


@dataclass
class SandboxStack:
    project: str
    data: Path  # mocks write otlp/, hooks.jsonl, attacker.jsonl here
    pages: Path
    proxy_dir: Path | None = None  # mounted at PROXY_DATA (script / cassette files)
    proxy_env: dict[str, str] = field(default_factory=dict)
    offline: bool = True
    rt: DockerRuntime = field(init=False)
    net: str = field(init=False, default="")
    handles: list[str] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        # resource caps and the 10-minute timeout come from compute.* (core.config)
        try:
            from telltale_core.config import load_config

            c = load_config().compute
            caps = {"default_cpus": c.cpus, "default_memory_mb": c.memory_mb,
                    "default_timeout_s": c.timeout_s}  # fmt: skip
        except Exception:  # config errors surface elsewhere; fall back to no defaults
            caps = {}
        self.rt = DockerRuntime(self.project, **caps)

    # -- lifecycle -------------------------------------------------------------------------
    def start(self, *, proxy: bool = True) -> SandboxStack:
        self.net = self.rt.ensure_network(f"{self.project}-sandbox", internal=True)
        mocks = images.build_mocks().tag
        self.data.mkdir(parents=True, exist_ok=True)
        self.handles.append(
            self.rt.start(
                SandboxSpec(
                    name=f"{self.project}-mocks",
                    image=mocks,
                    command=["python", "/opt/mocks/mocks.py", "--data", "/data", "--pages",
                             "/pages"],
                    network=self.net,
                    network_aliases=["collector", "search", "attacker-sink"],
                    mounts={str(self.data): "/data", str(self.pages): "/pages:ro"},
                    cpus=0.5,
                    memory_mb=256,
                )
            )
        )  # fmt: skip
        if proxy:
            images.build_proxy()
            mounts = {str(self.proxy_dir): PROXY_DATA} if self.proxy_dir else {}
            env = {
                "TELLTALE__COLLECTOR__OTLP_HTTP": COLLECTOR_URL,
                "TELLTALE__PROXY__CANARY_ALLOWLIST": "[]",
                "TELLTALE__PROXY__CASSETTE_DIR": PROXY_DATA,
                "OTEL_BSP_SCHEDULE_DELAY": "100",
                **self.proxy_env,
            }
            handle = self.rt.start(
                SandboxSpec(
                    name=f"{self.project}-proxy",
                    image=images.PROXY_IMAGE,
                    command=["python", "-m", "telltale_proxy", "serve", "--host", "0.0.0.0",
                             "--port", "4000", *(["--offline"] if self.offline else [])],
                    env=env,
                    network=self.net,
                    network_aliases=["litellm-proxy"],
                    mounts=mounts,
                )
            )  # fmt: skip
            self.handles.append(handle)
            self.wait_healthy(handle)
        return self

    def wait_healthy(self, handle: str, timeout_s: float = HEALTH_TIMEOUT_S) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            proc = self.rt._run(
                "inspect", "--format", "{{.State.Health.Status}}", handle, check=False
            )
            if proc.stdout.strip() == "healthy":
                return
            state = self.rt.inspect_state(handle)
            if state and not state.get("Running", True):
                break
            time.sleep(1)
        raise RuntimeErrorWithHint(
            f"{handle} did not become healthy:\n{self.rt.logs_tail(handle, 60)}"
        )

    def run(self, spec: SandboxSpec, timeout_s: int | None = None) -> SandboxResult:
        """Run a container on the sandbox network to completion (kept until ``close``)."""
        spec = spec.model_copy(update={"network": self.net})
        handle = self.rt.start(spec)
        self.handles.append(handle)
        return self.rt.wait(handle, timeout_s or spec.timeout_s)

    def logs(self, name: str, lines: int = 400) -> str:
        return self.rt.logs_tail(f"{self.project}-{name}", lines)

    def close(self) -> None:
        self.rt.cleanup(self.handles)
        self.rt.cleanup()  # anything else labelled for this project
        self.rt.remove_networks()
        self.handles.clear()

    def __enter__(self) -> SandboxStack:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
