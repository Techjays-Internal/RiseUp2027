"""Run semgrep OSS on a snapshot with Telltale's local rules (M07-Q4).

Always ``--metrics=off``, ``--disable-version-check`` and local rule files only, so nothing
about the scanned repo leaves the machine. If semgrep is missing or fails, the scan goes on
with tree-sitter alone and the error is reported.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

RULES_DIR = Path(__file__).parent / "rules"


def semgrep_binary() -> str | None:
    """semgrep next to the running interpreter (the pinned workspace install), else PATH."""
    local = Path(sys.executable).parent / "semgrep"
    if local.is_file():
        return str(local)
    return shutil.which("semgrep")


def run(
    root: Path, files: list[str], *, timeout_s: float = 120.0
) -> tuple[list[dict[str, Any]], str | None]:
    """Return ``(results, error)``; each result has ``path`` (repo-relative), ``line``,
    ``rule`` and ``metadata``."""
    if not files:
        return [], None
    binary = semgrep_binary()
    if binary is None:
        return [], "semgrep not installed; tree-sitter rules only"
    cmd = [
        binary,
        "scan",
        "--metrics=off",
        "--disable-version-check",
        "--json",
        "--quiet",
        "--no-git-ignore",
        "--config",
        str(RULES_DIR),
        *files,
    ]
    env = {**os.environ, "SEMGREP_SEND_METRICS": "off", "SEMGREP_ENABLE_VERSION_CHECK": "0"}
    try:
        proc = subprocess.run(
            cmd, cwd=root, capture_output=True, text=True, timeout=timeout_s, env=env, check=False
        )
    except subprocess.TimeoutExpired:
        return [], f"semgrep timed out after {timeout_s:.0f}s"
    except OSError as exc:
        return [], f"semgrep could not run: {exc}"
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return [], f"semgrep returned unreadable output (exit {proc.returncode})"
    out = []
    for r in data.get("results", []):
        cid = r.get("check_id", "")
        # semgrep prefixes rule IDs with the config path (varies by install and cwd);
        # our rule IDs live under the rules/ folder, so keep what follows ".rules.".
        if ".rules." in cid:
            cid = cid.rsplit(".rules.", 1)[1]
        elif "telltale." in cid:
            cid = cid[cid.rfind("telltale.") :]
        out.append(
            {
                "path": Path(r["path"]).as_posix().removeprefix("./"),
                "line": int(r["start"]["line"]),
                "rule": cid,
                "metadata": (r.get("extra") or {}).get("metadata") or {},
            }
        )
    errors = [e.get("message", "") for e in data.get("errors", []) if e.get("level") == "error"]
    return out, ("; ".join(errors)[:300] or None)
