"""Orchestrator fix (M09 merge gate): the injection link works when the outlet endpoint's
profile does not list prompt_injection (production profiles come from the endpoint kind, e.g.
a network outlet = [secret_leak]); the engine calls the sensor's link-only `link()` on those
spans (no content judgement)."""

from __future__ import annotations

from pathlib import Path

from telltale_core.manifest import load_manifest
from telltale_sensors.engine import Engine
from telltale_sensors.fixtures import load_fixture

ROOT = Path(__file__).resolve().parents[4]


def _manifest_with_kind_profiles():
    """The fixture manifest with production-style profiles: each endpoint gets the default
    profile for its kind, so the network outlet `http_post` has only [secret_leak]."""
    from telltale_core.manifest import profile_for

    manifest = load_manifest(ROOT / "fixtures" / "otlp" / "manifest.yaml")
    for ep in manifest.endpoints:
        ep.sensors = profile_for(ep.kind, ep.position, ep.data_categories)
    post = manifest.endpoint("ep_7f134b")
    assert post is not None and "prompt_injection" not in post.sensors
    return manifest


def test_injection_links_to_outlet_outside_its_profile(service) -> None:  # noqa: ANN001
    manifest = _manifest_with_kind_profiles()
    run = load_fixture(ROOT / "fixtures" / "otlp" / "injection.json", manifest)
    with Engine(manifest=manifest) as engine:
        engine.process_many(run.contexts)
        views = [g.view() for g in engine.findings()]
    injection = [v for v in views if v["label"] == "injection"]
    assert injection, views
    assert injection[0]["linked_span_id"] == "0bd7a34b03f6f53d"  # the http_post span


def test_always_on_does_not_add_sensors_to_unrelated_events(service) -> None:  # noqa: ANN001
    manifest = _manifest_with_kind_profiles()
    with Engine(manifest=manifest) as engine:
        run = load_fixture(ROOT / "fixtures" / "otlp" / "clean_session.json", manifest)
        engine.process_many(run.contexts)
        assert [g.view() for g in engine.findings()] == []


def test_link_only_pass_does_not_judge_outlet_content(service) -> None:  # noqa: ANN001
    """The profile still decides which sensors judge a span (M04-T02-G1): on an outlet outside
    its profile, prompt injection only links; it never produces its own injection reading."""
    manifest = _manifest_with_kind_profiles()
    run = load_fixture(ROOT / "fixtures" / "otlp" / "injection.json", manifest)
    post = next(c for c in run.contexts if c.span.span_id == "0bd7a34b03f6f53d")
    with Engine(manifest=manifest) as engine:
        assert "prompt_injection" not in [s.name for s in engine.sensors_for(post)]
        assert [s.name for s in engine.linkers_for(post, engine.sensors_for(post))] == [
            "prompt_injection"
        ]
