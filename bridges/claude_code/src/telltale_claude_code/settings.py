"""Install / uninstall Telltale capture in Claude Code settings (M11-T02, scopes M11-T06).

- Hooks for ``SessionStart``, ``UserPromptSubmit``, ``PreToolUse``, ``PostToolUse`` and
  ``Stop`` are merged into the settings file; existing hooks are kept. Telltale's entries are
  recognised by their command (``telltale-hook``) or, for HTTP hooks, their ``/ingest/hook``
  URL, so a second install replaces them instead of duplicating them.
- Hook commands use the absolute path of ``telltale-hook`` resolved at install time.
- OTel env (``CLAUDE_CODE_ENABLE_TELEMETRY`` and the OTLP exporter) is written to the
  settings ``env`` block for the ``user`` and ``managed`` scopes. Claude Code ignores OTel
  exporter variables in project/local settings (verified in the monitoring docs), so for the
  ``project`` scope the env goes into the launch environment instead (``run_headless`` sets
  it; ``telltale claude-code env`` prints it).
- The first install backs up the original file (``<file>.telltale-backup``, or a marker when
  there was no file). ``uninstall`` removes only Telltale's entries; when what remains equals
  the original, the backup is restored byte for byte (or the file removed if there was none).
- Invalid JSON in an existing file: refuse, report the parse error, change nothing.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

Scope = Literal["project", "user", "managed"]
Transport = Literal["command", "http"]

HOOK_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop")
TOOL_EVENTS = frozenset({"PreToolUse", "PostToolUse"})
HOOK_MARKER = "telltale-hook"
HTTP_MARKER = "/ingest/hook"
HOOK_TIMEOUT_S = 5  # Claude Code's own cap per hook; the hook itself returns in ~0.2 s
HTTP_HOOK_TIMEOUT_S = 2
LOCK_KEY = "allowManagedHooksOnly"
BACKUP_SUFFIX = ".telltale-backup"
ABSENT_SUFFIX = ".telltale-absent"
STATE_SUFFIX = ".telltale-state.json"

MANAGED_DEFAULTS = {
    "darwin": "/Library/Application Support/ClaudeCode/managed-settings.json",
    "linux": "/etc/claude-code/managed-settings.json",
    "win32": r"C:\Program Files\ClaudeCode\managed-settings.json",
}


class InstallError(Exception):
    """Install refused or failed; nothing was changed. The message says why and what to do."""


@dataclass
class InstallOptions:
    scope: Scope = "project"
    project: Path = field(default_factory=Path.cwd)
    url: str = "http://127.0.0.1:8080"
    spool_dir: str = "~/.telltale/claude-code"
    timeout_ms: int = 150
    transport: Transport = "command"
    otel_endpoint: str | None = "http://localhost:4318"
    lock: bool = False
    hook_exe: str | None = None  # default: resolved absolute path of telltale-hook
    managed_path: str | None = None  # default: OS location


@dataclass
class InstallReport:
    path: Path
    events: list[str]
    env: dict[str, str]
    backup: Path | None
    locked: bool = False
    changed: bool = True


# --- paths ---------------------------------------------------------------------------------


def managed_settings_default(platform: str | None = None) -> str:
    plat = platform or sys.platform
    key = "linux" if plat.startswith("linux") else plat
    return MANAGED_DEFAULTS.get(key, MANAGED_DEFAULTS["linux"])


def user_settings_path() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / "settings.json"


def settings_path(opts: InstallOptions) -> Path:
    if opts.scope == "project":
        return Path(opts.project).resolve() / ".claude" / "settings.json"
    if opts.scope == "user":
        return user_settings_path()
    if opts.scope == "managed":
        return Path(opts.managed_path or managed_settings_default())
    raise InstallError(f"unknown scope {opts.scope!r} (use project, user or managed)")


def resolve_hook_exe() -> str:
    """Absolute path of ``telltale-hook`` (next to this interpreter, else on PATH)."""
    sibling = Path(sys.executable).parent / (
        "telltale-hook.exe" if os.name == "nt" else HOOK_MARKER
    )
    if sibling.exists():
        return str(sibling.absolute())
    found = shutil.which(HOOK_MARKER)
    if found:
        return str(Path(found).absolute())
    raise InstallError(
        "telltale-hook not found next to this Python or on PATH; "
        "install Telltale with `uv sync` (it provides the telltale-hook console script)"
    )


# --- hook entries --------------------------------------------------------------------------


def otel_env(endpoint: str | None) -> dict[str, str]:
    """Claude Code OTel export settings (monitoring docs); empty when no endpoint."""
    if not endpoint:
        return {}
    return {
        "CLAUDE_CODE_ENABLE_TELEMETRY": "1",
        "OTEL_METRICS_EXPORTER": "otlp",
        "OTEL_LOGS_EXPORTER": "otlp",
        "OTEL_EXPORTER_OTLP_PROTOCOL": "http/json",
        "OTEL_EXPORTER_OTLP_ENDPOINT": endpoint.rstrip("/"),
        "OTEL_METRICS_INCLUDE_SESSION_ID": "true",
        "OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE": "cumulative",
        "OTEL_LOGS_EXPORT_INTERVAL": "1000",
        "OTEL_METRIC_EXPORT_INTERVAL": "10000",
    }


def hook_command(event: str, exe: str, opts: InstallOptions) -> str:
    parts = [exe, event, "--url", opts.url, "--spool-dir", opts.spool_dir]
    parts += ["--timeout-ms", str(opts.timeout_ms)]
    return " ".join(shlex.quote(p) for p in parts)


def telltale_hooks(opts: InstallOptions, exe: str | None = None) -> dict[str, list[dict]]:
    """The ``hooks`` map Telltale installs (one matcher group per event)."""
    out: dict[str, list[dict]] = {}
    for event in HOOK_EVENTS:
        if opts.transport == "http":
            handler: dict[str, Any] = {
                "type": "http",
                "url": opts.url.rstrip("/") + HTTP_MARKER,
                "timeout": HTTP_HOOK_TIMEOUT_S,
            }
        else:
            handler = {
                "type": "command",
                "command": hook_command(event, exe or opts.hook_exe or resolve_hook_exe(), opts),
                "timeout": HOOK_TIMEOUT_S,
            }
        group: dict[str, Any] = {"hooks": [handler]}
        if event in TOOL_EVENTS:
            group = {"matcher": "*", **group}
        out[event] = [group]
    return out


def is_telltale_handler(handler: Any) -> bool:
    if not isinstance(handler, dict):
        return False
    if handler.get("type", "command") == "command":
        return HOOK_MARKER in str(handler.get("command", ""))
    if handler.get("type") == "http":
        return str(handler.get("url", "")).rstrip("/").endswith(HTTP_MARKER)
    return False


def strip_telltale(hooks: Any) -> dict[str, Any]:
    """Copy of a ``hooks`` map without Telltale handlers (empty groups/events dropped)."""
    if not isinstance(hooks, dict):
        return {}
    out: dict[str, Any] = {}
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            out[event] = groups
            continue
        kept = []
        for group in groups:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                handlers = [h for h in group["hooks"] if not is_telltale_handler(h)]
                if handlers:
                    kept.append({**group, "hooks": handlers})
                elif not group["hooks"]:
                    kept.append(group)  # an empty group that wasn't ours: leave it
            else:
                kept.append(group)
        if kept or not groups:  # keep an event that was already empty before Telltale
            out[event] = kept
    return out


def merge_settings(
    current: dict[str, Any], opts: InstallOptions, exe: str | None = None
) -> tuple[dict[str, Any], dict[str, str]]:
    """New settings with Telltale's hooks (and env/lock for user/managed). Pure."""
    merged = dict(current)
    hooks = strip_telltale(current.get("hooks", {}))
    for event, groups in telltale_hooks(opts, exe).items():
        hooks[event] = list(hooks.get(event, [])) + groups
    merged["hooks"] = hooks
    env_added: dict[str, str] = {}
    if opts.scope in ("user", "managed"):
        env = dict(current.get("env") or {})
        for k, v in otel_env(opts.otel_endpoint).items():
            if env.get(k) != v:
                env[k] = v
            env_added[k] = v
        if env:
            merged["env"] = env
    if opts.lock:
        if opts.scope != "managed":
            raise InstallError("--lock is only valid with --scope managed")
        merged[LOCK_KEY] = True
    return merged, env_added


