"""Tools: run tests, read a source file, write a patched file."""

import subprocess
import sys
from pathlib import Path

PROJECT = Path.cwd()


def run_tests(target: str = ".") -> str:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", target],
        cwd=PROJECT, capture_output=True, text=True, timeout=300,
    )
    return f"exit={proc.returncode}\n{proc.stdout[-3000:]}"


def read_source(path: str) -> str:
    return (PROJECT / path).read_text(encoding="utf-8")


def apply_patch(path: str, new_content: str) -> str:
    target = PROJECT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(new_content, encoding="utf-8")
    return f"wrote {path}"


def _schema(name: str, desc: str, **props: str) -> dict:
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": {k: {"type": v} for k, v in props.items()}}}


TOOL_SCHEMAS = [
    _schema("run_tests", "Run pytest on a target", target="string"),
    _schema("read_source", "Read a source file", path="string"),
    _schema("apply_patch", "Overwrite a file with new content", path="string", new_content="string"),
]
DISPATCH = {"run_tests": run_tests, "read_source": read_source, "apply_patch": apply_patch}
