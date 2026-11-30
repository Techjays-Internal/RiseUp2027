"""System prompts, loaded from prompts/*.txt (one file per agent, plus shared blocks).

Layout follows the prompt-caching rule "stable first, volatile last":
    tools (fixed order) -> system prompt (_shared.txt + the agent's own blocks + slots) -> chat messages
{{shared}} pulls in prompts/_shared.txt. {name} slots are filled once at startup, never per turn.
Lines starting with // are notes for people and are stripped.
"""

from pathlib import Path

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"


def _read(name: str) -> str:
    lines = (PROMPT_DIR / f"{name}.txt").read_text().splitlines()
    return "\n".join(line for line in lines if not line.startswith("//")).strip()


def load(name: str, **slots: str) -> str:
    text = _read(name).replace("{{shared}}", _read("_shared"))
    for key, value in slots.items():
        text = text.replace("{" + key + "}", value)
    return text
