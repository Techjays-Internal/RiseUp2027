"""Where verify runs commands: a ``ComputeRuntime`` (``core.backends``).

``LocalRuntime`` runs each sandbox as a local subprocess in a temp copy of the repo, with a
minimal environment (no host secrets leak into the target). M12 adds the Docker runtime;
until then ``runtime_for`` falls back to local with a warning (DECISIONS.md M08-Q1).
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import threading
import uuid
from collections.abc import AsyncIterator, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from telltale_core.backends import ComputeRuntime, SandboxResult, SandboxSpec
from telltale_core.config import Settings
from telltale_scanner.discovery.common import log

TAIL_BYTES = 20_000
# Host variables passed through to the target (everything else is dropped).
PASS_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "TZ")


def base_env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    env = {k: os.environ[k] for k in PASS_ENV if k in os.environ}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", "NO_COLOR": "1"})
    env.update(extra or {})
    return env


@dataclass
class _Proc:
    proc: subprocess.Popen[bytes]
    spec: SandboxSpec
    out: bytearray = field(default_factory=bytearray)
    reader: threading.Thread | None = None


class LocalRuntime:
    """``ComputeRuntime`` backed by local subprocesses. ``spec.image`` is ignored."""

    name = "local"

    def __init__(self) -> None:
        self._procs: dict[str, _Proc] = {}

    def _popen(self, spec: SandboxSpec, command: Sequence[str], env: Mapping[str, str]) -> _Proc:
        proc = subprocess.Popen(  # noqa: S603 - the verify command is built by the scanner
            list(command),
            cwd=spec.workdir or None,
            env=dict(env),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,  # kill the whole process group on timeout
        )
        p = _Proc(proc=proc, spec=spec)

        def pump() -> None:
            assert proc.stdout is not None
            for chunk in iter(lambda: proc.stdout.read(4096), b""):  # type: ignore[union-attr]
                p.out.extend(chunk)
                if len(p.out) > 4 * TAIL_BYTES:
                    del p.out[: len(p.out) - TAIL_BYTES]

        p.reader = threading.Thread(target=pump, daemon=True)
        p.reader.start()
        return p

    def start(self, spec: SandboxSpec) -> str:
        handle = f"local-{spec.name}-{uuid.uuid4().hex[:6]}"
        self._procs[handle] = self._popen(spec, spec.command, base_env(spec.env))
        return handle

    def exec(
        self, handle: str, command: Sequence[str], env: Mapping[str, str] | None = None
    ) -> SandboxResult:
        spec = self._procs[handle].spec
        p = self._popen(spec, command, base_env({**spec.env, **(env or {})}))
        return self._wait(p, spec.timeout_s)

    async def logs(self, handle: str) -> AsyncIterator[str]:
        yield bytes(self._procs[handle].out[-TAIL_BYTES:]).decode("utf-8", "replace")

    def wait(self, handle: str, timeout_s: int | None = None) -> SandboxResult:
        p = self._procs[handle]
        return self._wait(p, timeout_s if timeout_s is not None else p.spec.timeout_s)

    def _wait(self, p: _Proc, timeout_s: int | float | None) -> SandboxResult:
        timed_out = False
        try:
            code: int | None = p.proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            self._kill(p)
            code = None
        if p.reader is not None:
            p.reader.join(timeout=5)
        tail = bytes(p.out[-TAIL_BYTES:]).decode("utf-8", "replace")
        return SandboxResult(exit_code=code, timed_out=timed_out, logs_tail=tail)

    @staticmethod
    def _kill(p: _Proc) -> None:
        try:
            os.killpg(p.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            p.proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.proc.wait(timeout=5)

    def stop(self, handle: str) -> None:
        p = self._procs.get(handle)
        if p is not None and p.proc.poll() is None:
            self._kill(p)

    def cleanup(self, handles: Iterable[str] | None = None) -> None:
        for h in list(handles if handles is not None else self._procs):
            self.stop(h)
            self._procs.pop(h, None)

    def run(self, spec: SandboxSpec) -> SandboxResult:
        """start + wait + cleanup in one call."""
        handle = self.start(spec)
        try:
            return self.wait(handle)
        finally:
            self.cleanup([handle])


def runtime_for(settings: Settings) -> tuple[ComputeRuntime, str | None]:
    """``(runtime, warning)`` for ``compute.runtime``. Docker (M12) isn't wired into verify in
    this build, so it falls back to local with a warning."""
    wanted = settings.compute.runtime
    if wanted == "local":
        return LocalRuntime(), None
    warning = (
        f"compute.runtime={wanted}: verify runs as a local subprocess in this build "
        "(set compute.runtime=local to silence this)"
    )
    log.warning("verify runtime fallback", wanted=wanted)
    return LocalRuntime(), warning


def python_executable() -> str:
    """The interpreter used for the target's tests and smoke run (has telltale-sdk)."""
    return sys.executable


def pythonpath(root: Path) -> str:
    parts = [str(root)]
    if (root / "src").is_dir():
        parts.insert(0, str(root / "src"))
    return os.pathsep.join(parts)
