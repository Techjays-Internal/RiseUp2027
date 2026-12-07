"""Parsed view of a repo snapshot shared by every discovery agent.

Python ``ast`` gives symbols, decorators, imports and a strict syntax check (a file that
does not parse is skipped with a warning, M07-T03-B3); tree-sitter gives the call sites used
by the call-site mapper. Repo text is only ever parsed here, never executed.
"""

from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path, PurePosixPath

import tree_sitter as ts
import tree_sitter_python as tsp

_LANG = ts.Language(tsp.language())
_CALL_QUERY = ts.Query(_LANG, "(call function: (_) @func) @call")

SKIP_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "env",
        "node_modules",
        "site-packages",
        "__pycache__",
        "build",
        "dist",
    }
)
MODULE_SYMBOL = "<module>"


def is_test_file(rel_path: str) -> bool:
    """Tests and conftest files are not agent code: they are listed but not discovered."""
    p = PurePosixPath(rel_path)
    if any(part in {"tests", "test"} for part in p.parts[:-1]):
        return True
    return p.name == "conftest.py" or p.name.startswith("test_") or p.name.endswith("_test.py")


def list_python_files(root: Path) -> list[str]:
    """All ``*.py`` files under ``root`` (repo-relative POSIX paths), skipping venvs etc."""
    out = []
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        out.append(rel.as_posix())
    return out


def short_hash(text: str, n: int = 12) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


@dataclass
class Symbol:
    qualname: str
    kind: str  # function | class
    lineno: int
    end_lineno: int
    node: ast.AST
    decorators: list[str] = field(default_factory=list)
    params: list[str] = field(default_factory=list)
    docstring: str = ""
    signature: str = ""


@dataclass
class Call:
    line: int
    func: str  # source text of the callee, e.g. "client.chat.completions.create"
    text: str  # whole call expression (truncated)