# --- file io -------------------------------------------------------------------------------


def read_settings(path: Path) -> tuple[dict[str, Any] | None, bytes | None]:
    """(parsed settings, raw bytes); (None, None) when the file doesn't exist."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, None
    except PermissionError as exc:
        raise InstallError(_perm_message(path, exc)) from None
    if not raw.strip():
        return {}, raw
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InstallError(
            f"{path} is not valid JSON ({exc}); fix it first, nothing was changed"
        ) from None
    if not isinstance(data, dict):
        raise InstallError(f"{path} must hold a JSON object; nothing was changed")
    return data, raw


def _perm_message(path: Path, exc: OSError) -> str:
    return (
        f"cannot write {path}: {exc.strerror or exc}. Managed settings live in a system "
        "directory: run the install as an administrator (sudo) or deploy the file through "
        "your MDM; nothing was changed"
    )


def _dump(data: dict[str, Any]) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _atomic_write(path: Path, data: bytes) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
    except PermissionError as exc:
        raise InstallError(_perm_message(path, exc)) from None


def _sidecar(path: Path, suffix: str) -> Path:
    return path.with_name(path.name + suffix)


def _check_writable(path: Path) -> None:
    """Fail before touching anything when the target can't be written."""
    probe = path if path.exists() else path.parent
    while not probe.exists():
        probe = probe.parent
    if not os.access(probe, os.W_OK) or (path.exists() and not os.access(path.parent, os.W_OK)):
        raise InstallError(_perm_message(path, PermissionError(13, "Permission denied")))


