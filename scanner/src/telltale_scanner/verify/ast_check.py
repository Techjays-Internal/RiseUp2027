"""AST diff check: a patch may only add Telltale imports, ``init()`` calls and decorators, and
edit the listed config files. Anything else fails with the offending file and line.

Python files: Telltale nodes are removed from the patched tree (``import telltale``,
``telltale.init(...)`` statements, ``@telltale.capture(...)`` decorators); what is left must be
identical to the original AST. Decorator arguments must be constants for the known keywords,
so no code can hide inside a decorator. Config files: ``telltale.yaml`` is free (Telltale's
own file); ``.env.example`` and ``requirements*.txt`` may only gain lines; ``pyproject.toml``
must parse to the same data once ``telltale-sdk`` is removed from ``[project] dependencies``.
"""

from __future__ import annotations

import ast
import difflib
import re
import tomllib
from pathlib import Path

from telltale_scanner.patch import locate
from telltale_scanner.writer import MANIFEST_FILE

CAPTURE_KEYWORDS = {"endpoint", "kind", "parse", "name"}
_TELLTALE_DEP = re.compile(r"^\s*telltale-sdk\b", re.I)


class _Strip(ast.NodeTransformer):
    def __init__(self) -> None:
        self.problems: list[str] = []

    def _body(self, body: list[ast.stmt]) -> list[ast.stmt]:
        out = []
        for stmt in body:
            if isinstance(stmt, ast.Import) and all(
                a.name == "telltale" and a.asname is None for a in stmt.names
            ):
                continue
            if locate.is_init_call(stmt):
                continue
            out.append(stmt)
        return out

    def generic_visit(self, node: ast.AST) -> ast.AST:
        for field in ("body", "orelse", "finalbody"):
            value = getattr(node, field, None)
            if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
                setattr(node, field, self._body(value))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            kept = []
            for d in node.decorator_list:
                if locate.is_telltale_capture(d):
                    self._check_capture(d)
                    continue
                kept.append(d)
            node.decorator_list = kept
        return super().generic_visit(node)

    def _check_capture(self, d: ast.expr) -> None:
        if not isinstance(d, ast.Call):
            return
        if d.args:
            self.problems.append(f"line {d.lineno}: telltale.capture takes keyword arguments only")
        for kw in d.keywords:
            if kw.arg not in CAPTURE_KEYWORDS or not isinstance(kw.value, ast.Constant):
                self.problems.append(
                    f"line {d.lineno}: telltale.capture argument {kw.arg!r} must be a constant "
                    f"({', '.join(sorted(CAPTURE_KEYWORDS))})"
                )


def _stmts(tree: ast.AST) -> list[ast.stmt]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.stmt)]


def _first_difference(base: ast.Module, stripped: ast.Module, patched_src: str) -> str:
    a = [(ast.dump(s), s) for s in _stmts(base)]
    b = [(ast.dump(s), s) for s in _stmts(stripped)]
    lines = patched_src.splitlines()
    # deepest differing statement: walk in order, report the first one whose dump differs and
    # that has no differing child statement (ast.walk is breadth-first, so scan all)
    sm = difflib.SequenceMatcher(a=[x[0] for x in a], b=[x[0] for x in b], autojunk=False)
    candidates: list[ast.stmt] = []
    for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "insert"):
            candidates += [b[j][1] for j in range(j1, j2)]
    if not candidates:  # a statement was deleted
        for tag, i1, _i2, _j1, _j2 in sm.get_opcodes():
            if tag == "delete":
                s = a[i1][1]
                return f"line {s.lineno}: statement removed by the patch"
        return "the module changed"

    def contains(outer: ast.stmt, inner: ast.stmt) -> bool:
        return outer is not inner and any(n is inner for n in ast.walk(outer))

    # innermost differing statements (a changed body line also changes its enclosing def)
    leaves = [c for c in candidates if not any(contains(c, o) for o in candidates)]
    leaf = min(leaves or candidates, key=lambda s: s.lineno)
    text = lines[leaf.lineno - 1].strip() if 0 < leaf.lineno <= len(lines) else ""
    return f"line {leaf.lineno}: {text}"


