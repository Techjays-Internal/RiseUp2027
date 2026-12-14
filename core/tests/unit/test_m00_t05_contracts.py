"""M00-T05 — Storage DDL, API contract, decision API contract."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from openapi_spec_validator import validate

from telltale_core import examples
from telltale_core.contract import (
    DECIDE,
    OPENAPI,
    ContractError,
    assert_matches_openapi,
    load_spec,
    validator_for,
)

CORE = Path(__file__).resolve().parents[2]
SCHEMA_SQL = CORE / "sql" / "schema.sql"
TABLES = {
    "scans",
    "endpoints",
    "endpoint_name_history",
    "sessions",
    "spans",
    "payloads",
    "readings",
    "findings",
    "demo_jobs",
}


def _tables(con: duckdb.DuckDBPyConnection) -> set[str]:
    rows = con.execute("SELECT table_name FROM information_schema.tables").fetchall()
    return {r[0] for r in rows}


def test_M00_T05_G1_schema_applies_to_empty_db(tmp_path: Path) -> None:
    """M00-T05-G1: schema.sql applies cleanly to an empty DuckDB file."""
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    con.execute(SCHEMA_SQL.read_text())
    assert _tables(con) == TABLES


def test_M00_T05_B1_schema_idempotent(tmp_path: Path) -> None:
    """M00-T05-B1: applying schema.sql twice is idempotent."""
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    con.execute(SCHEMA_SQL.read_text())
    con.execute("INSERT INTO sessions (session_id, source, started_at) VALUES ('s', 'x', now())")
    con.execute(SCHEMA_SQL.read_text())
    assert _tables(con) == TABLES
    assert con.execute("SELECT count(*) FROM sessions").fetchone() == (1,)


def test_schema_columns_cover_core_models(tmp_path: Path) -> None:
    """Extra: storage columns cover the core record models (spans/sessions/payloads/endpoints)."""
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    con.execute(SCHEMA_SQL.read_text())

    def cols(table: str) -> set[str]:
        return {r[1] for r in con.execute(f"PRAGMA table_info('{table}')").fetchall()}

    assert set(type(examples.span()).model_fields) - {"attributes"} <= cols("spans")
    assert set(type(examples.session()).model_fields) <= cols("sessions")
    assert set(type(examples.payload()).model_fields) <= cols("payloads")
    assert set(type(examples.endpoint()).model_fields) <= cols("endpoints")
    finding_cols = cols("findings")
    assert set(type(examples.finding()).model_fields) - {"text"} <= finding_cols
    assert "text_json" in finding_cols


def test_schema_rejects_bad_enum(tmp_path: Path) -> None:
    """Extra: CHECK constraints reject unknown enum values."""
    con = duckdb.connect(str(tmp_path / "t.duckdb"))
    con.execute(SCHEMA_SQL.read_text())
    with pytest.raises(duckdb.ConstraintException):
        con.execute(
            "INSERT INTO findings (finding_id, sensor, label, group_key, session_id, severity,"
            " confidence, state) VALUES ('f', 's', 'l', 'g', 'x', 'critical', 0.5, 'needs_review')"
        )


@pytest.mark.parametrize("spec", [OPENAPI, DECIDE], ids=["openapi", "decide"])
def test_M00_T05_G2_specs_valid_openapi_31(spec: Path) -> None:
    """M00-T05-G2: openapi.yaml (and decide.yaml) validate as OpenAPI 3.1."""
    doc = load_spec(str(spec))
    assert doc["openapi"].startswith("3.1")
    validate(doc)


def _examples(spec_path: Path):
    spec = load_spec(str(spec_path))
    for path, item in spec["paths"].items():
        for method, op in item.items():
            for status, resp in op.get("responses", {}).items():
                if "$ref" in resp:
                    resp = spec["components"]["responses"][resp["$ref"].rsplit("/", 1)[1]]
                body = resp.get("content", {}).get("application/json")
                if body and "example" in body:
                    yield f"{method.upper()} {path} {status}", body["schema"], body["example"]


@pytest.mark.parametrize("spec", [OPENAPI, DECIDE], ids=["openapi", "decide"])
def test_M00_T05_G3_examples_validate(spec: Path) -> None:
    """M00-T05-G3: example responses in the spec validate against their schemas."""
    checked = 0
    for name, schema, example in _examples(spec):
        errors = list(validator_for(schema, spec).iter_errors(example))
        assert not errors, f"{name}: {errors[0].message}"
        checked += 1
    assert checked >= (15 if spec == OPENAPI else 3)


def test_M00_T05_B2_missing_required_field_fails() -> None:
    """M00-T05-B2: a response missing a required field fails assert_matches_openapi."""
    good = {"accepted": 3, "duplicates": 0, "rejected": 0}
    assert_matches_openapi(good, "/ingest/otlp", "post")
    with pytest.raises(ContractError, match="'accepted' is a required property"):
        assert_matches_openapi({"duplicates": 0}, "/ingest/otlp", "post")

    finding = examples.finding().model_dump(mode="json")
    assert_matches_openapi(
        {"items": [finding], "total": 1, "limit": 50, "offset": 0}, "/api/findings"
    )
    del finding["severity"]
    with pytest.raises(ContractError, match="severity"):
        assert_matches_openapi(
            {"items": [finding], "total": 1, "limit": 50, "offset": 0}, "/api/findings"
        )


def test_contract_helper_matches_concrete_paths_and_response_objects() -> None:
    """Extra: concrete paths map to templates; response objects with status_code work."""

    class FakeResponse:
        status_code = 404

        def json(self) -> dict:
            return {"error": "not_found", "detail": "finding fd_9 not found"}

    assert_matches_openapi(FakeResponse(), "/api/findings/fd_9")
    with pytest.raises(ContractError, match="path not in contract"):
        assert_matches_openapi({}, "/api/nope")
    with pytest.raises(ContractError, match="status 418"):
        assert_matches_openapi({}, "/api/overview", status=418)


def test_core_models_validate_against_api_components() -> None:
    """Extra: core model JSON (examples) is accepted by the matching API components."""
    pairs = {
        "Finding": examples.finding(),
        "Reading": examples.reading(),
        "Session": examples.session(),
        "Span": examples.span(),
        "Payload": examples.payload(),
        "Endpoint": examples.endpoint(),
        "ScanReport": examples.scan_report(),
        "AgentReport": examples.agent_report(),
    }
    for component, model in pairs.items():
        schema = {"$ref": f"#/components/schemas/{component}"}
        errors = list(validator_for(schema).iter_errors(model.model_dump(mode="json")))
        assert not errors, f"{component}: {errors[0].message}"
        props = load_spec(str(OPENAPI))["components"]["schemas"][component]["properties"]
        assert set(type(model).model_fields) <= set(props), component


def test_decide_contract_example_request() -> None:
    """Extra: decide.yaml response helper works for the decision service."""
    body = {
        "label": "injection",
        "probability": 0.97,
        "labels": {"injection": 0.97, "clean": 0.03},
        "model_version": "laya-base",
        "fallback": False,
    }
    assert_matches_openapi(body, "/v1/decide", "post", spec_path=DECIDE)
    with pytest.raises(ContractError):
        assert_matches_openapi({**body, "probability": 1.4}, "/v1/decide", "post", spec_path=DECIDE)
