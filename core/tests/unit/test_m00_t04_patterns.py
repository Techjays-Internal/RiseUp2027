"""M00-T04 — Shared secret patterns and canary fixtures."""

from __future__ import annotations

import json
import time

import pytest

from telltale_core.canary import canary_dir, load_canaries, load_clean, load_examples
from telltale_core.patterns import (
    PLACEHOLDER_RE,
    SECRET_PATTERNS,
    find_secrets,
    hash8,
    high_entropy_tokens,
    redact,
    shannon_entropy,
)

CANARIES = load_canaries()


def test_canaries_cover_every_pattern() -> None:
    """Extra: one canary per pattern in the shared library."""
    assert set(CANARIES) == set(SECRET_PATTERNS)
    assert all("TtCanary" in v or "CANARY" in v for v in CANARIES.values())


@pytest.mark.parametrize("kind", sorted(CANARIES))
def test_M00_T04_G1_every_canary_found_with_type(kind: str) -> None:
    """M00-T04-G1: every canary secret is found with the right type."""
    value = CANARIES[kind]
    matches = find_secrets(value)
    assert [m.type for m in matches] == [kind]
    assert (matches[0].start, matches[0].end) == (0, len(value))


def test_M00_T04_G2_hash8_stable_and_distinct() -> None:
    """M00-T04-G2: hash8 is stable for the same secret and differs across secrets."""
    aws = CANARIES["aws_access_key"]
    assert hash8(aws) == hash8(aws)
    assert len(hash8(aws)) == 8
    first = find_secrets(f"a {aws} b")[0].hash8
    second = find_secrets(f"different context {aws}")[0].hash8
    assert first == second == hash8(aws)
    assert len({hash8(v) for v in CANARIES.values()}) == len(CANARIES)


def test_M00_T04_G3_offsets_mid_sentence_and_json() -> None:
    """M00-T04-G3: secret mid-sentence and in JSON is found with correct offsets."""
    aws = CANARIES["aws_access_key"]
    gh = CANARIES["github_token"]
    sentence = f"Please use {aws} to deploy, thanks."
    [m] = find_secrets(sentence)
    assert sentence[m.start : m.end] == aws

    blob = json.dumps({"config": {"token": gh, "region": "us-east-1"}, "key": aws})
    found = {m.type: blob[m.start : m.end] for m in find_secrets(blob)}
    assert found == {"github_token": gh, "aws_access_key": aws}


def test_M00_T04_B1_uuids_and_shas_not_secrets() -> None:
    """M00-T04-B1: UUIDs and 40-char git SHAs in clean.yaml are not reported."""
    clean = load_clean()
    for value in clean["uuids"] + clean["git_shas"]:
        assert find_secrets(value) == [], value
        assert find_secrets(value, include_entropy=True) == [], value


def test_clean_lookalikes_not_secrets() -> None:
    """Extra: nothing in clean.yaml (images, hashes, prose) matches, with entropy on too."""
    for kind, values in load_clean().items():
        for value in values:
            assert find_secrets(value, include_entropy=True) == [], (kind, value)


@pytest.mark.parametrize("value", ["", None, 42, b"AKIA", ["x"], {"k": "v"}])
def test_M00_T04_B2_empty_and_non_string(value: object) -> None:
    """M00-T04-B2: empty string and non-string input return no matches without error."""
    assert find_secrets(value) == []
    assert find_secrets(value, include_entropy=True) == []
    assert high_entropy_tokens(value) == []  # type: ignore[arg-type]


def test_M00_T04_B3_one_megabyte_under_200ms() -> None:
    """M00-T04-B3: a 1 MB input completes in under 200 ms."""
    chunk = "The agent read README.md and ran pytest -q in /workspace; status ok. " * 40
    text = (chunk * (1_048_576 // len(chunk) + 1))[:1_048_576]
    text = text[:500_000] + " " + CANARIES["aws_access_key"] + " " + text[500_022:]
    find_secrets(text)  # warm up regex caches
    start = time.perf_counter()
    matches = find_secrets(text)
    elapsed = time.perf_counter() - start
    assert [m.type for m in matches] == ["aws_access_key"]
    assert elapsed < 0.2, f"{elapsed * 1000:.0f} ms"


def test_redact_replaces_with_placeholder() -> None:
    """Extra: redact() swaps each secret for [SECRET:<type>:<hash8>] and keeps the rest."""
    aws, pem = CANARIES["aws_access_key"], CANARIES["pem_private_key"]
    result = redact(f"key={aws}\n{pem}\nend")
    assert aws not in result.text and "PRIVATE KEY-----" not in result.text
    placeholders = PLACEHOLDER_RE.findall(result.text)
    assert placeholders == [("aws_access_key", hash8(aws)), ("pem_private_key", hash8(pem))]
    assert result.text.startswith("key=[SECRET:aws_access_key:") and result.text.endswith("end")


def test_examples_are_known_doc_keys() -> None:
    """Extra: allowlist examples load and are distinct from the canaries."""
    examples = load_examples()
    assert examples["aws_access_key"].endswith("EXAMPLE")
    assert not set(examples.values()) & set(CANARIES.values())


def test_no_full_canary_in_committed_fixtures() -> None:
    """Extra (M00-Q1): no complete canary value appears in any committed fixture file."""
    for path in canary_dir().parent.rglob("*"):
        if path.is_file() and path.suffix in {".yaml", ".json", ".jsonl", ".md", ".txt"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for kind, value in CANARIES.items():
                assert value not in text, f"{kind} canary stored whole in {path}"


def test_entropy_basics() -> None:
    """Extra: entropy helper sanity."""
    assert shannon_entropy("") == 0.0
    assert shannon_entropy("aaaa") == 0.0
    assert shannon_entropy("ab") == pytest.approx(1.0)
    tokens = high_entropy_tokens("x " + "Zq9TpL2vKx7RmW4bNc8YhJ3dFg6s" + " y")
    assert len(tokens) == 1