def check_python(file: str, base_src: str | None, patched_src: str) -> list[str]:
    if base_src is None:
        return [f"{file}: new Python file (patches may not add modules)"]
    base = locate.parse(base_src)
    patched = locate.parse(patched_src)
    if patched is None:
        return [f"{file}: patched file does not parse"]
    if base is None:
        return [f"{file}: original file does not parse; refusing to patch it"]
    strip = _Strip()
    stripped = strip.visit(patched)
    problems = [f"{file}: {p}" for p in strip.problems]
    if ast.dump(base) != ast.dump(stripped):
        problems.append(
            f"{file}: non-Telltale change at {_first_difference(base, stripped, patched_src)}"
        )
    return problems


def _added_only(
    file: str, base: str, new: str, allowed: re.Pattern[str] | None = None
) -> list[str]:
    problems = []
    for ln in difflib.ndiff(base.splitlines(), new.splitlines()):
        if ln.startswith("- "):
            problems.append(f"{file}: line removed or changed: {ln[2:].strip()}")
        elif ln.startswith("+ ") and allowed is not None:
            text = ln[2:].strip()
            if text and not text.startswith("#") and not allowed.search(text):
                problems.append(f"{file}: unexpected line added: {text}")
    return problems


def _without_telltale(data: dict) -> dict:
    project = data.get("project")
    if isinstance(project, dict) and isinstance(project.get("dependencies"), list):
        project["dependencies"] = [d for d in project["dependencies"] if not _TELLTALE_DEP.match(d)]
    return data


def check_config(file: str, base_src: str | None, patched_src: str | None) -> list[str]:
    name = Path(file).name
    if file == MANIFEST_FILE:
        return []
    if patched_src is None:
        return [f"{file}: deleted by the patch"]
    if name == ".env.example" and "/" not in file:
        return _added_only(file, base_src or "", patched_src, re.compile(r"^(TELLTALE_|OTEL_)"))
    if re.fullmatch(r"requirements[\w.-]*\.txt", name) and "/" not in file:
        return _added_only(file, base_src or "", patched_src, _TELLTALE_DEP)
    if file == "pyproject.toml":
        try:
            a = tomllib.loads(base_src or "")
            b = tomllib.loads(patched_src)
        except tomllib.TOMLDecodeError as exc:
            return [f"{file}: does not parse after the patch ({exc})"]
        if _without_telltale(a) != _without_telltale(b):
            return [f"{file}: changes beyond adding telltale-sdk to [project] dependencies"]
        return []
    return [f"{file}: not in the allowed edit set"]


def check_patch(base_dir: Path, patched_dir: Path, files: list[str]) -> list[str]:
    """Violations for every changed file (empty list = the patch only made allowed edits)."""
    problems: list[str] = []
    for f in sorted(set(files)):
        b, p = base_dir / f, patched_dir / f
        try:
            base_src = b.read_text(encoding="utf-8") if b.is_file() else None
            patched_src = p.read_text(encoding="utf-8") if p.is_file() else None
        except UnicodeDecodeError:  # H03: binary files are compared as bytes, never decoded
            a = b.read_bytes() if b.is_file() else None
            c = p.read_bytes() if p.is_file() else None
            if a != c:
                problems.append(f"{f}: binary file changed by the patch")
            continue
        if base_src == patched_src:
            continue
        if f.endswith(".py"):
            if patched_src is None:
                problems.append(f"{f}: deleted by the patch")
            else:
                problems += check_python(f, base_src, patched_src)
        else:
            problems += check_config(f, base_src, patched_src)
    return problems


def changed_files(base_dir: Path, patched_dir: Path) -> list[str]:
    """Every file that differs between two trees (added, removed or modified)."""

    def listing(root: Path) -> set[str]:
        return {
            p.relative_to(root).as_posix()
            for p in root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and ".git" not in p.parts
        }

    out = []
    for f in sorted(listing(base_dir) | listing(patched_dir)):
        a, b = base_dir / f, patched_dir / f
        if not (a.is_file() and b.is_file()) or a.read_bytes() != b.read_bytes():
            out.append(f)
    return out
