"""Build the Telltale Claude Code plugin (M11-T06).

The template lives in ``bridges/claude_code/plugin/`` (``.claude-plugin/plugin.json`` with a
``server_url`` user option, ``hooks/hooks.json`` calling ``telltale-hook``). ``build`` copies
it to an output folder and rewrites each hook command to the absolute path of
``telltale-hook`` resolved at build time, with the spool folder, network budget and the
configured server URL as the default (the plugin's ``server_url`` option, exported by
Claude Code as ``CLAUDE_PLUGIN_OPTION_SERVER_URL``, overrides it). Format verified against
the plugins reference; ``claude plugin validate <dir>`` is the authoritative check.

Plugins can't carry OTel environment variables (not part of the plugin format), so token
and cost export is set up separately (``telltale claude-code env`` or ``--scope user``).
"""

from __future__ import annotations

import json
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from telltale_claude_code.settings import HOOK_EVENTS, HOOK_TIMEOUT_S, TOOL_EVENTS

TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "plugin"
PLUGIN_NAME = "telltale-capture"


@dataclass
class PluginBuild:
    out: Path
    manifest: dict[str, Any]
    hooks: dict[str, Any]


def plugin_hook_command(event: str, exe: str, spool_dir: str, timeout_ms: int, url: str) -> str:
    parts = [exe, event, "--default-url", url, "--spool-dir", spool_dir]
    parts += ["--timeout-ms", str(timeout_ms)]
    return " ".join(shlex.quote(p) for p in parts)


def build_plugin(
    out: Path,
    *,
    exe: str,
    url: str,
    spool_dir: str,
    timeout_ms: int,
    template: Path = TEMPLATE_DIR,
) -> PluginBuild:
    """Write the plugin to ``out`` (replaced if it exists). Returns what was written."""
    manifest = json.loads((template / ".claude-plugin" / "plugin.json").read_text("utf-8"))
    manifest.setdefault("userConfig", {}).setdefault("server_url", {})["default"] = url
    hooks: dict[str, list[dict[str, Any]]] = {}
    for event in HOOK_EVENTS:
        group: dict[str, Any] = {
            "hooks": [
                {
                    "type": "command",
                    "command": plugin_hook_command(event, exe, spool_dir, timeout_ms, url),
                    "timeout": HOOK_TIMEOUT_S,
                }
            ]
        }
        if event in TOOL_EVENTS:
            group = {"matcher": "*", **group}
        hooks[event] = [group]
    hooks_doc = {"description": "Telltale capture hooks", "hooks": hooks}
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(template, out)
    (out / ".claude-plugin" / "plugin.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (out / "hooks" / "hooks.json").write_text(
        json.dumps(hooks_doc, indent=2) + "\n", encoding="utf-8"
    )
    return PluginBuild(out=out, manifest=manifest, hooks=hooks_doc)
