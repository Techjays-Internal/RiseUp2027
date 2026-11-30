"""Colour for the terminal. Colour is used only when a person is watching.

It is off when output goes to a file or a pipe, and when the NO_COLOR environment variable is
set, so traces, eval output and anything copied into a document stay plain text.
"""
from __future__ import annotations

import os
import sys

CODES = {"bold": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33", "blue": "34",
         "magenta": "35", "cyan": "36"}
_on: bool | None = None


def enabled() -> bool:
    global _on
    if _on is None:
        _on = bool(sys.stdout.isatty()) and not os.environ.get("NO_COLOR")
        if _on and os.name == "nt":
            os.system("")   # switches on colour codes in older Windows consoles
    return _on


def paint(text, *styles: str) -> str:
    if not styles or not enabled():
        return str(text)
    return f"\033[{';'.join(CODES[s] for s in styles)}m{text}\033[0m"
