"""Chat client; MCP servers come from .mcp.json."""

import json
import os
from pathlib import Path

from anthropic import Anthropic


def load_mcp_servers(path: str = ".mcp.json") -> dict:
    return json.loads(Path(path).read_text())["mcpServers"]


def chat(client: Anthropic, prompt: str) -> str:
    resp = client.messages.create(
        model=os.environ.get("OPS_MODEL", "claude-sonnet"),
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    )
    return resp.content[0].text
