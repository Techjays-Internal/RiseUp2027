"""Find functions, entry points and Telltale calls in Python source (stdlib ``ast``, read-only).

Shared by the planner (is there a function to decorate?), the verifier (coverage, AST check)
and diff scans (was a decorator removed?).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

ENTRY_FUNCTION_NAMES = ("main", "run", "cli", "start", "serve", "app")


@dataclass(frozen=True)
class FunctionInfo:
    qualname: str
    line: int
    is_async: bool
    decorators: tuple[str, ...]  # dotted names, e.g. ("telltale.capture", "tool")
    params: tuple[str, ...]
    returns: str | None  # source of the return annotation


def parse(source: str) -> ast.Module | None:
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError):
        return None


def dotted(node: ast.AST) -> str:
    """``telltale.capture(...)`` → ``telltale.capture``; ``@tool`` → ``tool``."""
    if isinstance(node, ast.Call):
        return dotted(node.func)
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def is_telltale_capture(node: ast.AST) -> bool:
    """``@telltale.capture`` or ``@telltale.capture(...)`` (the only form the patcher writes)."""
    return dotted(node) == "telltale.capture"


def functions(tree: ast.Module) -> dict[str, FunctionInfo]:
    """All functions and methods by qualified name (``Class.method``, ``outer.inner``)."""
    out: dict[str, FunctionInfo] = {}

    def visit(body: list[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                q = f"{prefix}{node.name}"
                args = node.args
                params = tuple(a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs]) + (
                    (args.vararg.arg,) if args.vararg else ()
                )
                out[q] = FunctionInfo(
                    qualname=q,
                    line=node.lineno,
                    is_async=isinstance(node, ast.AsyncFunctionDef),
                    decorators=tuple(dotted(d) for d in node.decorator_list),
                    params=params,
                    returns=ast.unparse(node.returns) if node.returns is not None else None,
                )
                visit(node.body, f"{q}.")
            elif isinstance(node, ast.ClassDef):
                visit(node.body, f"{prefix}{node.name}.")

    visit(tree.body, "")
    return out


def function_in_file(path: Path, qualname: str) -> FunctionInfo | None:
    if not path.is_file():
        return None
    tree = parse(path.read_text(encoding="utf-8", errors="replace"))
    return functions(tree).get(qualname) if tree else None


def is_init_call(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and dotted(node.value.func) == "telltale.init"
    )


def has_init(tree: ast.Module) -> bool:
    return any(is_init_call(n) for n in ast.walk(tree))


def has_main_guard(tree: ast.Module) -> bool:
    return any(_is_main_guard(n) for n in tree.body)


def _is_main_guard(node: ast.stmt) -> bool:
    if not isinstance(node, ast.If):
        return False
    t = node.test
    return (
        isinstance(t, ast.Compare)
        and isinstance(t.left, ast.Name)
        and t.left.id == "__name__"
        and len(t.comparators) == 1
        and isinstance(t.comparators[0], ast.Constant)
        and t.comparators[0].value == "__main__"
    )


def decorated_with_capture(tree: ast.Module, qualname: str) -> bool:
    info = functions(tree).get(qualname)
    return bool(info and "telltale.capture" in info.decorators)


def module_file(tree_root: Path, module: str) -> str | None:
    """``pkg.mod`` → ``pkg/mod.py`` (or ``pkg/mod/__init__.py``, ``src/`` layout too)."""
    rel = module.replace(".", "/")
    for base in ("", "src/"):
        for cand in (f"{base}{rel}.py", f"{base}{rel}/__init__.py"):
            if (tree_root / cand).is_file():
                return cand
    return None


def entry_candidates(tree_root: Path, files: list[str], loops: list[dict]) -> list[str]:
    """Places that look like an entry point when none was detected (for the error message)."""
    out: list[str] = []
    for f in sorted(files):
        tree = parse((tree_root / f).read_text(encoding="utf-8", errors="replace"))
        if tree is None:
            continue
        for node in tree.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and (
                node.name in ENTRY_FUNCTION_NAMES or node.name.startswith("run_")
            ):
                out.append(f"{f}:{node.name}")
    for loop in loops:
        cand = f"{loop.get('file')}:{loop.get('symbol')}"
        if loop.get("file") and loop.get("symbol") and cand not in out:
            out.append(f"{cand} (agent loop)")
    return out
