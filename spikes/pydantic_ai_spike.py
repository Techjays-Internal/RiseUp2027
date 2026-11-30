"""Spike: the Pydantic AI half of the framework comparison (same scenario as langgraph_spike.py).

Customer C001: "My mug set from order A1002 arrived smashed. I want my money back."
Expected: lookup -> policy -> refund $34 paused for approval -> approved in code -> reply.
"""
import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from support_agent.agent import SupportSession
from support_agent.config import require_gateway

async def main():
    require_gateway()
    s = SupportSession("C001", approver=lambda tool, args: (print("  approval asked:", tool, args) or True))
    print("AGENT:", await s.turn("My mug set from order A1002 arrived smashed. I want my money back."))
    print("OUTCOME:", json.dumps(s.close()))
    for e in s.tracer.events:
        if e["event"] in ("model_call", "tool_call", "approval"):
            print(e["event"], e.get("purpose", e.get("tool")), e.get("latency_ms"), e.get("input_tokens"), e.get("output_tokens"), json.dumps(e.get("tool_calls") or e.get("args"))[:120])
    print("TRACE:", s.tracer.path)

asyncio.run(main())
