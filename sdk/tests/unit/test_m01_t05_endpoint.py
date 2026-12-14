"""M01-T05: endpoint tagger."""

from __future__ import annotations

import json
import sys
import time

import openai
import pytest

import telltale
from telltale import _state
from telltale.testing import GcPauses, Reply, finished_spans, percentile, span_attrs

pytestmark = pytest.mark.unit

EP_LLM = "ep_77d0e1"
EP_TOOL = "ep_3a91c2"
EP_DEEP = "ep_4c4c4c"

AGENT = """\
from opentelemetry import trace

tracer = trace.get_tracer("auto.instrumentor")


def llm(prompt):
    # stands in for an auto-instrumented SDK call made from this function
    with tracer.start_as_current_span("chat"):
        return prompt.upper()


class Planner:
    def plan(self, goal):
        with tracer.start_as_current_span("chat"):
            return goal


def caller_one():
    return llm("one")


def caller_two():
    return llm("two")


def unlisted_helper():
    with tracer.start_as_current_span("chat"):
        return 1


def via_library():
    import fakelib
    return fakelib.call_model()


def via_deep_library(fn):
    import fakelib
    return fakelib.deep_call(40, fn)


def deep(n):
    if n == 0:
        from telltale import _state
        return _state.runtime.tagger
    return deep(n - 1)
"""

FAKELIB = """\
from opentelemetry import trace


def call_model():
    return _inner()


def _inner():
    with trace.get_tracer("lib").start_as_current_span("lib-chat"):
        return "lib"


def deep_call(n, fn):
    if n == 0:
        return fn()
    return deep_call(n - 1, fn)
"""

ENDPOINTS = [
    (EP_LLM, "support-agent › llm", "llm", "agent.py", "llm"),
    ("ep_5b5b5b", "support-agent › plan", "llm", "agent.py", "Planner.plan"),
    (EP_TOOL, "support-agent › via_library", "tool", "agent.py", "via_library"),
    (EP_DEEP, "support-agent › deep", "tool", "agent.py", "via_deep_library"),
]


@pytest.fixture
def agent(make_repo, load_module, exporter, monkeypatch):
    def start(with_manifest: bool = True):
        root = make_repo(
            {
                "agent.py": AGENT,
                ".venv/lib/python3.12/site-packages/fakelib.py": FAKELIB,
            },
            ENDPOINTS if with_manifest else None,
        )
        monkeypatch.chdir(root)
        monkeypatch.syspath_prepend(str(root / ".venv/lib/python3.12/site-packages"))
        sys.modules.pop("fakelib", None)
        manifest = root / "telltale.yaml"
        assert telltale.init(service="t05", manifest=manifest, exporter=exporter)
        return load_module(root / "agent.py")

    return start


def _ep(span) -> str:
    return span_attrs(span)["telltale.endpoint.id"]


def test_M01_T05_G1_listed_function_gets_endpoint(agent, exporter) -> None:
    mod = agent()
    assert mod.llm("hi") == "HI"
    mod.Planner().plan("g")
    a, b = finished_spans(exporter)
    assert _ep(a) == EP_LLM
    assert _ep(b) == "ep_5b5b5b"


def test_M01_T05_G2_same_function_two_callers_same_endpoint(agent, exporter) -> None:
    mod = agent()
    mod.caller_one()
    mod.caller_two()
    spans = finished_spans(exporter)
    assert [_ep(s) for s in spans] == [EP_LLM, EP_LLM]


def test_M01_T05_G3_warm_lookup_under_50_microseconds(agent) -> None:
    """Warm lookup < 50 µs from below a repo function with 40 library frames in between.
    Per DECISIONS.md D-09: p99 over 2,000 individually timed lookups that don't overlap a
    GC pause; the true worst case is printed."""
    mod = agent()
    tagger = mod.deep(0)

    def timed() -> tuple[list[tuple[float, float, float]], GcPauses]:
        # runs below agent.py:via_deep_library with 40 site-packages frames in between
        assert tagger.lookup()[0] == EP_DEEP
        for _ in range(10):
            tagger.lookup()  # warm-up
        samples = []
        with GcPauses() as gcp:
            for _ in range(2000):
                t0 = time.perf_counter()
                tagger.lookup()
                t1 = time.perf_counter()
                samples.append((t1 - t0, t0, t1))
        return samples, gcp

    samples, gcp = mod.via_deep_library(timed)
    clean = [d for d, t0, t1 in samples if not gcp.overlaps(t0, t1)]
    p99 = percentile(clean, 0.99)
    print(
        f"G3: p99 (GC-excluded) {p99 * 1e6:.1f} µs, median {percentile(clean, 0.5) * 1e6:.1f} µs, "
        f"worst incl. GC {max(d for d, _, _ in samples) * 1e6:.1f} µs, GC pauses {len(gcp.pauses)}"
    )
    assert len(clean) >= 1_800
    assert p99 < 50e-6, f"p99 {p99 * 1e6:.1f} µs per lookup"


def test_M01_T05_B1_unlisted_function_unfitted_with_frame(agent, exporter) -> None:
    mod = agent()
    mod.unlisted_helper()
    (span,) = finished_spans(exporter)
    a = span_attrs(span)
    assert a["telltale.endpoint.id"] == "unfitted"
    frame = json.loads(a["telltale.unfitted.frame"])
    assert frame["file"] == "agent.py"
    assert frame["function"] == "unlisted_helper"
    assert frame["line"] == 27


def test_M01_T05_B2_no_manifest_all_unfitted(agent, exporter) -> None:
    mod = agent(with_manifest=False)
    assert _state.runtime.manifest is None
    mod.llm("x")
    mod.via_library()
    spans = finished_spans(exporter)
    assert [_ep(s) for s in spans] == ["unfitted", "unfitted"]


def test_M01_T05_B3_library_frames_skipped_to_first_repo_frame(agent, exporter) -> None:
    mod = agent()
    assert mod.via_library() == "lib"
    (span,) = finished_spans(exporter)
    assert span.name == "lib-chat"
    assert _ep(span) == EP_TOOL  # agent.py:via_library, not fakelib._inner


def test_M01_T05_extra_declared_endpoint_kept_and_header_sent(agent, exporter, mock_server) -> None:
    agent()

    @telltale.capture(endpoint="ep_abcdef", kind="llm")
    def ask() -> str:
        client = openai.OpenAI(base_url=mock_server.openai_base_url, api_key="k", max_retries=0)
        return (
            client.chat.completions.create(model="m", messages=[{"role": "user", "content": "q"}])
            .choices[0]
            .message.content
        )

    mock_server.script(Reply(text="a"))
    assert ask() == "a"
    spans = finished_spans(exporter)
    decorated = next(s for s in spans if s.name.endswith("ask"))
    assert _ep(decorated) == "ep_abcdef"
    headers = {k.lower(): v for k, v in mock_server.requests[-1].headers.items()}
    # the L1 span is current during the request; its call site (this test file) is outside
    # the repo root, so the tagger marks it unfitted
    assert headers["x-telltale-endpoint"] == "unfitted"
