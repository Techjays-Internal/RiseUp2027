"""LibCST transformers: the only Python edits the scanner makes.

1. ``import telltale`` after the module's leading imports (once).
2. ``telltale.init()`` as the first statement of an entry function (after its docstring), of
   the ``if __name__ == "__main__":`` block, or after the imports (module-level entry).
3. ``@telltale.capture(endpoint=..., kind=..., parse=...)`` as the outermost decorator, except
   below descriptor decorators (``@staticmethod``, ``@classmethod``, ``@property`` ...): a
   plain function wrapping a descriptor would change how the method binds.

LibCST keeps every other byte (comments, blank lines, quoting), so a diff of the patched file
shows only added lines. Every edit checks for itself first, so re-running is a no-op.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import libcst as cst

INIT_SOURCE = "telltale.init()"


@dataclass
class FileEdits:
    """Edits for one file. ``init_where`` is ``function``, ``main_guard`` or ``module``."""

    init_where: str | None = None
    init_symbol: str | None = None
    decorators: dict[str, dict[str, str | None]] = field(default_factory=dict)  # qualname → args
    skip_import: bool = False  # fault injection in tests only

    @property
    def empty(self) -> bool:
        return self.init_where is None and not self.decorators


def _dotted(node: cst.BaseExpression) -> str:
    if isinstance(node, cst.Call):
        return _dotted(node.func)
    if isinstance(node, cst.Attribute):
        base = _dotted(node.value)
        return f"{base}.{node.attr.value}" if base else node.attr.value
    if isinstance(node, cst.Name):
        return node.value
    return ""


def _is_init_stmt(stmt: cst.CSTNode) -> bool:
    return (
        isinstance(stmt, cst.SimpleStatementLine)
        and len(stmt.body) == 1
        and isinstance(stmt.body[0], cst.Expr)
        and isinstance(stmt.body[0].value, cst.Call)
        and _dotted(stmt.body[0].value.func) == "telltale.init"
    )


def _is_docstring(stmt: cst.CSTNode) -> bool:
    return (
        isinstance(stmt, cst.SimpleStatementLine)
        and len(stmt.body) == 1
        and isinstance(stmt.body[0], cst.Expr)
        and isinstance(stmt.body[0].value, cst.SimpleString | cst.ConcatenatedString)
    )


def _is_import(stmt: cst.CSTNode) -> bool:
    return isinstance(stmt, cst.SimpleStatementLine) and all(
        isinstance(s, cst.Import | cst.ImportFrom) for s in stmt.body
    )


def _imports_telltale(stmt: cst.CSTNode) -> bool:
    if not isinstance(stmt, cst.SimpleStatementLine):
        return False
    for s in stmt.body:
        if isinstance(s, cst.Import):
            for alias in s.names:
                if _dotted(alias.name) == "telltale" and alias.asname is None:
                    return True
    return False


def _is_main_guard(node: cst.CSTNode) -> bool:
    if not isinstance(node, cst.If):
        return False
    t = node.test
    return (
        isinstance(t, cst.Comparison)
        and isinstance(t.left, cst.Name)
        and t.left.value == "__name__"
        and len(t.comparisons) == 1
        and isinstance(t.comparisons[0].operator, cst.Equal)
        and isinstance(t.comparisons[0].comparator, cst.SimpleString)
        and t.comparisons[0].comparator.evaluated_value == "__main__"
    )


DESCRIPTORS = {
    "staticmethod",
    "classmethod",
    "property",
    "cached_property",
    "functools.cached_property",
    "abstractmethod",
    "abc.abstractmethod",
}


def _is_descriptor(node: cst.BaseExpression) -> bool:
    """Decorators that must stay outermost: wrapping them would break method binding."""
    name = _dotted(node)
    return name in DESCRIPTORS or name.rsplit(".", 1)[-1] in ("setter", "getter", "deleter")


def _init_stmt() -> cst.SimpleStatementLine:
    return cst.SimpleStatementLine(body=[cst.Expr(cst.parse_expression(INIT_SOURCE))])


def decorator_source(endpoint_id: str, kind: str | None, parse: str | None) -> str:
    args = [f'endpoint="{endpoint_id}"']
    if kind:
        args.append(f'kind="{kind}"')
    if parse:
        args.append(f'parse="{parse}"')
    return f"telltale.capture({', '.join(args)})"


def _insert_after_docstring(
    body: tuple[cst.BaseStatement, ...] | list[cst.BaseStatement], new: cst.BaseStatement
) -> list[cst.BaseStatement]:
    items = list(body)
    idx = 1 if items and _is_docstring(items[0]) else 0
    return [*items[:idx], new, *items[idx:]]


class _Transformer(cst.CSTTransformer):
    def __init__(self, edits: FileEdits) -> None:
        super().__init__()
        self.edits = edits
        self.stack: list[str] = []
        self.applied: list[str] = []
        self.depth = 0  # statement nesting (only a module-level guard counts)

    # qualified names
    def visit_ClassDef(self, node: cst.ClassDef) -> bool:
        self.stack.append(node.name.value)
        return True

    def leave_ClassDef(self, original: cst.ClassDef, updated: cst.ClassDef) -> cst.ClassDef:
        self.stack.pop()
        return updated

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        self.stack.append(node.name.value)
        return True

    def leave_FunctionDef(
        self, original: cst.FunctionDef, updated: cst.FunctionDef
    ) -> cst.FunctionDef:
        qual = ".".join(self.stack)
        self.stack.pop()
        e = self.edits
        if e.init_where == "function" and qual == e.init_symbol:
            body = updated.body
            if isinstance(body, cst.IndentedBlock) and not any(_is_init_stmt(s) for s in body.body):
                updated = updated.with_changes(
                    body=body.with_changes(body=_insert_after_docstring(body.body, _init_stmt()))
                )
                self.applied.append(f"init:{qual}")
        args = e.decorators.get(qual)
        if args is not None and not any(
            _dotted(d.decorator) == "telltale.capture" for d in updated.decorators
        ):
            dec = cst.Decorator(
                decorator=cst.parse_expression(
                    decorator_source(str(args["endpoint"]), args.get("kind"), args.get("parse"))
                )
            )
            decs = list(updated.decorators)
            pos = 0  # outermost, but below descriptors (staticmethod, property, ...)
            while pos < len(decs) and _is_descriptor(decs[pos].decorator):
                pos += 1
            updated = updated.with_changes(decorators=[*decs[:pos], dec, *decs[pos:]])
            self.applied.append(f"decorator:{qual}")
        return updated

    def leave_If(self, original: cst.If, updated: cst.If) -> cst.If:
        if (
            self.edits.init_where == "main_guard"
            and not self.stack
            and _is_main_guard(original)
            and isinstance(updated.body, cst.IndentedBlock)
            and not any(_is_init_stmt(s) for s in updated.body.body)
            and "init:__main__" not in self.applied
        ):
            body = updated.body
            updated = updated.with_changes(body=body.with_changes(body=[_init_stmt(), *body.body]))
            self.applied.append("init:__main__")
        return updated


def _header_end(body: list[cst.BaseStatement]) -> int:
    """Index after the module's leading docstring and import block."""
    idx = 1 if body and _is_docstring(body[0]) else 0
    last_import = None
    i = idx
    while i < len(body) and _is_import(body[i]):
        last_import = i
        i += 1
    if last_import is None:
        # no leading imports: use the last top-level import anywhere before the first def/class
        for j, stmt in enumerate(body):
            if isinstance(stmt, cst.FunctionDef | cst.ClassDef):
                break
            if _is_import(stmt):
                last_import = j
    return (last_import + 1) if last_import is not None else idx


def patch_source(source: str, edits: FileEdits) -> tuple[str, list[str]]:
    """Apply ``edits`` to one module's source. Returns ``(new_source, applied)``."""
    if edits.empty:
        return source, []
    module = cst.parse_module(source)
    tr = _Transformer(edits)
    module = module.visit(tr)
    body = list(module.body)
    if edits.init_where == "module" and not any(_is_init_stmt(s) for s in body):
        pos = _header_end(body)
        body.insert(pos, _init_stmt())
        tr.applied.append("init:module")
    if tr.applied and not edits.skip_import and not any(_imports_telltale(s) for s in body):
        pos = _header_end(body)
        if edits.init_where == "module" and pos > 0 and _is_init_stmt(body[pos - 1]):
            pos -= 1  # keep the import above the init call it serves
        body.insert(
            pos,
            cst.SimpleStatementLine(
                body=[cst.Import(names=[cst.ImportAlias(name=cst.Name("telltale"))])]
            ),
        )
        tr.applied.append("import")
    module = module.with_changes(body=body)
    return module.code, tr.applied
