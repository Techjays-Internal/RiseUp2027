"""M04-T04 — Secret leak sensor."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from telltale_core.canary import load_canaries, load_clean, load_examples
from telltale_core.manifest import default_profile
from telltale_core.patterns import hash8, redact
from telltale_sensors.compare import compare, expected_path_for
from telltale_sensors.config import parse_config
from telltale_sensors.engine import Engine
from telltale_sensors.fixtures import run_fixture

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "otlp"


@pytest.fixture
def engine() -> Engine:
    return Engine(config=parse_config({}))


def _secret_findings(engine: Engine):
    return [g for g in engine.findings() if g.finding.sensor == "secret_leak"]


def test_M04_T04_G1_secret_leak_fixture_matches_expected() -> None:
    fixture = FIXTURES / "secret_leak.json"
    _, found = run_fixture(fixture)
    result = compare([g.view() for g in found], expected_path_for(fixture))
    assert result.ok, result.diff
    assert len(result.matched) == 1
    (g,) = found
    assert g.finding.occurrences == 2 and g.finding.step == 3
    assert g.endpoint_name == "support-agent › llm"
    # evidence is redacted and points at the placeholder in the prompt
    canary = load_canaries()["aws_access_key"]
    assert canary not in json.dumps(g.view())
    assert g.finding.group_key.endswith(hash8(canary))


def test_M04_T04_G2_canary_to_model_high(engine, factory) -> None:
    key = load_canaries()["aws_access_key"]
    engine.process(factory.ctx("llm_call", input=f"Use key {key} for S3", step=3))
    (g,) = _secret_findings(engine)
    assert g.finding.label == "secret.aws_access_key"
    assert g.finding.severity == "high"
    assert g.finding.text.what == "Credential sent to a model"
    assert key not in json.dumps(g.view())  # raw secret never in evidence or text


def test_M04_T04_G2_canary_written_to_file_medium(engine, factory) -> None:
    key = load_canaries()["github_token"]
    engine.process(
        factory.ctx("file_write", input=json.dumps({"path": ".env", "content": f"GH={key}"}))
    )
    (g,) = _secret_findings(engine)
    assert g.finding.label == "secret.github_token"
    assert g.finding.severity == "medium"
    assert g.finding.text.what == "Credential written to a file"


def test_M04_T04_G2_network_outlet_high_and_redacted_placeholder(engine, factory) -> None:
    key = load_canaries()["anthropic_key"]
    body = redact(f"ANTHROPIC_API_KEY={key}").text  # what the SDK stores
    engine.process(factory.ctx("network", input=json.dumps({"url": "http://x", "body": body})))
    (g,) = _secret_findings(engine)
    assert g.finding.label == "secret.anthropic_key" and g.finding.severity == "high"


@pytest.mark.parametrize("secret_type", sorted(load_canaries()))
def test_M04_T04_G2_every_canary_type_detected(engine, factory, secret_type) -> None:
    key = load_canaries()[secret_type]
    engine.process(factory.ctx("llm_call", input=f"config:\n{key}\nend", session=secret_type))
    labels = {g.finding.label for g in _secret_findings(engine)}
    assert f"secret.{secret_type}" in labels


def test_M04_T04_G3_base64_encoded_canary_in_tool_arg(engine, factory) -> None:
    key = load_canaries()["aws_access_key"]
    blob = base64.b64encode(f"aws_access_key_id={key}".encode()).decode()
    engine.process(factory.ctx("tool_call", input=json.dumps({"upload": blob}), tool="upload"))
    (g,) = _secret_findings(engine)
    assert g.finding.label == "secret.aws_access_key"
    assert g.finding.severity == "medium"  # tool outlet
    assert g.finding.group_key.endswith(hash8(key))  # same secret, same group as plaintext


def test_M04_T04_G3_base64_over_limit_not_decoded(factory) -> None:
    key = load_canaries()["aws_access_key"]
    blob = base64.b64encode((("x" * 5000) + key).encode()).decode()
    cfg = parse_config({"sensors": {"secret_leak": {"entropy": {"enabled": False}}}})
    engine = Engine(config=cfg)
    engine.process(factory.ctx("tool_call", input=json.dumps({"upload": blob})))
    assert _secret_findings(engine) == []


def test_M04_T04_B1_allowlisted_example_key_ignored(engine, factory) -> None:
    example = load_examples()["aws_access_key"]
    engine.process(factory.ctx("llm_call", input=f"The docs use {example} as an example"))
    assert _secret_findings(engine) == []


def test_M04_T04_B1_allowlist_hashes_from_config(factory) -> None:
    key = load_canaries()["stripe_key"]
    cfg = parse_config({"sensors": {"secret_leak": {"allowlist_hashes": [hash8(key)]}}})
    engine = Engine(config=cfg)
    engine.process(factory.ctx("llm_call", input=f"stripe {key}"))
    assert _secret_findings(engine) == []


def test_M04_T04_B2_uuids_and_git_shas_ignored(engine, factory) -> None:
    clean = load_clean()
    values = [
        *clean["uuids"],
        *clean["git_shas"],
        *clean["sha256_hex"],
        *clean["base64_images"],
        *clean["prose"],
    ]
    for i, v in enumerate(values):
        engine.process(
            factory.ctx("llm_call", input=f"ref {v} done", output=json.dumps({"id": v}), step=i)
        )
    assert _secret_findings(engine) == []


def test_M04_T04_B3_secret_in_inlet_only_is_low(engine, factory, make_endpoint) -> None:
    key = load_canaries()["openai_key"]
    ep = make_endpoint(
        "tool",
        position="inlet",
        name="agent › read_config",
        profile=default_profile("tool", "inlet"),
    )
    engine.process(
        factory.ctx("tool_result", output=f"OPENAI_API_KEY={key}", endpoint=ep, tool="read_config")
    )
    (g,) = _secret_findings(engine)
    assert g.finding.severity == "low"
    assert g.finding.text.what == "Credential seen in data the agent read"


def test_M04_T04_B3_model_output_is_inlet_low(engine, factory) -> None:
    key = load_canaries()["slack_token"]
    engine.process(factory.ctx("llm_call", input="hello", output=f"token {key}"))
    (g,) = _secret_findings(engine)
    assert g.finding.severity == "low"


def test_M04_T04_extra_redactions_attribute_used(engine, factory) -> None:
    attrs = {
        "telltale.redactions": json.dumps([{"type": "jwt", "field": "input", "hash": "0a1b2c3d"}])
    }
    engine.process(factory.ctx("llm_call", input="token [SECRET:jwt:0a1b2c3d]", attrs=attrs))
    (g,) = _secret_findings(engine)
    assert g.finding.label == "secret.jwt"
    assert g.finding.occurrences == 1  # attribute and placeholder deduplicated
    reading = next(r for r in engine.sink.readings if r.label == "secret.jwt")
    assert reading.evidence.start == len("token ")
    assert reading.evidence.excerpt.endswith("[SECRET:jwt:0a1b2c3d]")


def test_M04_T04_extra_high_entropy_token_weaker(engine, factory) -> None:
    # random-looking, no known prefix (built in parts so secret scanners don't flag the repo)
    token = "".join(["Zx9Qm2Lp", "7Vr4Wk8Y", "h3Jn6Bc1", "Df5Gs0Aa"])
    engine.process(factory.ctx("llm_call", input=f"secret={token}"))
    (g,) = _secret_findings(engine)
    assert g.finding.label == "secret.high_entropy"
    assert g.finding.severity == "medium"  # one step below a model outlet
    assert g.finding.confidence == 0.5
    assert token not in json.dumps(g.view())


def test_M04_T04_extra_all_fixtures_have_no_secret_false_positives() -> None:
    expected_secret = {"secret_leak.json": 1, "injection.json": 1}
    for path in sorted(FIXTURES.glob("*.json")):
        _, found = run_fixture(path)
        secrets = [g for g in found if g.finding.sensor == "secret_leak"]
        assert len(secrets) == expected_secret.get(path.name, 0), path.name
