"""Write node helpers: branch commit, local scan state and the scan report hand-off.

- The verified patch is committed atomically on ``telltale/instrument-<scan_id>``
  (``git_ops.commit_files``): the user's branch, index and working tree are never touched.
- ``.telltale/`` in the scanned folder holds local state: ``scans/<id>.json`` (every scan
  report), ``state.json`` (``last_scanned_sha`` for diff scans) and ``history.jsonl``
  (endpoint ID history). It is listed in ``.git/info/exclude`` so it never shows up as a
  change.
- The report goes to the server (``POST /api/scans/import``, M09) when it is running;
  otherwise the CLI says how to import the file later.
"""

from __future__ import annotations

import json
import os
import tempfile
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telltale_core.config import Settings
from telltale_core.models import ScanReport
from telltale_scanner.discovery.snapshot import RepoRef
from telltale_scanner.patch import git_ops

STATE_FILE = "state.json"
HISTORY_FILE = "history.jsonl"


def telltale_dir(repo_path: Path) -> Path:
    return repo_path / git_ops.TELLTALE_DIR


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def exclude_local_dir(ref: RepoRef) -> None:
    """Add ``.telltale/`` to ``.git/info/exclude`` (local only, never committed)."""
    try:
        git_dir = Path(git_ops._git(ref.toplevel, "rev-parse", "--git-dir").strip())  # noqa: SLF001
    except git_ops.GitError:
        return
    if not git_dir.is_absolute():
        git_dir = ref.toplevel / git_dir
    exclude = git_dir / "info" / "exclude"
    pattern = (
        f"/{ref.prefix}/{git_ops.TELLTALE_DIR}/" if ref.prefix else f"/{git_ops.TELLTALE_DIR}/"
    )
    text = exclude.read_text(encoding="utf-8") if exclude.is_file() else ""
    if pattern not in text.splitlines():
        exclude.parent.mkdir(parents=True, exist_ok=True)
        sep = "" if not text or text.endswith("\n") else "\n"
        exclude.write_text(f"{text}{sep}{pattern}\n", encoding="utf-8")


def read_state(repo_path: Path) -> dict[str, Any] | None:
    path = telltale_dir(repo_path) / STATE_FILE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def write_state(repo_path: Path, **values: Any) -> dict[str, Any]:
    state = read_state(repo_path) or {}
    state.update(values)
    state["updated_at"] = datetime.now(UTC).isoformat()
    _atomic_write(telltale_dir(repo_path) / STATE_FILE, json.dumps(state, indent=1))
    return state


def append_history(repo_path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path = telltale_dir(repo_path) / HISTORY_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")


def read_history(repo_path: Path) -> list[dict[str, Any]]:
    path = telltale_dir(repo_path) / HISTORY_FILE
    if not path.is_file():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def scans_recorded(repo_path: Path) -> int:
    d = telltale_dir(repo_path) / "scans"
    return len(list(d.glob("*.json"))) if d.is_dir() else 0


def write_report_file(repo_path: Path, report: ScanReport) -> Path:
    path = telltale_dir(repo_path) / "scans" / f"{report.scan_id}.json"
    _atomic_write(path, report.model_dump_json(indent=1))
    return path


def server_url(settings: Settings) -> str:
    return f"http://{settings.server.host}:{settings.server.port}"


def post_report(settings: Settings, report: ScanReport, timeout_s: float = 3.0) -> str | None:
    """POST the report to ``/api/scans/import``; ``None`` on success, else why it wasn't sent."""
    base = server_url(settings)
    try:
        with urllib.request.urlopen(f"{base}/api/health", timeout=timeout_s) as resp:  # noqa: S310
            if resp.status != 200:
                return f"server at {base} is not healthy (HTTP {resp.status})"
    except (urllib.error.URLError, OSError, ValueError):
        return f"server not running at {base}"
    req = urllib.request.Request(  # noqa: S310 - configured local server URL
        f"{base}/api/scans/import",
        data=report.model_dump_json().encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s * 3) as resp:  # noqa: S310
            if resp.status not in (200, 201):
                return f"import failed (HTTP {resp.status})"
    except urllib.error.HTTPError as exc:
        return f"import failed (HTTP {exc.code})"
    except (urllib.error.URLError, OSError) as exc:
        return f"import failed ({exc})"
    return None


def import_hint(settings: Settings, path: Path) -> str:
    return (
        f"to import it later: telltale server running, then "
        f"curl -X POST -H 'Content-Type: application/json' --data @{path} "
        f"{server_url(settings)}/api/scans/import"
    )


def commit_message(n_endpoints: int, scan_id: str) -> str:
    return f"telltale: instrument {n_endpoints} endpoints (scan {scan_id})"
