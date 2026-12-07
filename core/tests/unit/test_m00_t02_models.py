"""M00-T02 — Core schema and models."""

from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from telltale_core import examples, schema
from telltale_core.export_schemas import export
from telltale_core.ids import endpoint_id
from telltale_core.models import EXPORTED_MODELS, Finding, Reading, Severity


def test_M00_T02_G1_endpoint_id_deterministic() -> None:
    """M00-T02-G1: endpoint_id is deterministic for identical inputs."""
    a = endpoint_id("support-agent", "src/tools.py", "search_orders", "tool")
    b = endpoint_id("support-agent", "src/tools.py", "search_orders", "tool")
    assert a == b
    assert a.startswith("ep_") and len(a) == 9
    assert all(c in "0123456789abcdef" for c in a[3:])
    assert len(endpoint_id("r", "f.py", "s", "llm", extend=True)) == 11
    # Path spelling variants of the same file give the same ID.
    assert endpoint_id("r", "./src/tools.py", "s", "tool") == endpoint_id(
        "r", "src/tools.py", "s", "tool"
    )


def test_M00_T02_G2_endpoint_id_symbol_not_line() -> None:
    """M00-T02-G2: ID changes with the symbol path; there is no line-number argument."""
    a = endpoint_id("r", "src/tools.py", "search_orders", "tool")
    b = endpoint_id("r", "src/tools.py", "OrderTools.search_orders", "tool")
    assert a != b
    params = inspect.signature(endpoint_id).parameters
    assert not any("line" in name for name in params)
    with pytest.raises(TypeError):
        endpoint_id("r", "src/tools.py", "search_orders", "tool", line=41)  # type: ignore[call-arg]


@pytest.mark.parametrize("name", sorted(examples.ALL))
def test_M00_T02_G3_models_round_trip_json(name: str) -> None:
    """M00-T02-G3: every model round-trips JSON → model → JSON unchanged."""
    instance = examples.ALL[name]()
    first = instance.model_dump_json()
    again = type(instance).model_validate_json(first).model_dump_json()
    assert json.loads(first) == json.loads(again)
    assert first == again


def test_M00_T02_B1_reading_confidence_out_of_range() -> None:
    """M00-T02-B1: Reading with confidence 1.5 raises a validation error."""
    with pytest.raises(ValidationError, match="confidence"):
        Reading(label="x", severity=Severity.LOW, confidence=1.5)


def test_M00_T02_B2_finding_unknown_state() -> None:
    """M00-T02-B2: Finding with an unknown state raises a validation error."""
    data = examples.finding().model_dump(mode="json")
    data["state"] = "escalated"
    with pytest.raises(ValidationError, match="state"):
        Finding.model_validate(data)


def test_M00_T02_B3_endpoint_id_empty_file_path() -> None:
    """M00-T02-B3: endpoint_id with an empty file path raises ValueError."""
    with pytest.raises(ValueError, match="file_path"):
        endpoint_id("r", "", "search_orders", "tool")
    with pytest.raises(ValueError):
        endpoint_id("r", "src/a.py", "   ", "tool")


def test_schema_constants_match_lld() -> None:
    """Extra: attribute names exactly as in LLD "Span schema"; EventType values as planned."""
    lld = {
        "gen_ai.operation.name",
        "gen_ai.provider.name",
        "gen_ai.request.model",
        "gen_ai.response.model",
        "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens",
        "gen_ai.conversation.id",
        "gen_ai.tool.name",
        "gen_ai.tool.call.id",
        "telltale.endpoint.id",
        "telltale.session.source",
        "telltale.event.type",
        "telltale.usage.cache_read",
        "telltale.usage.cache_write",
        "telltale.input",
        "telltale.output",
        "telltale.redactions",
        "telltale.capture.layer",
        "telltale.repo.commit",
        "telltale.loop.step",
    }
    assert lld <= set(schema.ALL_ATTRIBUTES)
    assert [e.value for e in schema.EventType] == [
        "llm_call",
        "tool_call",
        "tool_result",
        "shell",
        "file_write",
        "file_read",
        "network",
        "handoff",
        "user_input",
    ]


def test_extra_fields_rejected() -> None:
    """Extra: contracts are strict; unknown fields fail instead of being silently dropped."""
    data = examples.span().model_dump(mode="json")
    data["surprise"] = 1
    with pytest.raises(ValidationError):
        type(examples.span()).model_validate(data)


def test_sensor_context_excludes_decide_client() -> None:
    """Extra: the decision client is never serialised."""
    ctx = examples.sensor_context()
    ctx.decide = object()
    assert "decide" not in json.loads(ctx.model_dump_json())


def test_schema_export_writes_every_model(tmp_path: Path) -> None:
    """Extra: `make schemas` writes one JSON schema per exported model (11 files)."""
    files = export(tmp_path)
    assert len(files) == len(EXPORTED_MODELS) == 11
    for f in files:
        assert json.loads(f.read_text())


def test_committed_schemas_are_current(tmp_path: Path) -> None:
    """Extra: core/schemas/ matches the models (run `make schemas` after model changes)."""
    committed = Path(__file__).resolve().parents[2] / "schemas"
    export(tmp_path)
    for f in tmp_path.iterdir():
        assert (committed / f.name).read_text() == f.read_text(), f"stale schema: {f.name}"
