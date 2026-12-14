"""H03-T07: the harness docs: README links resolve and the diagram names every guard."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

# guard -> how it is named in the diagrams (README Mermaid, docs/harness PNG source)
GUARDS = {
    "retries": ["retry"],
    "schema validation + repair": ["schema"],
    "step cap": ["step cap"],
    "cost cap": ["cost cap"],
    "confirmation gate": ["confirm"],
    "loop guard": ["loop guard", "loop_detector"],
    "untrusted tool output / injection check": ["untrusted", "injection"],
    "self-telemetry": ["loop_detector", "token_counter", "prompt_injection"],
    "state": ["checkpoint"],
}


def _readme_check():
    spec = importlib.util.spec_from_file_location("readme_check", ROOT / "scripts/readme_check.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules["readme_check"] = mod  # its dataclasses look the module up
    spec.loader.exec_module(mod)
    return mod


def test_H03_T07_G1_readme_links_resolve_and_diagram_names_every_guard() -> None:
    assert _readme_check().static_check(ROOT / "README.md", ROOT) == []
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = re.search(r"^## Harness\n(.*?)(?=^## )", readme, re.M | re.S)
    assert section, "README has no Harness section"
    mermaid = re.search(r"```mermaid\n(.*?)```", section.group(1), re.S)
    assert mermaid
    png_src = (ROOT / "docs/harness/harness.html").read_text(encoding="utf-8")
    for guard, names in GUARDS.items():
        for text, where in ((mermaid.group(1), "README diagram"), (png_src, "harness.png")):
            assert any(n.lower() in text.lower() for n in names), f"{where} lacks {guard}"
    assert (ROOT / "docs/images/harness.png").stat().st_size > 10_000
    # the harness docs' relative links resolve
    for doc in ("README.md", "CONTEXT.md", "FAILURE_ANALYSIS.md"):
        text = (ROOT / "docs/harness" / doc).read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)#:]+)(?:#[^)]*)?\)", text):
            assert (ROOT / "docs/harness" / link).exists(), f"{doc}: broken link {link}"
