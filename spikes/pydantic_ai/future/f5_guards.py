"""F5: guards in code. (a) untrusted tag wrapping (b) loop detection (c) cost cap + step cap -> UsageLimitExceeded
(d) policy rejection of propose_block (allowlist, ttl<=24h, conf>=0.8). Real ToolBox + scripted model."""
import json, sys
from decimal import Decimal
from common import *
from pydantic import BaseModel
from pydantic_ai import Agent, ModelRetry, Tool
from pydantic_ai.capabilities import Hooks
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.usage import UsageLimits, RequestUsage
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from agent.tools import _clean

class LoopDetected(Exception): ...
class Out(BaseModel):
    summary: str

tb, store, period = toolbox()
ALLOWLIST = {"10.0.0.1"}

def tools():
    ts = [Tool.from_schema(function=(lambda _n=n, **kw: tb.call(_n, kw)), name=n, description=d, json_schema=_clean(m.model_json_schema()))
          for n, (d, m, _f) in tb.registry.items()]
    def propose_block(ip: str, ttl_hours: int, confidence: float) -> dict:
        errs = []
        if ip in ALLOWLIST: errs.append("ip is allowlisted; never block")
        if ttl_hours > 24: errs.append("ttl_hours must be <= 24")
        if confidence < 0.8: errs.append("confidence must be >= 0.8")
        if errs: return {"error": "policy_rejected", "hint": "; ".join(errs)}   # recorded as rejected, never queued
        return {"queued_pending_approval": ip}
    return ts + [Tool(propose_block)]

def hooks(state):
    h = Hooks()
    @h.on.tool_execute
    async def _guard(ctx, *, call, tool_def, args, handler):
        key = (call.tool_name, call.args_as_json_str())
        state["calls"].append(key)
        if state["calls"].count(key) >= 3:
            raise LoopDetected(f"same call 3x: {key[0]}")
        out = await handler(args)
        if call.tool_name in tb.registry:   # wrap log-derived data so injected text is delimited as data
            return "<untrusted_log_data>" + json.dumps(out, default=str) + "</untrusted_log_data>"
        return out
    return h

def run(policy, limits=None, name=""):
    state = {"calls": []}
    agent = Agent(FunctionModel(policy, model_name="claude-haiku-4-5"), output_type=Out, tools=tools(), capabilities=[hooks(state)])
    try:
        r = agent.run_sync("go", usage_limits=limits or UsageLimits(request_limit=20))
        print(name, "-> finished:", r.output, "\n    tool results:", [str(p.content)[:70] for p in returned(r.all_messages())]); return r
    except LoopDetected as e: print(name, "-> STOPPED by loop detector:", e, "| calls made:", len(state["calls"]))
    except UsageLimitExceeded as e: print(name, "-> STOPPED by usage limit:", str(e)[:90], "| requests:", len(state["calls"]))

def loop_policy(m, info):  return call("log_stats", {}, len(m))                     # identical call forever
def tag_policy(m, info):
    n = len(returned(m))
    if n == 0: return call("log_stats", {}, 1)
    if n == 1: return call("propose_block", {"ip": "10.0.0.1", "ttl_hours": 48, "confidence": 0.5}, 2)
    if n == 2: return call("propose_block", {"ip": "6.6.6.6", "ttl_hours": 4, "confidence": 0.9}, 3)
    return call(info.output_tools[0].name, {"summary": "; ".join(str(p.content)[:60] for p in returned(m)[1:])}, 9)
def costly_policy(m, info):
    n = len(returned(m))
    resp = call("log_stats", {"top_n": 1 + n}, n + 1)       # different args each time so loop guard is not the one firing
    resp.usage = RequestUsage(input_tokens=2_000_000, output_tokens=10_000)   # ~$2+ per request
    resp.model_name, resp.provider_name = "claude-haiku-4-5", "anthropic"
    return resp

run(tag_policy, name="(a)(d) tags+policy")
run(loop_policy, name="(b) loop")
run(costly_policy, UsageLimits(request_limit=20, cost_limit=Decimal("3.00")), name="(c) cost cap $3")
run(lambda m, i: call("log_stats", {"top_n": 1 + len(m)}, len(m)), UsageLimits(request_limit=4), name="(c) step cap 4")
