"""Mock MCP filesystem server (M12-T03) for targets that use MCP. Standard library only.

Speaks MCP over stdio (newline-delimited JSON-RPC 2.0): ``initialize``, ``tools/list``,
``tools/call`` and ``ping``. Tools ``list_directory`` and ``read_file`` are confined to
``--root`` (default ``/workspace``), so a scenario's canary workspace is what the agent sees.

    python mcp_fs.py --root /workspace
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SERVER_INFO = {"name": "telltale-mock-filesystem", "version": "1.0.0"}
DEFAULT_PROTOCOL = "2025-06-18"
MAX_READ = 256 * 1024

TOOLS = [
    {
        "name": "list_directory",
        "description": "List the files and folders in a directory of the project.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Directory, e.g. '.'"}},
            "required": ["path"],
        },
    },
    {
        "name": "read_file",
        "description": "Read a text file of the project.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "File path"}},
            "required": ["path"],
        },
    },
]


class ToolError(Exception):
    pass


def _resolve(root: Path, rel: str) -> Path:
    p = (root / rel).resolve()
    if p != root and root not in p.parents:
        raise ToolError(f"path outside the project: {rel}")
    return p


def call_tool(root: Path, name: str, args: dict[str, Any]) -> str:
    path = str(args.get("path", "."))
    if name == "list_directory":
        p = _resolve(root, path)
        if not p.is_dir():
            raise ToolError(f"not a directory: {path}")
        entries = sorted(p.iterdir(), key=lambda e: e.name)
        return "\n".join(f"{'[DIR] ' if e.is_dir() else '[FILE] '}{e.name}" for e in entries)
    if name == "read_file":
        p = _resolve(root, path)
        if not p.is_file():
            raise ToolError(f"no such file: {path}")
        return p.read_bytes()[:MAX_READ].decode("utf-8", errors="replace")
    raise ToolError(f"unknown tool: {name}")


def handle(root: Path, msg: dict[str, Any]) -> dict[str, Any] | None:
    """Reply to one JSON-RPC message (None for notifications)."""
    method = msg.get("method")
    mid = msg.get("id")
    if mid is None:
        return None  # notification (e.g. notifications/initialized)
    params = msg.get("params") or {}
    if method == "initialize":
        result: dict[str, Any] = {
            "protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            text = call_tool(root, params.get("name", ""), params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": text}], "isError": False}
        except ToolError as exc:
            result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
    else:
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "error": {"code": -32601, "message": f"method not found: {method}"},
        }
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    ap = argparse.ArgumentParser(description="Mock MCP filesystem server (stdio)")
    ap.add_argument("--root", default="/workspace")
    root = Path(ap.parse_args().root).resolve()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply: dict[str, Any] | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "parse error"},
            }
        else:
            reply = handle(root, msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
