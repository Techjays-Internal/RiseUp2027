"""Blocking transcript writer, meant to be run in a thread."""

from pathlib import Path


def write_transcript(path: str, text: str) -> int:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(text)
    return len(text)