def dotted(node: ast.AST) -> str:
    """``a.b.c`` for Name/Attribute chains (calls are followed through: ``a().b`` → ``a.b``)."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    if isinstance(node, ast.Call):
        return dotted(node.func)
    return ""


class SourceFile:
    def __init__(self, rel_path: str, text: str) -> None:
        self.path = rel_path
        self.text = text
        self.lines = text.splitlines()
        self.error: str | None = None
        try:
            self.tree: ast.Module | None = ast.parse(text, filename=rel_path)
        except (SyntaxError, ValueError) as exc:
            self.tree = None
            line = getattr(exc, "lineno", None)
            self.error = f"{rel_path}:{line}: {exc.__class__.__name__}: {getattr(exc, 'msg', exc)}"
        self.symbols: list[Symbol] = []
        self.imports: dict[str, str] = {}  # local alias -> fully qualified name
        if self.tree is not None:
            self._index(self.tree, prefix="")
            self._index_imports(self.tree)

    # --- indexing -------------------------------------------------------------------------

    def _index(self, node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                qual = f"{prefix}{child.name}"
                is_class = isinstance(child, ast.ClassDef)
                params: list[str] = []
                signature = ""
                if not is_class:
                    params = [a.arg for a in child.args.args + child.args.kwonlyargs]
                    signature = f"def {child.name}({ast.unparse(child.args)})"
                    if child.returns is not None:
                        signature += f" -> {ast.unparse(child.returns)}"
                self.symbols.append(
                    Symbol(
                        qualname=qual,
                        kind="class" if is_class else "function",
                        lineno=child.lineno,
                        end_lineno=child.end_lineno or child.lineno,
                        node=child,
                        decorators=[dotted(d) for d in child.decorator_list],
                        params=[p for p in params if p not in {"self", "cls"}],
                        docstring=ast.get_docstring(child) or "",
                        signature=signature,
                    )
                )
                self._index(child, prefix=f"{qual}.")

    def _index_imports(self, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    self.imports[a.asname or a.name.split(".")[0]] = (
                        a.name if a.asname else a.name.split(".")[0]
                    )
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                for a in node.names:
                    self.imports[a.asname or a.name] = f"{node.module}.{a.name}"

    # --- queries --------------------------------------------------------------------------

    @property
    def ok(self) -> bool:
        return self.tree is not None

    @cached_property
    def imported_roots(self) -> set[str]:
        """Top-level distribution-ish names imported by this file (``openai``, ``langgraph``)."""
        return {v.split(".")[0] for v in self.imports.values()}

    def imports_any(self, *prefixes: str) -> bool:
        return any(v == p or v.startswith(p + ".") for v in self.imports.values() for p in prefixes)

    def functions(self) -> list[Symbol]:
        return [s for s in self.symbols if s.kind == "function"]

    def symbol(self, qualname: str) -> Symbol | None:
        return next((s for s in self.symbols if s.qualname == qualname), None)

    def enclosing(self, line: int) -> Symbol | None:
        """Innermost function containing ``line`` (methods as ``Class.method``)."""
        best = None
        for s in self.symbols:
            inside = s.kind == "function" and s.lineno <= line <= s.end_lineno
            if inside and (best is None or s.lineno >= best.lineno):
                best = s
        return best

    def symbol_path(self, line: int) -> str:
        s = self.enclosing(line)
        if s is not None:
            return s.qualname
        target = self.assigned_name(line)
        return target or MODULE_SYMBOL

    def assigned_name(self, line: int) -> str | None:
        """Name of a module-level assignment spanning ``line`` (``x = Agent(...)`` → ``x``)."""
        if self.tree is None:
            return None
        for node in self.tree.body:
            if isinstance(node, ast.Assign | ast.AnnAssign) and (
                node.lineno <= line <= (node.end_lineno or node.lineno)
            ):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if isinstance(t, ast.Name):
                        return t.id
        return None

    def segment(self, start: int, end: int) -> str:
        return "\n".join(self.lines[start - 1 : end])

    def symbol_source(self, qualname: str) -> str:
        s = self.symbol(qualname)
        if s is not None:
            return self.segment(s.lineno, s.end_lineno)
        return ""

    def excerpt(self, line: int, qualname: str | None = None, max_lines: int = 20) -> str:
        """About ``max_lines`` of code around a site: the symbol body if it is short enough."""
        s = self.symbol(qualname) if qualname else None
        if s is not None:
            start = s.lineno - len(s.node.decorator_list)  # type: ignore[attr-defined]
            end = min(s.end_lineno, start + max_lines - 1)
            return self.segment(max(1, start), end)
        start = max(1, line - max_lines // 2)
        return self.segment(start, min(len(self.lines), start + max_lines - 1))

    def code_hash(self, qualname: str, line: int | None = None) -> str:
        """Hash of the symbol's source (whitespace-normalised), or of the site's lines."""
        src = self.symbol_source(qualname)
        if not src and line is not None:
            src = self.excerpt(line, max_lines=5)
        norm = "\n".join(ln.strip() for ln in src.splitlines() if ln.strip())
        return short_hash(norm or f"{self.path}:{qualname}")

    @cached_property
    def calls(self) -> list[Call]:
        """Every call expression, from tree-sitter (tolerant parser, exact positions)."""
        tree = ts.Parser(_LANG).parse(self.text.encode("utf-8"))
        out = []
        for _, caps in ts.QueryCursor(_CALL_QUERY).matches(tree.root_node):
            call, func = caps["call"][0], caps["func"][0]
            func_text = (func.text or b"").decode("utf-8", "replace")
            text = (call.text or b"").decode("utf-8", "replace")
            out.append(Call(line=call.start_point.row + 1, func=func_text, text=text[:400]))
        return out


@dataclass
class SourceIndex:
    """All files of one snapshot: Python sources parsed, other files readable on demand."""

    root: Path
    files: list[str]  # every Python file in scope (incl. tests)
    sources: dict[str, SourceFile] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def build(cls, root: Path, files: list[str]) -> SourceIndex:
        idx = cls(root=root, files=list(files))
        for rel in files:
            if is_test_file(rel):
                continue
            path = root / rel
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                idx.warnings.append(f"skipped {rel}: unreadable ({exc.__class__.__name__})")
                continue
            sf = SourceFile(rel, text)
            if not sf.ok:
                idx.warnings.append(f"skipped {rel}: syntax error ({sf.error})")
                continue
            idx.sources[rel] = sf
        return idx

    def code_files(self) -> list[SourceFile]:
        return list(self.sources.values())

    def read_text(self, rel: str) -> str | None:
        p = self.root / rel
        try:
            return p.read_text(encoding="utf-8") if p.is_file() else None
        except (OSError, UnicodeDecodeError):
            return None

    def find_function(self, name: str) -> tuple[SourceFile, Symbol] | None:
        """First top-level function called ``name`` in the repo (tool schema → function)."""
        for sf in self.sources.values():
            s = sf.symbol(name)
            if s is not None and s.kind == "function":
                return sf, s
        return None
