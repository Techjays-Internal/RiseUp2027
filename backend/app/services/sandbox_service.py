"""Run agent-written pandas code in a throwaway, locked-down Docker container.

Every call starts a fresh container from `settings.sandbox_image` with:
  no network, read-only root FS (+ small /tmp), non-root user, all capabilities
  dropped, no privilege escalation, memory/CPU/process limits, and a hard timeout.
The datasets are sent on stdin as CSV; nothing is mounted and nothing persists.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid

import pandas as pd
from pydantic import BaseModel

from app.core.config import settings

log = logging.getLogger(__name__)

MARKER = "\n__SANDBOX_RESULT__\n"
MAX_CODE_CHARS = 8000


class SandboxResult(BaseModel):
    ok: bool
    stdout: str = ""
    result: str | None = None
    error: str | None = None
    frame_csv: str | None = None  # the returned DataFrame (cleaning runs only)
    images: list[str] = []  # base64 PNGs of matplotlib figures left open by the code
    duration_s: float = 0.0


def _docker_args(name: str) -> list[str]:
    return [
        "docker", "run", "--rm", "-i",
        "--name", name,
        "--network", "none",
        "--read-only",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "--user", "10001:10001",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--memory", settings.sandbox_memory,
        "--memory-swap", settings.sandbox_memory,  # no swap beyond the memory limit
        "--cpus", settings.sandbox_cpus,
        "--pids-limit", "64",
        settings.sandbox_image,
    ]  # fmt: skip


async def _kill(name: str) -> None:
    proc = await asyncio.create_subprocess_exec(
        "docker", "kill", name, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )
    await proc.wait()


async def run_python(code: str, frames: dict[str, pd.DataFrame]) -> SandboxResult:
    """Analysis: run `code` with `dfs` = {name: DataFrame} and `df` = the first frame."""
    files = {}
    for name, df in frames.items():
        frame = df.copy()
        frame["date"] = frame["date"].dt.strftime("%Y-%m-%d")
        files[name] = frame.to_csv(index=False)
    return await _execute({"code": code, "files": files})


async def run_cleaning(code: str, raw_csv: str) -> SandboxResult:
    """Cleaning: `raw` = the upload with every cell as text; the code must assign a DataFrame `clean`,
    which comes back as CSV in `frame_csv`."""
    return await _execute({"code": code, "files": {"raw": raw_csv}, "raw": True, "return_frame": "clean"})


async def _execute(body: dict) -> SandboxResult:
    if not settings.sandbox_enabled:
        return SandboxResult(ok=False, error="The Python sandbox is disabled on this server.")
    if len(body["code"]) > MAX_CODE_CHARS:
        return SandboxResult(ok=False, error=f"Code is too long (max {MAX_CODE_CHARS} characters).")
    payload = json.dumps(body).encode()

    name = f"nextday-sandbox-{uuid.uuid4().hex[:12]}"
    loop = asyncio.get_running_loop()
    started = loop.time()
    try:
        proc = await asyncio.create_subprocess_exec(
            *_docker_args(name),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        return SandboxResult(ok=False, error="Docker is not available, so Python analysis can't run.")

    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(payload), timeout=settings.sandbox_timeout_s)
    except TimeoutError:
        await _kill(name)
        return SandboxResult(
            ok=False,
            error=f"Timed out after {settings.sandbox_timeout_s}s. Simplify the computation.",
            duration_s=round(loop.time() - started, 2),
        )
    duration = round(loop.time() - started, 2)

    text = stdout.decode(errors="replace")
    if MARKER not in text:
        err = stderr.decode(errors="replace").strip()
        if proc.returncode == 137:
            err = "The analysis ran out of memory. Work on fewer rows or aggregate first."
        elif "Unable to find image" in err or "No such image" in err:
            err = f"Sandbox image {settings.sandbox_image} is missing. Build it: docker compose --profile tools build sandbox"
        log.warning("Sandbox failed (exit %s): %s", proc.returncode, err[:300])
        return SandboxResult(ok=False, error=err[-1500:] or f"Sandbox exited with code {proc.returncode}.", duration_s=duration)

    data = json.loads(text.rsplit(MARKER, 1)[1])
    return SandboxResult(**data, duration_s=duration)


async def status() -> str:
    """ready | missing_image | no_docker | disabled - for the health endpoint."""
    if not settings.sandbox_enabled:
        return "disabled"
    try:
        proc = await asyncio.create_subprocess_exec(
            "docker", "image", "inspect", settings.sandbox_image,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )  # fmt: skip
        return "ready" if await proc.wait() == 0 else "missing_image"
    except FileNotFoundError:
        return "no_docker"
