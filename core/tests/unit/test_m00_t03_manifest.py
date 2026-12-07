"""M00-T03 — Manifest schema (`telltale.yaml`)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from telltale_core.manifest import (
    ManifestError,
    default_profile,
    default_profile_for_event,
    load_manifest,
    merge_names,
    profile_for,
    save_manifest,
)

DATA = Path(__file__).resolve().parents[1] / "data"
EXAMPLE = DATA / "example_manifest.yaml"


def _norm(text: str) -> list[str]:
    """Normalise whitespace only: collapse runs and drop spaces just inside {} and []."""
    lines = []
    for line in text.strip().splitlines():
        line = " ".join(line.split())
        for a, b in (("{ ", "{"), (" }", "}"), ("[ ", "["), (" ]", "]")):
            line = line.replace(a, b)
        lines.append(line)
    return lines


def test_M00_T03_G1_example_round_trips(tmp_path: Path) -> None:
    """M00-T03-G1: LLD example loads and saves byte-identical apart from whitespace."""
    manifest = load_manifest(EXAMPLE)
    assert manifest.repo == "support-agent"
    assert manifest.session is not None and manifest.session.source == "langgraph.thread_id"
    ep = manifest.endpoints[0]
    assert ep.name == "support-agent › search_orders"
    assert ep.location is not None and ep.location.symbol == "search_orders"

    out = tmp_path / "telltale.yaml"
    save_manifest(out, manifest)
    assert _norm(out.read_text()) == _norm(EXAMPLE.read_text())


def test_save_keeps_comments_when_values_change(tmp_path: Path) -> None:
    """Extra: editing one value rewrites only that value; comments and quoting survive."""
    work = tmp_path / "telltale.yaml"
    shutil.copy(EXAMPLE, work)
    manifest = load_manifest(work)
    manifest.endpoints[0].description = "Finds orders for a customer"
    save_manifest(work, manifest)
    text = work.read_text()
    assert text.startswith("# Telltale manifest")
    assert '"support-agent › search_orders"' in text
    assert "Finds orders for a customer" in text
    assert load_manifest(work).endpoints[0].description == "Finds orders for a customer"


def test_M00_T03_G2_merge_keeps_locked_name() -> None:
    """M00-T03-G2: merge_names keeps a locked human name when the LLM proposes a new one."""
    old = load_manifest(EXAMPLE)
    old.endpoints[0].name = "orders › lookup (human)"
    old.endpoints[0].name_source = "human"
    old.endpoints[0].name_locked = True

    new = load_manifest(EXAMPLE)
    new.endpoints[0].name = "support-agent › find_orders"
    merged = merge_names(old, new)
    assert merged.endpoints[0].name == "orders › lookup (human)"
    assert merged.endpoints[0].name_locked is True
    assert merged.endpoints[0].name_source == "human"

    # Unlocked names do take the new proposal.
    old.endpoints[0].name_locked = False
    assert merge_names(old, new).endpoints[0].name == "support-agent › find_orders"


def test_M00_T03_G3_default_profile_shell() -> None:
    """M00-T03-G3: default_profile("shell") returns destructive_command, secret_leak."""
    assert default_profile("shell") == ["destructive_command", "secret_leak"]


def test_default_profiles_match_lld_table() -> None:
    """Extra: every row of the LLD sensor-profile table."""
    assert default_profile("llm") == ["token_counter", "secret_leak", "self_admitted_error"]
    assert default_profile("tool") == ["secret_leak", "prompt_injection", "loop_detector"]
    assert default_profile("file") == ["test_tampering", "secret_leak"]
    assert default_profile("file", "inlet") == ["prompt_injection"]
    assert default_profile("network", "inlet") == ["prompt_injection"]
    assert default_profile_for_event("tool_result") == ["prompt_injection"]
    assert profile_for("llm", data_categories=["credentials"]).count("secret_leak") == 1


def _write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "telltale.yaml"
    p.write_text(text)
    return p


def test_M00_T03_B1_duplicate_ids_rejected(tmp_path: Path) -> None:
    """M00-T03-B1: manifest with duplicate endpoint IDs fails validation."""
    body = EXAMPLE.read_text()
    dup = body + "\n".join(
        line for line in body.split("endpoints:\n", 1)[1].splitlines()
    )  # second copy of the same endpoint
    with pytest.raises(ManifestError, match="duplicate endpoint IDs: ep_7f3a91"):
        load_manifest(_write(tmp_path, dup))


def test_M00_T03_B2_unsupported_version(tmp_path: Path) -> None:
    """M00-T03-B2: manifest with version: 2 fails with "unsupported version"."""
    text = EXAMPLE.read_text().replace("version: 1", "version: 2")
    with pytest.raises(ManifestError, match="unsupported version"):
        load_manifest(_write(tmp_path, text))


def test_M00_T03_B3_missing_file_clear_error(tmp_path: Path) -> None:
    """M00-T03-B3: missing file returns a clear error, not a stack trace."""
    missing = tmp_path / "nope" / "telltale.yaml"
    with pytest.raises(ManifestError) as info:
        load_manifest(missing)
    assert str(info.value).startswith("manifest not found:")
    assert info.value.__cause__ is None


def test_invalid_yaml_and_bad_field(tmp_path: Path) -> None:
    """Extra: broken YAML and an invalid field both give one-line errors."""
    with pytest.raises(ManifestError, match="not valid YAML"):
        load_manifest(_write(tmp_path, "version: 1\nrepo: [unclosed\n"))
    bad_kind = EXAMPLE.read_text().replace("kind: tool", "kind: teleport")
    with pytest.raises(ManifestError, match="endpoints.0.kind"):
        load_manifest(_write(tmp_path, bad_kind))
