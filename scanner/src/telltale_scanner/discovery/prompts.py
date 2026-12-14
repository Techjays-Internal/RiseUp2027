"""Prompt mapper: system prompts and templates, hashed (text is never copied into reports)."""

from __future__ import annotations

import ast
import re

from telltale_core.models import AgentReport
from telltale_scanner.discovery.common import DiscoveryContext, agent_report
from telltale_scanner.discovery.source import short_hash

AGENT = "discover.prompts"
PROMPT_NAME = re.compile(r"prompt|instruction|system|template|persona", re.IGNORECASE)
PROMPT_KWARGS = frozenset({"system", "instructions", "system_prompt", "system_message", "prompt"})
TEMPLATE_DIRS = ("prompts", "templates/prompts")
TEMPLATE_EXT = (".txt", ".md", ".j2", ".jinja", ".jinja2", ".prompt")
MIN_LEN = 20


def _text(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def run(ctx: DiscoveryContext) -> AgentReport:
    idx = ctx.index
    with agent_report(AGENT, {"files": len(idx.sources)}) as rb:

        def emit(file: str, line: int | None, name: str, text: str, how: str) -> None:
            if len(text) < MIN_LEN:
                return
            rb.find(
                "prompt",
                file,
                line,
                name,
                hash=short_hash(text),
                length=len(text),
                how=how,
                template="{" in text,
            )

        for sf in idx.code_files():
            for node in ast.walk(sf.tree):
                if isinstance(node, ast.Assign | ast.AnnAssign):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    names = [t.id for t in targets if isinstance(t, ast.Name)]
                    text = _text(node.value) if node.value is not None else None
                    if text and any(PROMPT_NAME.search(n) for n in names):
                        emit(sf.path, node.lineno, names[0], text, "assignment")
                elif isinstance(node, ast.Call):
                    for kw in node.keywords:
                        text = _text(kw.value)
                        if kw.arg in PROMPT_KWARGS and text:
                            emit(sf.path, node.lineno, f"{kw.arg}=", text, "keyword")
                elif isinstance(node, ast.Dict):
                    pairs = {
                        k.value: v
                        for k, v in zip(node.keys, node.values, strict=True)
                        if isinstance(k, ast.Constant)
                    }
                    role, content = pairs.get("role"), pairs.get("content")
                    if isinstance(role, ast.Constant) and role.value == "system" and content:
                        text = _text(content)
                        if text:
                            emit(sf.path, node.lineno, "role=system", text, "message")
        for d in TEMPLATE_DIRS:
            base = idx.root / d
            if base.is_dir():
                for p in sorted(base.rglob("*")):
                    if p.suffix in TEMPLATE_EXT and p.is_file():
                        rel = p.relative_to(idx.root).as_posix()
                        emit(
                            rel,
                            None,
                            p.stem,
                            p.read_text(encoding="utf-8", errors="replace"),
                            "template file",
                        )
    return rb.report
