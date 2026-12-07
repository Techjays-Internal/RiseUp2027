"""Import graph: which files import a changed module (they are rescanned too, M08-T05-B4)."""

from __future__ import annotations

import ast
from pathlib import Path

from telltale_scanner.patch import locate


def module_of(file: str) -> str:
    parts = list(Path(file).with_suffix("").parts)
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def imported_modules(file: str, source: str) -> set[str]:
    """Absolute module names a file imports (relative imports resolved; ``from a import b``
    yields both ``a`` and ``a.b`` since ``b`` may be a submodule)."""
    tree = locate.parse(source)
    if tree is None:
        return set()
    pkg = module_of(file).split(".")
    if not file.endswith("__init__.py"):
        pkg = pkg[:-1]
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = pkg[: len(pkg) - (node.level - 1)] if node.level > 1 else pkg
                base = ".".join([*base_parts, *([node.module] if node.module else [])])
            else:
                base = node.module or ""
            if base:
                out.add(base)
            out |= {f"{base}.{a.name}" if base else a.name for a in node.names}
    return out


def importers(tree_root: Path, files: list[str], changed: list[str]) -> list[str]:
    """Files in ``files`` (not themselves changed) that import any module in ``changed``."""
    targets = {module_of(f) for f in changed if f.endswith(".py")}
    targets.discard("")
    out = []
    for f in files:
        if f in changed:
            continue
        src = (tree_root / f).read_text(encoding="utf-8", errors="replace")
        mods = imported_modules(f, src)
        if any(m == t or m.startswith(t + ".") for m in mods for t in targets):
            out.append(f)
    return sorted(out)
