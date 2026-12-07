"""Scan reports for the dashboard's real-server e2e (M10-T07) and `make demo-M10`.

Prints a JSON list of ScanReports that the e2e loader POSTs to ``/api/scans/import`` before
replaying ``fixtures/otlp``. Importing a scan is how endpoints reach the server in production
(a scan syncs its endpoints into storage), so this registers the fixture manifest's endpoints
exactly as M09's own fixture test does (``profile_for`` sensor profiles), plus:

* a succeeded full scan (coverage 0% → 92%) with the instrumentation patch,
* a diff scan that needed a human (target test failed after the patch, 3 attempts),
* the unfitted fixture's endpoint (ep_8650a4, seen at runtime with no manifest entry) with
  status ``unfitted``: the server doesn't list runtime-unfitted endpoints yet (contract
  request R7 in docs/progress/M10.md), so the seed records it the way a targeted scan would.

Validated with ``telltale_core.models.ScanReport`` so a contract change breaks the seed loudly.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from telltale_core.manifest import load_manifest, profile_for
from telltale_core.models import (
    AgentAction,
    AgentFinding,
    AgentReport,
    EndpointRecord,
    EndpointStatus,
    FilePatch,
    NameSource,
    ScanReport,
    VerifyReport,
)

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "fixtures" / "otlp" / "manifest.yaml"

FULL_PATCH = """--- a/agent/coder.py
+++ b/agent/coder.py
@@ -1,8 +1,11 @@
+import telltale
 import subprocess

+telltale.init()

-def shell(cmd):
+@telltale.capture(endpoint="ep_2b3389")
+def shell(cmd: str):
     return subprocess.run(cmd, shell=True, capture_output=True, text=True)


"""

DIFF_PATCH = """--- a/agent/orders.py
+++ b/agent/orders.py
@@ -1,5 +1,7 @@
+import telltale
 import httpx


+@telltale.capture(endpoint="ep_5282af")
 def search_orders(customer_id):
     return httpx.get(URL, params={"c": customer_id}).json()
"""

FAILURE = "tests: tests/test_orders.py::test_total failed after the patch (passes on baseline)"


def _at(minute: int, day: int = 1) -> datetime:
    return datetime(2026, 12, day, 8, minute, tzinfo=UTC)


def endpoints() -> list[EndpointRecord]:
    manifest = load_manifest(MANIFEST)
    out = [
        EndpointRecord(
            endpoint_id=ep.id,
            repo_id=manifest.repo,
            name=ep.name,
            description=ep.description,
            position=ep.position,
            kind=ep.kind,
            layer=ep.layer,
            data_categories=ep.data_categories,
            sensor_profile=ep.sensors or profile_for(ep.kind, ep.position, ep.data_categories),
            name_source=NameSource.LLM,
            first_seen_scan="sc_e2e_full",
        )
        for ep in manifest.endpoints
    ]
    out.append(
        EndpointRecord(
            endpoint_id="ep_8650a4",
            repo_id="custom-agent",
            name="custom-agent › llm",
            description="Model call seen at runtime with no manifest entry",
            position="outlet",
            kind="llm",
            file="utils/llm.py",
            symbol="ask",
            layer="L0",
            sensor_profile=profile_for("llm", "outlet"),
            name_source=NameSource.RUNTIME,
            status=EndpointStatus.UNFITTED,
        )
    )
    return out


def reports() -> list[ScanReport]:
    eps = endpoints()
    nodes = ["snapshot", "discover", "aggregate", "naming", "plan", "patch", "verify", "write"]
    full = ScanReport(
        scan_id="sc_e2e_full",
        repo_id="telltale-fixtures",
        commit_sha="a3f9c2e81d",
        type="full",
        status="succeeded",
        started_at=_at(50, day=1),
        finished_at=_at(52, day=1),
        branch="telltale/instrument-sc_e2e_full",
        coverage_before=0.0,
        coverage_after=0.92,
        endpoints=eps,
        patches=[FilePatch(file="agent/coder.py", added_lines=4, removed_lines=1, diff=FULL_PATCH)],
        verify=VerifyReport(
            ast_ok=True,
            tests_passed=12,
            tests_total=12,
            smoke_spans=9,
            session_ok=True,
            endpoints_matched=11,
            endpoints_expected=11,
            passed=True,
        ),
        gaps=["custom-agent utils/llm.py:ask: called through a dynamic dispatch, not decorated"],
        agent_reports=[
            AgentReport(
                agent=a,
                findings=[AgentFinding(kind="tool", file="agent/coder.py", line=4, symbol="shell")]
                if a == "discover"
                else [],
                actions=[AgentAction(action="decorate", reason="shell tool", file="agent/coder.py")]
                if a in ("plan", "patch")
                else [],
                tokens_in=900 if a == "naming" else 0,
                tokens_out=80 if a == "naming" else 0,
                cost_usd=0.0039 if a == "naming" else 0.0,
            )
            for a in nodes
        ],
        tokens_in=900,
        tokens_out=80,
        cost_usd=0.0039,
    )
    needs_human = ScanReport(
        scan_id="sc_e2e_diff",
        repo_id="telltale-fixtures",
        commit_sha="b71e04d2aa",
        type="diff",
        status="needs_human",
        started_at=_at(10, day=2),
        finished_at=_at(11, day=2),
        coverage_before=0.92,
        coverage_after=0.92,
        patches=[
            FilePatch(file="agent/orders.py", added_lines=2, removed_lines=0, diff=DIFF_PATCH)
        ],
        verify=VerifyReport(
            ast_ok=True,
            tests_passed=11,
            tests_total=12,
            smoke_spans=4,
            session_ok=True,
            endpoints_matched=11,
            endpoints_expected=11,
            attempts=3,
            passed=False,
            failures=[FAILURE],
        ),
        agent_reports=[
            AgentReport(agent=a, errors=[FAILURE] if a == "verify" else []) for a in nodes[:-1]
        ],
    )
    return [full, needs_human]


if __name__ == "__main__":
    print(json.dumps([r.model_dump(mode="json") for r in reports()]))
