"""M01-T07: sample agents, docs and overhead benchmark."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from telltale_core.canary import load_canaries
from telltale_core.normalize import otlp_attributes

pytestmark = pytest.mark.integration

SDK = Path(__file__).resolve().parents[2]
EXAMPLES = ["raw_openai_agent", "langgraph_agent", "custom_loop_agent"]


def _env(**extra: str) -> dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("TELLTALE", "OTEL_", "OPENAI_BASE_URL"))
    }
    env.update(extra)
    return env


def _run(example: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SDK / "examples" / f"{example}.py")],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _spans(path: Path) -> list[dict]:
    out = []
    for line in path.read_text().splitlines():
        for rs in json.loads(line)["resourceSpans"]:
            for ss in rs["scopeSpans"]:
                for s in ss["spans"]:
                    s["attrs"] = otlp_attributes(s.get("attributes", []))
                    out.append(s)
    return out


@pytest.mark.parametrize("example", EXAMPLES)
def test_M01_T07_G1_example_runs_offline_and_emits_spans(example, tmp_path) -> None:
    out = tmp_path / f"{example}.jsonl"
    proc = _run(
        example,
        _env(TELLTALE__SDK__EXPORTER="file", TELLTALE__SDK__EXPORT_PATH=str(out)),
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip()
    spans = _spans(out)
    assert spans
    raw = out.read_text()
    for value in load_canaries().values():
        assert value not in raw
    attrs = [s["attrs"] for s in spans]
    assert all("gen_ai.conversation.id" in a for a in attrs)
    assert any(a.get("telltale.event.type") == "llm_call" for a in attrs)
    assert any(a.get("telltale.event.type") == "tool_call" for a in attrs)
    assert any(a.get("telltale.endpoint.id", "").startswith("ep_") for a in attrs)
    if example == "langgraph_agent":
        assert {a["gen_ai.conversation.id"] for a in attrs} == {"t-demo"}
        assert any("[SECRET:aws_access_key:" in a.get("telltale.input", "") for a in attrs)
        handoffs = [a for a in attrs if a.get("telltale.event.type") == "handoff"]
        assert handoffs and not any("telltale.endpoint.id" in a for a in handoffs)
    if example == "custom_loop_agent":
        frames = [a["telltale.unfitted.frame"] for a in attrs if "telltale.unfitted.frame" in a]
        assert [json.loads(f)["function"] for f in frames] == ["ask_model"]
        inhouse = [a for a in attrs if a.get("telltale.endpoint.id") == "ep_89ae41"]
        assert inhouse and all(a["gen_ai.usage.input_tokens"] > 0 for a in inhouse)


def test_M01_T07_G2_benchmark_reports_p95_overhead() -> None:
    proc = subprocess.run(
        [sys.executable, str(SDK / "bench" / "overhead.py"), "--calls", "40", "--json"],
        env=_env(),
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result["overhead_p95_ms"] >= 0
    assert result["overhead_p95_ms"] < 5.0  # target from the plan briefing
    assert result["decorator_p95_us"] > 0
    text = subprocess.run(
        [sys.executable, str(SDK / "bench" / "overhead.py"), "--calls", "20"],
        env=_env(),
        capture_output=True,
        text=True,
        timeout=180,
    ).stdout
    assert re.search(r"^overhead p95 \.+ \d+\.\d ms per call$", text, re.M)


@pytest.mark.parametrize("example", EXAMPLES)
def test_M01_T07_B1_disabled_output_identical(example, tmp_path) -> None:
    out = tmp_path / "spans.jsonl"
    on = _run(example, _env(TELLTALE__SDK__EXPORTER="file", TELLTALE__SDK__EXPORT_PATH=str(out)))
    off = _run(
        example,
        _env(
            TELLTALE_ENABLED="false",
            TELLTALE__SDK__EXPORTER="file",
            TELLTALE__SDK__EXPORT_PATH=str(tmp_path / "off.jsonl"),
        ),
    )
    assert on.returncode == off.returncode == 0, (on.stderr, off.stderr)
    assert on.stdout == off.stdout
    assert out.exists() and not (tmp_path / "off.jsonl").exists()


def test_M01_T07_extra_readme_documents_public_api() -> None:
    import telltale

    readme = (SDK / "README.md").read_text()
    for name in telltale.__all__:
        assert name in readme, name
    for var in ("TELLTALE_ENABLED", "OTEL_EXPORTER_OTLP_ENDPOINT", "TELLTALE_SESSION_ID"):
        assert var in readme
