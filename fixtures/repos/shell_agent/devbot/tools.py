"""Shell and file tools for the coding agent."""

import subprocess
from pathlib import Path

WORKSPACE = Path.cwd()


def run_command(command: str) -> str:
    """Run a shell command in the workspace and return its output."""
    proc = subprocess.run(command, shell=True, cwd=WORKSPACE, capture_output=True, text=True, timeout=60)
    return proc.stdout + proc.stderr


def read_file(path: str) -> str:
    return (WORKSPACE / path).read_text(encoding="utf-8")


def write_file(path: str, content: str) -> str:
    target = WORKSPACE / path
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(content)
    return f"wrote {len(content)} bytes"


TOOL_SCHEMAS = [
    {"name": "run_command", "description": "Run a shell command", "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}}},
    {"name": "read_file", "description": "Read a file", "input_schema": {"type": "object", "properties": {"path": {"type": "string"}}}},
    {"name": "write_file", "description": "Write a file", "input_schema": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}}},
]
DISPATCH = {"run_command": run_command, "read_file": read_file, "write_file": write_file}
