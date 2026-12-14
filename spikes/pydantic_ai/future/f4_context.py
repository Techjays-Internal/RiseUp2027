"""F4: history processor trims old tool results once est. context > 60% of window; tool output cap; stable system prompt."""
import json
from common import *
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.messages import ModelRequest, ToolReturnPart, SystemPromptPart
from pydantic_ai.models.function import FunctionModel

WINDOW = 1500            # pretend model window in tokens
SYSTEM = "You are Sherlog. STABLE PROMPT v1."
seen_by_model: list[list] = []   # what the model actually received on each request

def est_tokens(msgs) -> int: return sum(len(json.dumps(m, default=lambda o: getattr(o, "__dict__", str(o)))) for m in msgs) // 4
def est(msgs):
    n = 0
    for m in msgs:
        for p in m.parts: n += len(str(getattr(p, "content", "") or getattr(p, "args", ""))) // 4
    return n

def trim_old(msgs):
    if est(msgs) < 0.6 * WINDOW: return msgs
    rets = [p for m in msgs if isinstance(m, ModelRequest) for p in m.parts if isinstance(p, ToolReturnPart)]
    for p in rets[:-2]:                         # keep newest 2 tool results verbatim
        if "trimmed" not in str(p.content): p.content = f"[trimmed old result from {p.tool_name}, {len(str(p.content))} chars]"
    return msgs

class Out(BaseModel):
    summary: str

def policy(messages, info):
    seen_by_model.append(json.loads(json.dumps([[ (type(p).__name__, str(getattr(p, "content", ""))[:40]) for p in m.parts] for m in messages])))
    n = len(returned(messages))
    return call("big_tool", {"i": n}, n + 1) if n < 5 else call(info.output_tools[0].name, {"summary": "ok"}, 99)

agent = Agent(FunctionModel(policy), output_type=Out, instructions=SYSTEM, capabilities=[ProcessHistory(trim_old)])

@agent.tool_plain
def big_tool(i: int) -> str:
    out = "X" * 2000                              # ~500 tokens per result
    return out if len(out) <= 1200 else out[:1200] + f"...[+{len(out)-1200} chars]"   # tool-output cap (our code)

r = agent.run_sync("go")
for i, req in enumerate(seen_by_model):
    kinds = [c for m in req for c in m]
    print(f"req{i+1}: tool_results_visible={[c[1][:22] for c in kinds if c[0]=='ToolReturnPart']}")
print("est tokens in final history:", est(r.all_messages()), "of window", WINDOW, "(untrimmed would be ~", 5*500, ")")
print("instructions field:", {m.instructions for m in r.all_messages() if hasattr(m, "instructions") and m.instructions})
