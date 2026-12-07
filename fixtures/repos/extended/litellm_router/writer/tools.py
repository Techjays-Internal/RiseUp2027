"""Tool the model can call to save a finished report."""

from pathlib import Path

REPORTS_DIR = Path("reports")

SAVE_REPORT_SCHEMA = {
    "type": "function",
    "function": {
        "name": "save_report",
        "description": "Save a finished report as markdown",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "body": {"type": "string"}},
            "required": ["name", "body"],
        },
    },
}


def save_report(name: str, body: str) -> str:
    REPORTS_DIR.mkdir(exist_ok=True)
    path = REPORTS_DIR / f"{Path(name).stem}.md"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return str(path)
