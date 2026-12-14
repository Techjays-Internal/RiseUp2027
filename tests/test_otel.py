"""The optional Langfuse exporter: off unless asked for, and never sends words unless transcripts are on."""

import base64
import logging
import sys

import pytest

from forkcast import otel
from forkcast.otel import CONTENT_VARS, configure_export, langfuse_target

KEYS = {
    "LANGFUSE_PUBLIC_KEY": "pk-lf-test",
    "LANGFUSE_SECRET_KEY": "sk-lf-test",
    "LANGFUSE_HOST": "http://localhost:3000/",
}


@pytest.fixture(autouse=True)
def _restore_content_vars(monkeypatch):
    for var in CONTENT_VARS:
        monkeypatch.delenv(var, raising=False)


class Recorder:
    def __init__(self):
        self.providers, self.targets = [], []

    def exporter(self, target):
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

        self.targets.append(target)
        return InMemorySpanExporter()

    def set_provider(self, provider):
        self.providers.append(provider)


def test_export_is_off_by_default_even_with_langfuse_keys_in_the_environment():
    rec = Recorder()
    assert configure_export(dict(KEYS), make_exporter=rec.exporter, set_provider=rec.set_provider) is None
    assert rec.providers == []


def test_asking_for_langfuse_without_its_settings_warns_and_stays_off(caplog):
    rec = Recorder()
    with caplog.at_level(logging.WARNING):
        on = configure_export(
            {"FORKCAST_TRACE_EXPORT": "langfuse"}, make_exporter=rec.exporter, set_provider=rec.set_provider
        )
    assert on is None and rec.providers == []
    assert "LANGFUSE_PUBLIC_KEY" in caplog.text and "sk-lf" not in caplog.text


def test_the_target_is_langfuses_otlp_endpoint_with_basic_auth():
    target = langfuse_target(KEYS)
    assert target.endpoint == "http://localhost:3000/api/public/otel/v1/traces"
    token = target.headers["Authorization"].removeprefix("Basic ")
    assert base64.b64decode(token).decode() == "pk-lf-test:sk-lf-test"


def test_turned_on_it_sets_a_provider_and_keeps_words_out_of_the_spans():
    rec = Recorder()
    env = {"FORKCAST_TRACE_EXPORT": "langfuse", **KEYS}
    on = configure_export(env, make_exporter=rec.exporter, set_provider=rec.set_provider)
    assert on == "Langfuse at http://localhost:3000"
    assert len(rec.providers) == 1 and rec.targets[0].endpoint.endswith("/api/public/otel/v1/traces")
    import os

    assert all(os.environ[v] == "false" for v in CONTENT_VARS)  # ADK elides prompts and replies


def test_with_transcripts_on_the_spans_may_carry_words():
    rec = Recorder()
    env = {"FORKCAST_TRACE_EXPORT": "langfuse", "FORKCAST_LOG_TRANSCRIPTS": "1", **KEYS}
    configure_export(env, make_exporter=rec.exporter, set_provider=rec.set_provider)
    import os

    assert all(os.environ[v] == "true" for v in CONTENT_VARS)


def test_without_the_optional_package_it_says_how_to_install_it(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "opentelemetry.exporter.otlp.proto.http.trace_exporter", None)
    rec = Recorder()
    with caplog.at_level(logging.WARNING):
        on = configure_export({"FORKCAST_TRACE_EXPORT": "langfuse", **KEYS}, set_provider=rec.set_provider)
    assert on is None and rec.providers == []
    assert "uv sync --extra langfuse" in caplog.text


def test_an_unknown_exporter_name_warns_and_stays_off(caplog):
    with caplog.at_level(logging.WARNING):
        assert configure_export({"FORKCAST_TRACE_EXPORT": "datadog", **KEYS}) is None
    assert "datadog" in caplog.text
    assert otel.EXPORT_VAR == "FORKCAST_TRACE_EXPORT"


def test_the_real_exporter_builds_when_the_extra_is_installed():
    pytest.importorskip("opentelemetry.exporter.otlp.proto.http.trace_exporter")
    rec = Recorder()
    on = configure_export({"FORKCAST_TRACE_EXPORT": "langfuse", **KEYS}, set_provider=rec.set_provider)
    assert on == "Langfuse at http://localhost:3000" and len(rec.providers) == 1
    rec.providers[0].shutdown()
