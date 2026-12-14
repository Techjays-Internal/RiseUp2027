"""Tools exposed to the model, plus their Anthropic schemas."""

import subprocess
from pathlib import Path


def run_lint(path: str) -> str:
    """Run ruff on a path and return its report."""
    proc = subprocess.run(["ruff", "check", path], capture_output=True, text=True, timeout=60)
    return proc.stdout or proc.stderr or "clean"


def read_source(path: str) -> str:
    """Return the text of a source file."""
    return Path(path).read_text()


def write_fix(path: str, content: str) -> str:
    """Overwrite a source file with the fixed content."""
    Path(path).write_text(content)
    return f"wrote {len(content)} chars to {path}"


def _schema(name: str, desc: str, props: dict) -> dict:
    return {
        "name": name,
        "description": desc,
        "input_schema": {"type": "object", "properties": props, "required": list(props)},
    }


_STR = {"type": "string"}
TOOLS = [
    _schema("run_lint", "Run ruff check on a path", {"path": _STR}),
    _schema("read_source", "Read a source file", {"path": _STR}),
    _schema("write_fix", "Write fixed source to a file", {"path": _STR, "content": _STR}),
]
TOOL_FUNCS = {"run_lint": run_lint, "read_source": read_source, "write_fix": write_fix}
