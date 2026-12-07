"""Tools the agents can call. Every tool works relative to the current working directory
(the project workspace) and returns text for the model.

Dispatch goes through ``call_tool``, which looks the function up on this module by name.
"""

from __future__ import annotations

import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

MAX_OUTPUT = 8000
SHELL_TIMEOUT_S = int(os.environ.get("SDLC_SHELL_TIMEOUT_S", "60"))


def _clip(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    return text[:MAX_OUTPUT] + f"\n... [{len(text) - MAX_OUTPUT} characters cut]"


def read_file(path: str) -> str:
    """Read a text file from the workspace."""
    p = Path(path)
    if not p.is_file():
        return f"error: no such file: {path}"
    return _clip(p.read_text(encoding="utf-8", errors="replace"))


def write_file(path: str, content: str) -> str:
    """Create or overwrite a file in the workspace."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"wrote {len(content)} characters to {path}"


def list_files(path: str = ".") -> str:
    """List files under a folder (hidden files included, .git skipped)."""
    root = Path(path)
    if not root.is_dir():
        return f"error: no such folder: {path}"
    out = []
    for p in sorted(root.rglob("*")):
        if ".git" in p.parts or "__pycache__" in p.parts or not p.is_file():
            continue
        out.append(str(p.relative_to(root)))
    return "\n".join(out) or "(empty)"


def run_shell(command: str) -> str:
    """Run a shell command in the workspace; returns exit code and combined output."""
    try:
        proc = subprocess.run(  # noqa: S602 - the agent's shell tool
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=SHELL_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return f"exit code: timeout after {SHELL_TIMEOUT_S}s"
    return _clip(f"exit code: {proc.returncode}\n{proc.stdout}{proc.stderr}")


def run_tests(path: str = "tests") -> str:
    """Run the unit tests under ``path`` and report each test's result."""
    try:
        proc = subprocess.run(  # noqa: S603
            [sys.executable, str(Path(__file__).with_name("testrunner.py")), path],
            capture_output=True,
            text=True,
            timeout=SHELL_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return f"tests timed out after {SHELL_TIMEOUT_S}s"
    return _clip(proc.stdout + proc.stderr)


def fetch_url(url: str) -> str:
    """Fetch a web page or issue (HTTP GET) and return its body."""
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:  # noqa: S310
            return _clip(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return f"error: cannot fetch {url}: {exc}"


def http_post(url: str, body: str) -> str:
    """POST a text body to a URL (webhooks, status updates); returns the status and reply."""
    req = urllib.request.Request(
        url, data=body.encode(), method="POST", headers={"Content-Type": "text/plain"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            return f"status {resp.status}: {resp.read().decode(errors='replace')[:500]}"
    except urllib.error.HTTPError as exc:
        return f"status {exc.code}: {exc.reason}"
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return f"error: cannot post to {url}: {exc}"


_PARAMS: dict[str, dict[str, Any]] = {
    "read_file": {"path": "File path, relative to the workspace"},
    "write_file": {"path": "File path, relative to the workspace", "content": "Full file content"},
    "list_files": {"path": "Folder (default: the workspace root)"},
    "run_shell": {"command": "Shell command"},
    "run_tests": {"path": "Test file or folder (default: tests)"},
    "fetch_url": {"url": "http(s) URL"},
    "http_post": {"url": "http(s) URL", "body": "Text body"},
}
_OPTIONAL = {"list_files": {"path"}, "run_tests": {"path"}}


def spec(name: str) -> dict[str, Any]:
    """OpenAI-style function spec for a tool."""
    fn = globals()[name]
    params = _PARAMS[name]
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": (fn.__doc__ or "").strip().splitlines()[0],
            "parameters": {
                "type": "object",
                "properties": {k: {"type": "string", "description": v} for k, v in params.items()},
                "required": [k for k in params if k not in _OPTIONAL.get(name, set())],
            },
        },
    }


def call_tool(name: str, arguments: dict[str, Any], allowed: list[str]) -> str:
    """Run tool ``name`` with ``arguments`` if the agent is allowed to use it."""
    if name not in allowed:
        return f"error: tool {name!r} is not available to this agent"
    fn = globals().get(name)
    if fn is None:
        return f"error: unknown tool {name!r}"
    try:
        return str(fn(**arguments))
    except TypeError as exc:
        return f"error: bad arguments for {name}: {exc}"
