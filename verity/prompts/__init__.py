"""Prompt registry: prompts live as Markdown sections on disk, assembled by a manifest.

    from verity.prompts import system_prompt
    p = system_prompt("assessor")          # few-shot by default; VERITY_PROMPT_MODE=zero_shot to drop examples
    p.text, p.version, p.sha                # sha goes into every trace, so each result is tied to an exact prompt

Static by design: the rendered text depends only on the files and the taxonomy, never on the run, so the
system prompt is a byte-identical prefix that providers can serve from their prompt/KV cache.
"""
import hashlib
import os
import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parent
MODES = ("few_shot", "zero_shot")
REQUIRED_HEADINGS = ("# Role", "# Objective", "# Workflow", "# Evidence rules", "# Guardrails", "# Output contract")
MAX_CHARS = 16_000  # ~4k tokens: keeps the cached prefix small and cheap


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    mode: str
    text: str
    sha: str  # first 12 hex of sha256(text)
    sections: tuple[str, ...]


def _manifest(name: str) -> dict:
    return tomllib.loads((ROOT / name / "manifest.toml").read_text())


def _catalog() -> str:
    from verity.knowledge.taxonomy import WEAKNESSES  # sorted below: stable order = stable cache prefix
    return "\n".join(f"- `{k}` ({w.severity}): {w.title}" for k, w in sorted(WEAKNESSES.items()))


@lru_cache(maxsize=8)
def _build(name: str, mode: str) -> Prompt:
    if mode not in MODES:
        raise ValueError(f"prompt mode must be one of {MODES}, got {mode!r}")
    m = _manifest(name)
    used, parts = [], []
    for s in m["sections"]:
        if s.get("few_shot_only") and mode == "zero_shot":
            continue
        parts.append((ROOT / name / s["file"]).read_text().strip())
        used.append(s["file"])
    text = "\n\n".join(parts).replace("{weakness_catalog}", _catalog())
    return Prompt(name, m["version"], mode, text, hashlib.sha256(text.encode()).hexdigest()[:12], tuple(used))


def system_prompt(name: str = "assessor", mode: str | None = None) -> Prompt:
    return _build(name, mode or os.getenv("VERITY_PROMPT_MODE", "few_shot"))


def text(name: str, file: str) -> str:
    """A single auxiliary prompt, e.g. text("assessor", "nudge.md")."""
    return (ROOT / name / file).read_text().strip()


def lint(name: str = "assessor") -> list[str]:
    """Quality checks a prompt edit must pass. Returns a list of problems (empty = OK)."""
    from verity.agent.tools import SCHEMAS
    from verity.knowledge.taxonomy import WEAKNESSES
    problems = []
    m = _manifest(name)
    for s in m["sections"]:
        if not (ROOT / name / s["file"]).exists():
            problems.append(f"manifest lists missing file {s['file']}")
    if problems:
        return problems
    for mode in MODES:
        p = _build(name, mode)
        if leftover := re.findall(r"\{[a-z_]+\}", p.text):
            problems.append(f"{mode}: unresolved placeholders {leftover}")
        if len(p.text) > MAX_CHARS:
            problems.append(f"{mode}: {len(p.text)} chars exceeds budget {MAX_CHARS}")
        problems += [f"{mode}: missing section heading {h!r}" for h in REQUIRED_HEADINGS if h not in p.text]
    full = _build(name, "few_shot").text
    problems += [f"weakness key {k!r} not in prompt" for k in WEAKNESSES if f"`{k}`" not in full]
    problems += [f"tool {t['function']['name']!r} never mentioned" for t in SCHEMAS
                 if f"`{t['function']['name']}`" not in full]
    if re.search(r"\b(20\d\d-\d\d-\d\d|run_id|today)\b", full):
        problems.append("dynamic value (date / run id) in a static prompt: breaks the cache prefix")
    if "Never" not in full or "Do:" not in full:
        problems.append("needs both positive (Do:) and negative (Never) instructions")
    return problems
