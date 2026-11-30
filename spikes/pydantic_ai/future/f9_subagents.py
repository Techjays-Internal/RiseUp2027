"""F9: triage agent delegates to per-IP sub-agents; usage is shared (usage=ctx.usage) so ONE UsageLimits caps the whole tree."""
from common import *
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import UsageLimits

class Out(BaseModel):
    summary: str

def sub_policy(m, info):
    n = len(returned(m))
    return call("noop", {}, 1) if n == 0 else call(info.output_tools[0].name, {"summary": "sub-ok"}, 2)   # 2 requests per sub-agent
sub = Agent(FunctionModel(sub_policy), output_type=Out)
@sub.tool_plain
def noop() -> str: return "x"

def triage_policy(m, info):
    n = len([1 for msg in m for p in msg.parts if p.part_kind == "tool-return"])
    return call("investigate_ip", {"ip": f"10.0.0.{n}"}, n + 1) if n < 3 else call(info.output_tools[0].name, {"summary": "triage done"}, 99)
triage = Agent(FunctionModel(triage_policy), output_type=Out)
@triage.tool
async def investigate_ip(ctx: RunContext, ip: str) -> str:
    r = await sub.run(f"investigate {ip}", usage=ctx.usage)       # shared accounting
    return r.output.summary

r = triage.run_sync("go", usage_limits=UsageLimits(request_limit=20))
print("parent usage includes children: requests =", r.usage.requests, "(parent 4 + 3 subs x 2 = 10)")
try:
    triage.run_sync("go", usage_limits=UsageLimits(request_limit=6))
except UsageLimitExceeded as e: print("tree-wide cap trips inside a sub-agent:", str(e)[:80])
