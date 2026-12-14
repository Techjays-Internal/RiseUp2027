"""Print a run's trace step by step (W01-T03).

Reads either file format:

* a raw-loop trace (``raw_loop.py --trace FILE``): one JSON object per step event;
* a Telltale self-trace span file (``TELLTALE__SDK__EXPORTER=file``): OTLP-JSON lines with
  the scanner's LangGraph node spans and its ``chat <model>`` LLM spans.

    uv run python examples/raw_loop/show_trace.py FILE
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _attr(value: dict[str, Any]) -> Any:
    return next(iter(value.values()), None)


def _short(value: Any, limit: int = 90) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def otlp_rows(records: list[dict[str, Any]]) -> list[str]:
    spans = []
    for rec in records:
        for rs in rec.get("resourceSpans", []):
            for ss in rs.get("scopeSpans", []):
                spans.extend(ss.get("spans", []))
    spans.sort(key=lambda s: int(s["startTimeUnixNano"]))
    t0 = int(spans[0]["startTimeUnixNano"]) if spans else 0
    rows = [
        f"{'start ms':>9} {'dur ms':>8}  {'step':<24} {'tokens in/out':>14} {'cost $':>8}  detail"
    ]
    for s in spans:
        a = {x["key"]: _attr(x["value"]) for x in s.get("attributes", [])}
        start = (int(s["startTimeUnixNano"]) - t0) / 1e6
        dur = (int(s["endTimeUnixNano"]) - int(s["startTimeUnixNano"])) / 1e6
        tok, cost, detail = "", "", ""
        if "gen_ai.usage.input_tokens" in a:  # an LLM call made through telltale_core.llm
            tok = f"{a['gen_ai.usage.input_tokens']}/{a.get('gen_ai.usage.output_tokens', '?')}"
            cost = f"{float(a.get('telltale.cost_usd') or 0):.4f}"
            detail = f"llm call ({a.get('gen_ai.provider.name', '?')})"
        try:  # a LangGraph node: its AgentReport says what it did
            out = json.loads(a.get("telltale.output") or "{}")
            for rep in out.get("agent_reports", []) if isinstance(out, dict) else []:
                acts = [x.get("reason") or x.get("action") for x in rep.get("actions", [])]
                found = len(rep.get("findings", []))
                detail = _short("; ".join([f"{found} findings", *(str(x) for x in acts[:2])]))
                if rep.get("tokens_in") or rep.get("tokens_out"):
                    tok = f"{rep.get('tokens_in', 0)}/{rep.get('tokens_out', 0)}"
                    cost = f"{float(rep.get('cost_usd') or 0):.4f}"
        except (TypeError, ValueError):
            pass
        rows.append(f"{start:9.1f} {dur:8.1f}  {s['name'][:24]:<24} {tok:>14} {cost:>8}  {detail}")
    return rows


def raw_loop_rows(records: list[dict[str, Any]]) -> list[str]:
    rows = []
    for r in records:
        if r["type"] == "model_call":
            tok = f"{r.get('tokens_in')}/{r.get('tokens_out')}"
            rows.append(
                f"step {r['step']} model  {r['latency_ms']:>8.1f} ms  tokens {tok}"
                f"  ${r.get('cost_usd') or 0:.4f}  -> {_short(r['reply'], 70)}"
            )
        elif r["type"] == "tool_call":
            rows.append(f"step {r['step']} tool   {r['latency_ms']:>8.1f} ms  {r['tool']}: "
                        f"{_short(r['result'], 80)}")  # fmt: skip
        else:
            rows.append(f"step {r['step']} stop   {r.get('reason')} {r.get('error', '')}".rstrip())
    return rows


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    lines = Path(args[0]).read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines if line.strip()]
    otlp = any("resourceSpans" in r for r in records)
    print("\n".join(otlp_rows(records) if otlp else raw_loop_rows(records)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
