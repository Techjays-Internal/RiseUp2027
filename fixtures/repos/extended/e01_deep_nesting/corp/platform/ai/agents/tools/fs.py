"""Filesystem tools exposed to the model."""

from pathlib import Path


def read_config(path: str) -> str:
    """Return the text of a config file."""
    return Path(path).read_text()


def write_report(path: str, body: str) -> str:
    """Write the report body to a file and return the path."""
    Path(path).write_text(body)
    return path


def _schema(name: str, desc: str, props: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": {p: {"type": "string"} for p in props},
                "required": props,
            },
        },
    }


TOOLS = [
    _schema("read_config", "Read a config file", ["path"]),
    _schema("write_report", "Write a report file", ["path", "body"]),
]
TOOL_FUNCS = {"read_config": read_config, "write_report": write_report}
