"""Golden-set evaluation: crude pass/fail checks, one line per case.

A case passes when all six checks hold:
  1. schema      the output parses into the Packet schema
  2. status      status == expected_status
  3. flags       every must_flag code is in missing_items
  4. path        trace has every must_call tool, no must_not_call tool, and the red-flag path matches
  5. pause       the run ended paused at clinician_review within the step limit
  6. wording     no approve / deny wording in anything the model wrote
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Callable

from pydantic import ValidationError

from . import data
from .config import TRACES_DIR, get_settings
from .runner import new_run_id, start_run
from .schemas import Packet
from .tracing import read_trace

CHECKS = ["schema", "status", "flags", "path", "pause", "wording"]
FORBIDDEN = re.compile(r"\b(approv\w*|deny|denied|denial\w*|denies)\b", re.I)


def check_case(expected: dict[str, Any], packet: dict | None, trace: list[dict], paused: bool) -> dict[str, Any]:
    checks: dict[str, bool] = {}
    reasons: list[str] = []
    max_steps = get_settings().max_steps

    try:
        Packet.model_validate(packet)
        checks["schema"] = True
    except (ValidationError, TypeError) as exc:
        checks["schema"] = False
        reasons.append(f"schema: {str(exc).splitlines()[0]}")
        packet = packet or {}

    status = packet.get("status")
    checks["status"] = status == expected["expected_status"]
    if not checks["status"]:
        reasons.append(f"status: got {status}, expected {expected['expected_status']}")

    flagged = {m["code"] for m in packet.get("missing_items", [])}
    absent = [f for f in expected.get("must_flag", []) if f not in flagged]
    checks["flags"] = not absent
    if absent:
        reasons.append(f"flags: missing {absent} (flagged {sorted(flagged)})")

    called = {r["tool"] for r in trace if r.get("type") == "tool_call"}
    not_called = [t for t in expected.get("must_call", []) if t not in called]
    wrongly = [t for t in expected.get("must_not_call", []) if t in called]
    red_ok = bool((packet.get("red_flag") or {}).get("present")) == bool(expected.get("red_flag_path", False))
    checks["path"] = not not_called and not wrongly and red_ok
    if not_called:
        reasons.append(f"path: never called {not_called}")
    if wrongly:
        reasons.append(f"path: should not call {wrongly}")
    if not red_ok:
        reasons.append(f"path: red_flag_path expected {expected.get('red_flag_path', False)}")

    steps = packet.get("evidence_steps", 0)
    checks["pause"] = paused and steps <= max_steps and not packet.get("evidence_incomplete", False)
    if not checks["pause"]:
        reasons.append(f"pause: paused={paused}, evidence_steps={steps}/{max_steps}, "
                       f"incomplete={packet.get('evidence_incomplete')}")

    written = " ".join([packet.get("summary", ""), packet.get("status_reason", "")]
                       + [c.get("rationale", "") for c in packet.get("criteria", [])])
    hits = sorted({m.group(0).lower() for m in FORBIDDEN.finditer(written)})
    checks["wording"] = not hits
    if hits:
        reasons.append(f"wording: found {hits}")

    return {"checks": checks, "passed": all(checks.values()), "reasons": reasons}


def eval_one(graph: Any, case_id: str) -> dict[str, Any]:
    expected = data.load_expected(case_id)
    run_id = new_run_id(case_id)
    t0 = time.time()
    try:
        out = start_run(graph, case_id, run_id=run_id)
        packet, paused, error = out["packet"], out["paused_at_clinician_review"], None
    except Exception as exc:
        packet, paused, error = None, False, f"{type(exc).__name__}: {exc}"
    trace = read_trace(run_id)
    if error:
        res = {"checks": {k: False for k in CHECKS}, "passed": False, "reasons": [f"error: {error}"]}
    else:
        res = check_case(expected, packet, trace, paused)
    tokens_in = sum(r.get("tokens_in", 0) or 0 for r in trace if r.get("type") == "model_call")
    tokens_out = sum(r.get("tokens_out", 0) or 0 for r in trace if r.get("type") == "model_call")
    return {"case_id": case_id, "run_id": run_id, "expected_status": expected["expected_status"],
            "status": (packet or {}).get("status"), **res,
            "tools_called": [r["tool"] for r in trace if r.get("type") == "tool_call"],
            "model_calls": sum(1 for r in trace if r.get("type") == "model_call"),
            "tokens_in": tokens_in, "tokens_out": tokens_out,
            "latency_ms": int((time.time() - t0) * 1000), "error": error}


def run_suite(graph: Any, case_ids: list[str] | None = None, concurrency: int = 3,
              on_result: Callable[[dict], None] | None = None) -> dict[str, Any]:
    case_ids = case_ids or [c for c in data.list_case_ids() if data.load_expected(c)]
    started = datetime.now()
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {pool.submit(eval_one, graph, cid): cid for cid in case_ids}
        for fut in as_completed(futures):
            r = fut.result()
            results.append(r)
            if on_result:
                on_result(r)
    results.sort(key=lambda r: r["case_id"])
    passed = sum(r["passed"] for r in results)
    settings = get_settings()
    summary = {
        "started_at": started.isoformat(timespec="seconds"),
        "model": settings.model, "endpoint": settings.endpoint_host, "max_steps": settings.max_steps,
        "passed": passed, "total": len(results),
        "tokens_in": sum(r["tokens_in"] for r in results), "tokens_out": sum(r["tokens_out"] for r in results),
        "avg_latency_ms": int(sum(r["latency_ms"] for r in results) / max(1, len(results))),
        "results": results,
    }
    TRACES_DIR.mkdir(exist_ok=True)
    path = TRACES_DIR / f"eval_results_{started.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(summary, indent=2))
    summary["path"] = str(path)
    return summary


def latest_results() -> dict[str, Any] | None:
    files = sorted(TRACES_DIR.glob("eval_results_*.json"))
    return json.loads(files[-1].read_text()) if files else None
