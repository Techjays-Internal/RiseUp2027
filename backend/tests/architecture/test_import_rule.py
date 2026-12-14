"""Google import rule: import modules, not classes or functions.

`from x import y` is allowed only when `y` is a module or package, or when
`x` is one of the style guide's exemptions. So `import fastapi` and then
`fastapi.APIRouter()`, never `from fastapi import APIRouter`. No linter has
this rule, so this test checks it. Relative imports are ruff's job (TID252).
"""

import ast
import importlib.util
import pathlib

_BACKEND = pathlib.Path(__file__).parents[2]
_CHECKED_FOLDERS = ("src", "tests", "scripts")
_EXEMPT_MODULES = frozenset(
    {"typing", "collections.abc", "typing_extensions", "__future__"}
)


def _is_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ImportError:
        # The parent is a plain module, or does not exist.
        return False


def _violations(source: str) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ImportFrom) or node.module is None:
            continue
        if node.module in _EXEMPT_MODULES:
            continue
        for alias in node.names:
            if not _is_module(f"{node.module}.{alias.name}"):
                found.append(
                    f"line {node.lineno}: "
                    f"from {node.module} import {alias.name}"
                )
    return found


def test_importing_a_class_from_a_package_is_flagged():
    found = _violations("from pydantic import BaseModel\n")

    assert found == ["line 1: from pydantic import BaseModel"]


def test_importing_a_function_from_a_plain_module_is_flagged():
    found = _violations("import os\nfrom dataclasses import dataclass\n")

    assert found == ["line 2: from dataclasses import dataclass"]


def test_importing_a_module_from_a_package_is_allowed():
    assert _violations("from temporalio import workflow\n") == []


def test_the_style_guides_exemptions_are_allowed():
    source = (
        "from typing import Protocol\nfrom collections.abc import Sequence\n"
    )

    assert _violations(source) == []


def test_the_project_imports_modules_not_classes():
    found = [
        f"{path.relative_to(_BACKEND)}: {violation}"
        for folder in _CHECKED_FOLDERS
        for path in sorted((_BACKEND / folder).rglob("*.py"))
        for violation in _violations(path.read_text())
    ]

    assert found == []
