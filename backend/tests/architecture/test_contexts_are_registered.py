"""Every bounded context must be named in the import-linter contracts.

import-linter only checks the packages a contract names. A context that is
missing from `backend/pyproject.toml` would have no layer rules at all, and
nothing would say so. This test says so.
"""

import pathlib
import tomllib
from typing import Any

_BACKEND = pathlib.Path(__file__).parents[2]
_PACKAGE = "utility_driven_rag_agent"
_NOT_CONTEXTS = frozenset({"shared", "runtime"})


def _contexts() -> set[str]:
    package = _BACKEND / "src" / _PACKAGE
    return {
        f"{_PACKAGE}.{child.name}"
        for child in package.iterdir()
        if (child / "__init__.py").exists() and child.name not in _NOT_CONTEXTS
    }


def _contract(contract_id: str) -> dict[str, Any]:
    pyproject = tomllib.loads((_BACKEND / "pyproject.toml").read_text())
    contracts = pyproject["tool"]["importlinter"]["contracts"]
    return next(c for c in contracts if c["id"] == contract_id)


def test_every_context_has_the_layer_rules():
    assert set(_contract("layers")["containers"]) == _contexts()


def test_shared_and_runtime_are_kept_out_of_every_context():
    forbidden = _contract("no-context-imports")["forbidden_modules"]

    assert set(forbidden) == _contexts()


def test_no_context_may_import_the_composition_roots():
    sources = _contract("composition-roots")["source_modules"]

    assert _contexts() <= set(sources)