# --- install / uninstall -------------------------------------------------------------------


def install(opts: InstallOptions) -> InstallReport:
    path = settings_path(opts)
    current, raw = read_settings(path)  # raises on invalid JSON before any change
    exe = None if opts.transport == "http" else (opts.hook_exe or resolve_hook_exe())
    merged, env_added = merge_settings(current or {}, opts, exe)
    _check_writable(path)
    backup = _sidecar(path, BACKUP_SUFFIX)
    absent = _sidecar(path, ABSENT_SUFFIX)
    state_path = _sidecar(path, STATE_SUFFIX)
    first = not backup.exists() and not absent.exists()
    if first:
        if raw is None:
            _atomic_write(absent, b"")
        else:
            _atomic_write(backup, raw)
    prev_state = _read_state(state_path)
    original = {} if raw is None else (current or {})
    if first:
        prev_state = {
            "env_original": {k: original.get("env", {}).get(k) for k in env_added},
            "lock_original": original.get(LOCK_KEY),
        }
    state = {
        **prev_state,
        "scope": opts.scope,
        "env": env_added,
        "locked": bool(opts.lock),
    }
    data = _dump(merged)
    changed = raw != data
    if changed:
        _atomic_write(path, data)
    _atomic_write(state_path, _dump(state))
    return InstallReport(
        path=path,
        events=list(HOOK_EVENTS),
        env=env_added,
        backup=backup if backup.exists() else None,
        locked=bool(opts.lock),
        changed=changed,
    )


def _read_state(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def unmerge_settings(current: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    """Settings without Telltale's hooks, env values and lock (as recorded at install)."""
    out = dict(current)
    hooks = strip_telltale(current.get("hooks", {}))
    if hooks:
        out["hooks"] = hooks
    else:
        out.pop("hooks", None)
    env = dict(current.get("env") or {})
    originals = state.get("env_original") or {}
    for k, v in (state.get("env") or {}).items():
        if env.get(k) == v:
            if originals.get(k) is None:
                env.pop(k, None)
            else:
                env[k] = originals[k]
    if env:
        out["env"] = env
    else:
        out.pop("env", None)
    if state.get("locked") and out.get(LOCK_KEY) is True:
        if state.get("lock_original") is None:
            out.pop(LOCK_KEY, None)
        else:
            out[LOCK_KEY] = state["lock_original"]
    return out


def _norm(data: Any) -> Any:
    """Settings with empty ``hooks``/``env`` blocks dropped (for "is this the original?")."""
    if not isinstance(data, dict):
        return data
    return {k: v for k, v in data.items() if not (k in ("hooks", "env") and v in ({}, None))}


def uninstall(opts: InstallOptions) -> InstallReport:
    path = settings_path(opts)
    current, raw = read_settings(path)
    backup = _sidecar(path, BACKUP_SUFFIX)
    absent = _sidecar(path, ABSENT_SUFFIX)
    state_path = _sidecar(path, STATE_SUFFIX)
    state = _read_state(state_path)
    if current is None:
        cleaned: dict[str, Any] | None = None
    else:
        cleaned = unmerge_settings(current, state)
    _check_writable(path)
    restored = False
    if backup.exists():
        original_raw = backup.read_bytes()
        try:
            original = json.loads(original_raw.decode("utf-8")) if original_raw.strip() else {}
        except ValueError:
            original = None
        if cleaned is not None and _norm(cleaned) == _norm(original):
            _atomic_write(path, original_raw)  # exact original bytes
            restored = True
    elif absent.exists() and cleaned is not None and _norm(cleaned) == {}:
        path.unlink()
        restored = True
    if not restored and cleaned is not None and raw != _dump(cleaned):
        _atomic_write(path, _dump(cleaned))
    if restored or cleaned is None:
        for f in (backup, absent, state_path):
            if f.exists():
                f.unlink()
    elif state_path.exists():
        state_path.unlink()
    return InstallReport(
        path=path, events=list(HOOK_EVENTS), env={}, backup=None, changed=True, locked=False
    )


def installed_events(path: Path) -> list[str]:
    """Events that have a Telltale handler in the settings file (for status/tests)."""
    data, _ = read_settings(path)
    hooks = (data or {}).get("hooks", {})
    found = []
    for event, groups in hooks.items() if isinstance(hooks, dict) else []:
        for group in groups if isinstance(groups, list) else []:
            if isinstance(group, dict) and any(
                is_telltale_handler(h) for h in group.get("hooks", []) or []
            ):
                found.append(event)
                break
    return found
