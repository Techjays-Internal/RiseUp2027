"""Layering guard: enforces Clean Architecture dependency direction."""
import ast
import sys

import pytest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "standup_copilot"
DI_PATH = "standup_copilot/presentation/di.py"
IO_LIBS = {"openai", "sqlite3", "langgraph", "langchain", "agents"}


def _package_of(path: Path) -> list[str]:
    """Dotted package parts of the directory containing ``path``."""
    return list(path.resolve().parent.relative_to(ROOT.parent).parts)


def _imports_from_source(source: str, package: list[str]) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base = node.module or ""
            else:
                anchor = package[: len(package) - (node.level - 1)]
                base = ".".join(anchor + ([node.module] if node.module else []))
            if base:
                found.add(base)
            found.update(f"{base}.{a.name}" if base else a.name for a in node.names)
    return found


def _imports(path: Path) -> set[str]:
    return _imports_from_source(path.read_text(), _package_of(path))


def _layer_files(root: Path, layer: str) -> list[Path]:
    """Python files of a layer; fails loudly so the guard can't pass vacuously."""
    assert (root / layer).is_dir(), f"layer directory missing: {layer}"
    files = sorted((root / layer).rglob("*.py"))
    assert files, f"layer contains no .py files: {layer}"
    return files


def _files(layer: str):
    return _layer_files(ROOT, layer)


def _starts(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + ".")


def _violations(layer, forbidden, skip=()):
    """``skip`` holds exact paths relative to ROOT's parent, e.g.
    ``standup_copilot/presentation/di.py``."""
    bad = []
    for f in _files(layer):
        if f.relative_to(ROOT.parent).as_posix() in skip:
            continue
        for imp in _imports(f):
            if any(_starts(imp, p) for p in forbidden):
                bad.append(f"{f.relative_to(ROOT)} imports {imp}")
    return bad


GOOGLE_LIBS = ["google", "googleapiclient", "google_auth_oauthlib"]


def test_architecture_forbids_google_in_domain_and_presentation():
    # Top-level package match: standup_copilot.data.google (di's import) is fine.
    assert not _violations("domain", GOOGLE_LIBS)
    assert not _violations("presentation", GOOGLE_LIBS)


def test_google_guard_matches_top_level_package_only():
    imports = _imports_from_source(
        "import google.auth\nfrom googleapiclient.discovery import build\n"
        "from standup_copilot.data.google import credentials\n",
        ["standup_copilot", "presentation"],
    )
    flagged = {i for i in imports if any(_starts(i, p) for p in GOOGLE_LIBS)}
    assert flagged == {"google.auth", "googleapiclient.discovery",
                       "googleapiclient.discovery.build"}


def test_google_import_in_presentation_is_caught(tmp_path, monkeypatch):
    root = tmp_path / "standup_copilot"
    (root / "presentation").mkdir(parents=True)
    (root / "presentation" / "bad.py").write_text("import googleapiclient.discovery\n")
    monkeypatch.setattr(sys.modules[__name__], "ROOT", root)
    assert _violations("presentation", GOOGLE_LIBS)


def test_domain_imports_nothing_outward():
    assert not _violations(
        "domain", ["standup_copilot.data", "standup_copilot.presentation"]
    )


def test_domain_has_no_io_libraries():
    assert not _violations("domain", sorted(IO_LIBS))


def test_data_does_not_import_presentation():
    assert not _violations("data", ["standup_copilot.presentation"])


def test_only_di_constructs_data_classes():
    assert not _violations("presentation", ["standup_copilot.data"], skip=(DI_PATH,))


WEB_FILES = ("standup_copilot/presentation/web.py", "standup_copilot/presentation/web_helpers.py")


def test_streamlit_only_in_presentation():
    assert not _violations("domain", ["streamlit"])
    assert not _violations("data", ["streamlit"])


def test_web_ui_never_imports_data_layer():
    for rel in WEB_FILES:
        path = ROOT.parent / rel
        assert path.is_file(), f"missing web UI file: {rel}"
        bad = [i for i in _imports(path) if _starts(i, "standup_copilot.data")]
        assert not bad, f"{rel} imports {bad}"


def test_web_helpers_has_no_streamlit():
    path = ROOT.parent / WEB_FILES[1]
    assert not [i for i in _imports(path) if _starts(i, "streamlit")]


def test_each_layer_exists_and_is_not_empty():
    for layer in ("domain", "data", "presentation"):
        assert _files(layer)


def test_missing_layer_fails(tmp_path, monkeypatch):
    root = tmp_path / "standup_copilot"
    root.mkdir()
    monkeypatch.setattr(sys.modules[__name__], "ROOT", root)
    with pytest.raises(AssertionError, match="missing"):
        _violations("domain", ["standup_copilot.data"])


def test_empty_layer_fails(tmp_path, monkeypatch):
    root = tmp_path / "standup_copilot"
    (root / "domain").mkdir(parents=True)
    monkeypatch.setattr(sys.modules[__name__], "ROOT", root)
    with pytest.raises(AssertionError, match="no .py files"):
        _violations("domain", ["standup_copilot.data"])


def test_relative_imports_are_resolved_to_absolute():
    pkg = ["standup_copilot", "domain", "rules"]
    found = _imports_from_source("from ...data import x", pkg)
    assert "standup_copilot.data" in found
    assert "standup_copilot.data.x" in found
    found = _imports_from_source("from ... import data", pkg)
    assert "standup_copilot.data" in found
    assert _imports_from_source("from . import sibling", pkg) >= {
        "standup_copilot.domain.rules.sibling"
    }


def test_relative_import_violation_is_caught(tmp_path, monkeypatch):
    root = tmp_path / "standup_copilot"
    (root / "domain" / "rules").mkdir(parents=True)
    (root / "domain" / "rules" / "bad.py").write_text("from ...data import repo\n")
    monkeypatch.setattr(sys.modules[__name__], "ROOT", root)
    assert _violations("domain", ["standup_copilot.data"])


def test_di_exemption_matches_exact_path_only(tmp_path, monkeypatch):
    root = tmp_path / "standup_copilot"
    pres = root / "presentation"
    (pres / "sub").mkdir(parents=True)
    src = "from standup_copilot.data.x import Y\n"
    (pres / "di.py").write_text(src)
    (pres / "sub" / "di.py").write_text(src)
    monkeypatch.setattr(sys.modules[__name__], "ROOT", root)
    bad = _violations("presentation", ["standup_copilot.data"], skip=(DI_PATH,))
    assert bad and all("sub/di.py" in b for b in bad)
