"""Compute runtimes for sandboxes (M12-T02): ``DockerRuntime`` (default), ``LocalRuntime``
(dev only, no sandboxing) and a ``KubernetesRuntime`` stub. Chosen by ``compute.runtime``.

``DockerRuntime`` drives the ``docker`` CLI (no extra Python dependency). Every container it
starts carries the label ``telltale.sandbox=<project>`` so ``cleanup()`` can remove them all.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import subprocess
import time
from collections.abc import AsyncIterator, Iterable, Mapping, Sequence
from pathlib import Path

import structlog

from telltale_core.backends import ComputeRuntime, SandboxResult, SandboxSpec
from telltale_core.config import Settings

log = structlog.get_logger(__name__)

LABEL = "telltale.sandbox"
TAIL_LINES = 200
OOM_EXIT = 137


class RuntimeErrorWithHint(RuntimeError):
    """A runtime call failed; the message is user-facing."""


def _docker_bin() -> str:
    found = shutil.which("docker")
    if not found:
        raise RuntimeErrorWithHint("docker CLI not found on PATH (compute.runtime: docker)")
    return found


class DockerRuntime:
    """``ComputeRuntime`` on the local Docker engine."""

    def __init__(
        self,
        project: str = "telltale",
        *,
        default_cpus: float | None = None,
        default_memory_mb: int | None = None,
        default_timeout_s: int | None = None,
    ) -> None:
        self.project = project
        self.default_cpus = default_cpus
        self.default_memory_mb = default_memory_mb
        self.default_timeout_s = default_timeout_s
        self._specs: dict[str, SandboxSpec] = {}
        self._started: dict[str, float] = {}
        self.docker = _docker_bin()

    # -- helpers ---------------------------------------------------------------------------
    def _run(
        self, *args: str, timeout: float | None = 120, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        try:
            proc = subprocess.run(  # noqa: S603
                [self.docker, *args], capture_output=True, text=True, timeout=timeout
            )
        except subprocess.TimeoutExpired:
            raise RuntimeErrorWithHint(f"docker {args[0]} timed out after {timeout}s") from None
        if check and proc.returncode != 0:
            raise RuntimeErrorWithHint(
                f"docker {' '.join(args[:2])} failed: {(proc.stderr or proc.stdout).strip()}"
            )
        return proc

    def _container_name(self, spec: SandboxSpec) -> str:
        return spec.name if spec.name.startswith(self.project) else f"{self.project}-{spec.name}"

    def run_args(self, spec: SandboxSpec) -> list[str]:
        """``docker run`` arguments for a spec (exposed for tests and diagnostics)."""
        name = self._container_name(spec)
        args = ["run", "-d", "--name", name, "--label", f"{LABEL}={self.project}"]
        for k, v in spec.labels.items():
            args += ["--label", f"{k}={v}"]
        if spec.network:
            args += ["--network", spec.network]
            for alias in spec.network_aliases:
                args += ["--network-alias", alias]
        cpus = spec.cpus or self.default_cpus
        if cpus:
            args += ["--cpus", str(cpus)]
        mem = spec.memory_mb or self.default_memory_mb
        if mem:
            # swap = memory: the cap is real (no silent swapping past it)
            args += ["--memory", f"{mem}m", "--memory-swap", f"{mem}m"]
        args += ["--pids-limit", "512", "--security-opt", "no-new-privileges"]
        for k, v in spec.env.items():
            args += ["-e", f"{k}={v}"]
        for host, ctr in spec.mounts.items():
            mode = ""
            if ctr.endswith(":ro"):
                ctr, mode = ctr[:-3], ":ro"
            args += ["-v", f"{Path(host).resolve()}:{ctr}{mode}"]
        for cport, hport in spec.ports.items():
            args += ["-p", f"127.0.0.1:{hport or ''}:{cport}"]
        if spec.workdir:
            args += ["-w", spec.workdir]
        if spec.user:
            args += ["--user", spec.user]
        args += [spec.image, *spec.command]
        return args

    # -- ComputeRuntime --------------------------------------------------------------------
    def start(self, spec: SandboxSpec) -> str:
        name = self._container_name(spec)
        self._run("rm", "-f", name, check=False)
        self._run(*self.run_args(spec))
        for net in spec.extra_networks:
            self._run("network", "connect", net, name)
        self._specs[name] = spec
        self._started[name] = time.monotonic()
        log.info("sandbox.started", name=name, image=spec.image, network=spec.network)
        return name

    def exec(
        self, handle: str, command: Sequence[str], env: Mapping[str, str] | None = None
    ) -> SandboxResult:
        args = ["exec"]
        for k, v in (env or {}).items():
            args += ["-e", f"{k}={v}"]
        spec = self._specs.get(handle)
        timeout = (spec.timeout_s if spec else None) or self.default_timeout_s or 600
        try:
            proc = subprocess.run(  # noqa: S603
                [self.docker, *args, handle, *command],
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            out = exc.stdout or ""
            out = out.decode(errors="replace") if isinstance(out, bytes) else out
            return SandboxResult(exit_code=None, timed_out=True, logs_tail=_tail(out))
        return SandboxResult(exit_code=proc.returncode, logs_tail=_tail(proc.stdout + proc.stderr))

    async def logs(self, handle: str) -> AsyncIterator[str]:
        proc = await asyncio.create_subprocess_exec(
            self.docker,
            "logs",
            "-f",
            handle,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        assert proc.stdout is not None
        try:
            async for line in proc.stdout:
                yield line.decode(errors="replace").rstrip("\n")
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()

    def wait(self, handle: str, timeout_s: int | None = None) -> SandboxResult:
        spec = self._specs.get(handle)
        timeout = timeout_s or (spec.timeout_s if spec else None) or self.default_timeout_s or 600
        elapsed = time.monotonic() - self._started.get(handle, time.monotonic())
        remaining = max(1.0, timeout - elapsed)
        timed_out = False
        try:
            self._run("wait", handle, timeout=remaining)
        except RuntimeErrorWithHint as exc:
            if "timed out" not in str(exc):
                raise
            timed_out = True
            self._run("kill", handle, check=False)
            self._run("wait", handle, timeout=30, check=False)
        state = self.inspect_state(handle)
        exit_code = state.get("ExitCode")
        oom = bool(state.get("OOMKilled")) or (exit_code == OOM_EXIT and not timed_out)
        result = SandboxResult(
            exit_code=None if timed_out else exit_code,
            timed_out=timed_out,
            oom_killed=oom,
            logs_tail=self.logs_tail(handle),
        )
        log.info("sandbox.finished", name=handle, exit_code=exit_code, timed_out=timed_out, oom=oom)
        return result

    def stop(self, handle: str) -> None:
        self._run("stop", "-t", "2", handle, check=False)

    def cleanup(self, handles: Iterable[str] | None = None) -> None:
        if handles is None:
            proc = self._run("ps", "-aq", "--filter", f"label={LABEL}={self.project}", check=False)
            ids = proc.stdout.split()
        else:
            ids = list(handles)
        if ids:
            self._run("rm", "-f", *ids, check=False)
        for h in ids:
            self._specs.pop(h, None)
            self._started.pop(h, None)

    # -- extras ----------------------------------------------------------------------------
    def inspect_state(self, handle: str) -> dict:
        proc = self._run("inspect", "--format", "{{json .State}}", handle, check=False)
        try:
            return json.loads(proc.stdout or "{}")
        except json.JSONDecodeError:
            return {}

    def logs_tail(self, handle: str, lines: int = TAIL_LINES) -> str:
        proc = self._run("logs", "--tail", str(lines), handle, check=False)
        return proc.stdout + proc.stderr

    def run(self, spec: SandboxSpec, timeout_s: int | None = None) -> SandboxResult:
        """Start, wait, return the result (the container is kept for inspection)."""
        handle = self.start(spec)
        return self.wait(handle, timeout_s)

    def port(self, handle: str, container_port: int) -> int:
        """Host port a container port is published on."""
        out = self._run("port", handle, f"{container_port}/tcp").stdout.strip().splitlines()
        return int(out[0].rsplit(":", 1)[1])

    def ensure_network(self, name: str, *, internal: bool) -> str:
        proc = self._run("network", "inspect", name, check=False)
        if proc.returncode == 0:
            return name
        args = ["network", "create", "--label", f"{LABEL}={self.project}"]
        if internal:
            args.append("--internal")
        self._run(*args, name)
        return name

    def remove_networks(self) -> None:
        proc = self._run(
            "network", "ls", "-q", "--filter", f"label={LABEL}={self.project}", check=False
        )
        for net in proc.stdout.split():
            self._run("network", "rm", net, check=False)


class LocalRuntime:
    """Runs sandboxes as plain host processes. Dev only: **no isolation, no egress block**.

    ``mounts`` are not applied; ``workdir`` is a host path. Resource caps are not enforced
    except the timeout.
    """

    def __init__(self, default_timeout_s: int | None = None) -> None:
        self.default_timeout_s = default_timeout_s
        self._procs: dict[str, subprocess.Popen[str]] = {}
        self._specs: dict[str, SandboxSpec] = {}
        self._logs: dict[str, Path] = {}

    def start(self, spec: SandboxSpec) -> str:
        logf = Path(os.environ.get("TMPDIR", "/tmp")) / f"telltale-local-{spec.name}.log"
        env = {**os.environ, **spec.env}
        proc = subprocess.Popen(  # noqa: S603
            spec.command,
            cwd=spec.workdir or None,
            env=env,
            stdout=logf.open("w"),
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        self._procs[spec.name] = proc
        self._specs[spec.name] = spec
        self._logs[spec.name] = logf
        return spec.name

    def exec(
        self, handle: str, command: Sequence[str], env: Mapping[str, str] | None = None
    ) -> SandboxResult:
        spec = self._specs.get(handle)
        try:
            proc = subprocess.run(  # noqa: S603
                list(command),
                cwd=(spec.workdir if spec else None) or None,
                env={**os.environ, **(spec.env if spec else {}), **(env or {})},
                capture_output=True,
                text=True,
                timeout=(spec.timeout_s if spec else None) or self.default_timeout_s or 600,
            )
        except subprocess.TimeoutExpired:
            return SandboxResult(exit_code=None, timed_out=True)
        return SandboxResult(exit_code=proc.returncode, logs_tail=_tail(proc.stdout + proc.stderr))

    async def logs(self, handle: str) -> AsyncIterator[str]:
        for line in self._logs[handle].read_text(errors="replace").splitlines():
            yield line

    def wait(self, handle: str, timeout_s: int | None = None) -> SandboxResult:
        proc = self._procs[handle]
        spec = self._specs[handle]
        timeout = timeout_s or spec.timeout_s or self.default_timeout_s or 600
        try:
            code = proc.wait(timeout)
            timed_out = False
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            code, timed_out = None, True
        tail = _tail(self._logs[handle].read_text(errors="replace"))
        return SandboxResult(exit_code=code, timed_out=timed_out, logs_tail=tail)

    def stop(self, handle: str) -> None:
        proc = self._procs.get(handle)
        if proc and proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)

    def cleanup(self, handles: Iterable[str] | None = None) -> None:
        for h in list(handles if handles is not None else self._procs):
            self.stop(h)
            self._procs.pop(h, None)
            self._specs.pop(h, None)


class KubernetesRuntime:
    """Stub: rejected at config load (``compute.runtime`` implemented: docker, local)."""

    def __init__(self, *_: object, **__: object) -> None:
        raise NotImplementedError("compute.runtime=kubernetes is not implemented in this build")


def _tail(text: str, lines: int = TAIL_LINES) -> str:
    return "\n".join(text.splitlines()[-lines:])


def get_runtime(settings: Settings, project: str = "telltale") -> ComputeRuntime:
    """The runtime ``compute.runtime`` names, with the configured caps as defaults."""
    c = settings.compute
    if c.runtime == "docker":
        return DockerRuntime(
            project,
            default_cpus=c.cpus,
            default_memory_mb=c.memory_mb,
            default_timeout_s=c.timeout_s,
        )
    if c.runtime == "local":
        return LocalRuntime(default_timeout_s=c.timeout_s)
    return KubernetesRuntime()
