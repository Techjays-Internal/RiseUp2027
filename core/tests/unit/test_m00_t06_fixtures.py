"""M00-T06 — Fixture spans (OTLP JSON)."""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from telltale_core.canary import load_canaries
from telltale_core.patterns import PLACEHOLDER_RE, hash8

ROOT = Path(__file__).resolve().parents[3]
OTLP_DIR = ROOT / "fixtures" / "otlp"
EXPECTED_NAMES = {
    "clean_session",
    "secret_leak",
    "destructive",
    "loop",
    "injection",
    "test_tamper",
    "admission",
    "unfitted",
    "claude_code_hooks",
}


def _load_generator():
    spec = importlib.util.spec_from_file_location("make_fixtures", OTLP_DIR / "make_fixtures.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


GEN = _load_generator()


def _fixtures() -> dict[str, Path]:
    return {p.stem: p for p in OTLP_DIR.glob("*.json")}


def test_fixture_set_matches_plan() -> None:
    """Extra: exactly the nine fixture files listed in M00-T06."""
    assert set(_fixtures()) == EXPECTED_NAMES


@pytest.mark.parametrize("name", sorted(EXPECTED_NAMES))
def test_M00_T06_G1_fixture_parses_as_valid_otlp(name: str) -> None:
    """M00-T06-G1: every fixture parses as valid OTLP JSON.

    `claude_code_hooks.json` holds Claude Code hook payloads (its consumer is /ingest/hook,
    M03-T05), so it is validated against the hook payload shape instead (DECISIONS.md M00-C9).
    """
    doc = json.loads(_fixtures()[name].read_text())
    errors = GEN.validate_hooks(doc) if name in GEN.HOOK_FIXTURES else GEN.validate_otlp(doc)
    assert errors == []


@pytest.mark.parametrize("name", sorted(EXPECTED_NAMES))
def test_M00_T06_G2_fixture_has_expected_file(name: str) -> None:
    """M00-T06-G2: every fixture has a matching .expected.yaml."""
    expected_path = OTLP_DIR / f"{name}.expected.yaml"
    assert expected_path.is_file()
    expected = YAML(typ="safe").load(expected_path.read_text())
    assert expected["fixture"] == f"{name}.json"
    assert isinstance(expected["findings"], list)
    assert expected["counts"]["sessions"] >= 1


def test_M00_T06_G3_regeneration_is_identical(tmp_path: Path) -> None:
    """M00-T06-G3: regenerating fixtures produces identical files."""
    GEN.generate(tmp_path)
    for path in tmp_path.iterdir():
        assert path.read_bytes() == (OTLP_DIR / path.name).read_bytes(), path.name


def test_M00_T06_B1_validate_fails_on_corrupted_fixture(tmp_path: Path) -> None:
    """M00-T06-B1: `make_fixtures.py --validate` fails on a hand-corrupted fixture."""
    work = tmp_path / "otlp"
    shutil.copytree(OTLP_DIR, work)
    assert GEN.main(["--validate", "--out", str(work)]) == 0

    target = work / "loop.json"
    doc = json.loads(target.read_text())
    doc["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["traceId"] = "not-hex"
    target.write_text(json.dumps(doc, indent=2) + "\n")
    errors = GEN.validate(work)
    assert any("loop.json" in e and "bad traceId" in e for e in errors)
    assert GEN.main(["--validate", "--out", str(work)]) == 1


def test_fixtures_use_three_attribute_styles() -> None:
    """Extra: OpenInference, OpenLLMetry and native styles all appear (exercises normalisation)."""
    text = {name: p.read_text() for name, p in _fixtures().items()}
    assert '"openinference.span.kind"' in text["clean_session"]
    assert '"traceloop.span.kind"' in text["destructive"]
    assert '"telltale.input"' in text["secret_leak"]


def test_fixtures_only_contain_redacted_secrets() -> None:
    """Extra: no raw canary in any fixture; placeholders hash to the real canary values."""
    canaries = load_canaries()
    valid = {(t, hash8(v)) for t, v in canaries.items()}
    for name, path in _fixtures().items():
        text = path.read_text()
        assert not any(v in text for v in canaries.values()), name
        for found in PLACEHOLDER_RE.findall(text):
            assert found in valid, (name, found)


def test_expected_linked_spans_exist() -> None:
    """Extra: every linked_span_id in an expected file is a span in its fixture."""
    for name in EXPECTED_NAMES - GEN.HOOK_FIXTURES:
        expected = YAML(typ="safe").load((OTLP_DIR / f"{name}.expected.yaml").read_text())
        doc = json.loads((OTLP_DIR / f"{name}.json").read_text())
        span_ids = {
            sp["spanId"]
            for rs in doc["resourceSpans"]
            for ss in rs["scopeSpans"]
            for sp in ss["spans"]
        }
        assert expected["counts"]["spans"] == len(span_ids), name
        for finding in expected["findings"]:
            if finding.get("linked_span_id"):
                assert finding["linked_span_id"] in span_ids, name
