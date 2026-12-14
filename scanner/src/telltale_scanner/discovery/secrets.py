"""Secret surface scanner: ``.env`` files, hardcoded keys and permission configs.

Uses ``core.patterns`` (patterns plus entropy). Python string literals are checked after
compile-time joining (``"sk" "-proj-..."`` is one constant to Python, so it is one key to us)
and after folding ``"a" + "b"`` concatenations. Reports carry type and hash, never values.
"""

from __future__ import annotations

import ast
import json

from telltale_core.models import AgentReport
from telltale_core.patterns import find_secrets
from telltale_scanner.discovery.common import DiscoveryContext, agent_report

AGENT = "discover.secrets"
TEXT_EXT = (".json", ".yaml", ".yml", ".toml", ".cfg", ".ini", ".txt", ".md", ".sh")
PERMISSION_FILES = (".claude/settings.json", ".claude/settings.local.json")
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__"}


def _folded_strings(tree: ast.AST) -> list[tuple[int, str]]:
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append((node.lineno, node.value))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            parts = [n for n in ast.walk(node) if isinstance(n, ast.Constant)]
            if parts and all(isinstance(p.value, str) for p in parts):
                out.append((node.lineno, "".join(p.value for p in parts)))  # type: ignore[misc]
    return out


def run(ctx: DiscoveryContext) -> AgentReport:
    idx = ctx.index
    with agent_report(AGENT, {"files": len(idx.sources)}) as rb:
        seen: set[tuple[str, str, str]] = set()

        def report(file: str, line: int | None, matches) -> None:
            for m in matches:
                key = (file, m.type, m.hash8)
                if key in seen:
                    continue
                seen.add(key)
                rb.find(
                    "secret",
                    file,
                    line,
                    None,
                    confidence=0.95 if m.type != "high_entropy" else 0.6,
                    type=m.type,
                    hash8=m.hash8,
                )
                rb.act("flag_secret", f"hardcoded {m.type} ({m.hash8})", file)

        for sf in idx.code_files():
            for line, value in _folded_strings(sf.tree):
                report(sf.path, line, find_secrets(value, include_entropy=False))
            for i, text in enumerate(sf.lines, 1):
                report(sf.path, i, find_secrets(text))
        for p in sorted(idx.root.rglob("*")):
            rel = p.relative_to(idx.root)
            if not p.is_file() or any(part in SKIP for part in rel.parts):
                continue
            name = rel.as_posix()
            if p.name.startswith(".env"):
                keys = []
                for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
                    if "=" in ln and not ln.lstrip().startswith("#"):
                        keys.append(ln.split("=", 1)[0].strip())
                rb.find(
                    "env_file", name, None, None, keys=keys, example=p.name.endswith(".example")
                )
                text = p.read_text(encoding="utf-8", errors="replace")
                for i, ln in enumerate(text.splitlines(), 1):
                    report(name, i, find_secrets(ln))
            elif p.suffix in TEXT_EXT and p.stat().st_size < 1_000_000:
                text = p.read_text(encoding="utf-8", errors="replace")
                for i, ln in enumerate(text.splitlines(), 1):
                    report(name, i, find_secrets(ln))
        for rel in PERMISSION_FILES:
            text = idx.read_text(rel)
            if text is None:
                continue
            try:
                perms = (json.loads(text) or {}).get("permissions", {})
            except (json.JSONDecodeError, AttributeError):
                perms = {}
            allow = perms.get("allow", []) if isinstance(perms, dict) else []
            broad = [a for a in allow if a in {"Bash(*)", "Bash", "*"} or a.endswith("(*)")]
            rb.find("permission_config", rel, None, None, allow=allow, broad=broad)
    return rb.report
