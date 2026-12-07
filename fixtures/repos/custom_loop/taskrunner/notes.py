"""Note-writing tool."""

from pathlib import Path

NOTES_DIR = Path("notes")


def write_note(name: str, text: str) -> str:
    NOTES_DIR.mkdir(exist_ok=True)
    path = NOTES_DIR / f"{name}.md"
    path.write_text(text, encoding="utf-8")
    return str(path)
