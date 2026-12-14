"""M14-T05 (performance part) — benchmark report covers all 9 measures."""

from __future__ import annotations

import inspect

import pytest

from telltale_evals.runner import load_targets
from telltale_evals.suites import perf, scanner

# technical doc "Performance targets": the 9 measures → target key → suite function
MEASURES = {
    "SDK overhead per call": ("perf.sdk_overhead_p95_ms", perf.perf_bench),
    "Proxy overhead per model call": ("perf.proxy_overhead_p95_ms", perf.perf_bench),
    "Call to rule finding on the dashboard": ("perf.call_to_alert_ms", perf.perf_bench),
    "Decision model per question": ("perf.decision_ms_per_question", perf.perf_bench),
    "Ingest throughput": ("perf.ingest_spans_per_s", perf.perf_bench),
    "Full scan, ~200 Python files": ("perf.full_scan_s", scanner.scanner_fullscan),
    "Diff scan, 1-10 changed files": ("perf.diff_scan_s", scanner.scanner_diff),
    "Storage growth": ("perf.storage_bytes_per_span", perf.perf_bench),
    "Telltale's own token cost per full scan": ("perf.scan_cost_usd", scanner.scanner_naming),
}


def test_M14_T05_G2_benchmark_report_covers_all_9_measures() -> None:
    targets = load_targets()
    assert len(MEASURES) == 9
    for measure, (key, fn) in MEASURES.items():
        assert key in targets, measure
        assert f'target="{key}"' in inspect.getsource(fn), f"{measure}: {fn.__name__} misses {key}"


def test_M14_T05_extra_uniquify_gives_fresh_ids_and_sessions() -> None:
    doc = {
        "resourceSpans": [
            {
                "scopeSpans": [
                    {
                        "spans": [
                            {
                                "traceId": "a" * 32,
                                "spanId": "b" * 16,
                                "parentSpanId": "",
                                "attributes": [
                                    {
                                        "key": "gen_ai.conversation.id",
                                        "value": {"stringValue": "s1"},
                                    }
                                ],
                            }
                        ]
                    }
                ]
            }
        ]
    }
    a, sa = perf._uniquify(doc, "r1")
    b, sb = perf._uniquify(doc, "r2")
    span_a = a["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    span_b = b["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    assert span_a["spanId"] != span_b["spanId"] and len(span_a["spanId"]) == 16
    assert sa == {"s1-r1"} and sb == {"s1-r2"}
    assert span_a["parentSpanId"] == ""


@pytest.mark.slow
def test_M14_T05_extra_call_to_alert_under_5s_with_model() -> None:
    """Quick live benchmark (slow marker): the headline D-14 number stays under target."""
    from telltale_evals.suite import EvalContext

    res = perf.perf_bench(EvalContext(fast=True))
    rows = {m.name: m for m in res.metrics}
    p95 = rows["call → alert latency p95 (server: POST → SSE finding.new)"].value
    assert p95 is not None and p95 < 5000
