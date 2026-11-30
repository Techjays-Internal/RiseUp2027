"""F5: guards in code. Cost cap, step cap (RemainingSteps vs raw recursion_limit), loop detection (same tool+args x3),
<untrusted_log_data> wrapping, policy rejection (allowlist, ttl<=24, confidence>=0.8). All in one guarded tool node + route."""
import json, collections
from typing import Annotated
from typing_extensions import TypedDict
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.managed import RemainingSteps
from langgraph.errors import GraphRecursionError
from common import ScriptChat

ALLOW = {"10.0.0.1"}; COST_PER_IN_TOK = 0.00001
def policy(a):  # returns error string or None
    if a["target"] in ALLOW: return "policy: target is allowlisted, never blocked"
    if a["ttl_hours"] > 24: return "policy: ttl_hours must be <= 24"
    if a["confidence"] < 0.8: return "policy: confidence must be >= 0.8"
def wrap(s): return f"<untrusted_log_data>\n{s}\n</untrusted_log_data>"

class St(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    cost: float; stop: str | None; seen: dict; remaining_steps: RemainingSteps

def build(llm, cost_cap=1.0, min_remaining=3):
    def model(s, config):
        ai = llm.invoke(s["messages"], config); u = ai.usage_metadata
        return {"messages": [ai], "cost": s["cost"] + u["input_tokens"] * COST_PER_IN_TOK}
    def tools(s):
        out, seen, stop = [], dict(s["seen"]), None
        for c in s["messages"][-1].tool_calls:
            k = c["name"] + json.dumps(c["args"], sort_keys=True); seen[k] = seen.get(k, 0) + 1
            if seen[k] >= 3: stop = "loop_detected"; res = "loop detected: stopping"
            elif c["name"] == "propose_block" and (err := policy(c["args"])): res = json.dumps({"error": err})
            else: res = wrap(f"{c['name']} result for {c['args']}")           # EVERY tool result is wrapped, in code
            out.append(ToolMessage(res, tool_call_id=c["id"], name=c["name"]))
        return {"messages": out, "seen": seen, "stop": stop}
    def route_model(s):
        if s["cost"] > cost_cap: return END                                    # partial report path
        return "tools" if s["messages"][-1].tool_calls else END
    def route_tools(s):
        if s["stop"]: return END
        if s["remaining_steps"] <= min_remaining: return END                   # graceful step cap using managed value
        return "model"
    g = StateGraph(St); g.add_node("model", model); g.add_node("tools", tools)
    g.add_edge(START, "model"); g.add_conditional_edges("model", route_model, ["tools", END]); g.add_conditional_edges("tools", route_tools, ["model", END])
    return g.compile()

def run(script, label, **kw):
    llm = ScriptChat(script=script, stateful=True, in_tokens=kw.pop("in_tokens", 100)); cfg = {"recursion_limit": kw.pop("rl", 25)}
    try:
        r = build(llm, **kw).invoke({"messages": [HumanMessage("go")], "cost": 0.0, "stop": None, "seen": {}}, cfg)
        print(f"{label}: stop={r['stop']} cost={r['cost']:.4f} model_calls={llm.n_calls} -> report incomplete={r['stop'] is not None or r['cost'] > kw.get('cost_cap', 1.0) or r['messages'][-1].type != 'ai' or bool(r['messages'][-1].tool_calls)}")
        return r
    except GraphRecursionError as e: print(f"{label}: GraphRecursionError (raw recursion_limit is an EXCEPTION, no partial state returned): {str(e)[:60]}")

# 1 loop detection
run([("query_logs", {"ip": "1.2.3.4"})] * 6 + ["done"], "loop x3")
# 2 cost cap: each call 100k input tokens * 1e-5 = $1 -> cap 2.5 stops at 3rd call
run([("log_stats", {"i": i}) for i in range(10)], "cost cap", in_tokens=100_000, cost_cap=2.5)
# 3 step cap graceful: distinct calls forever; recursion_limit 12 with min_remaining 3
r = run([("log_stats", {"i": i}) for i in range(50)], "step cap (RemainingSteps, graceful)", rl=12)
# 4 raw recursion limit without the managed value
class Raw(ScriptChat): pass
from langgraph.prebuilt import ToolNode  # noqa (import check only)
run([("log_stats", {"i": i}) for i in range(50)], "step cap (raw recursion_limit only)", rl=12, min_remaining=-1)
# 5 untrusted wrapping + policy
r = run([("log_stats", {}), ("propose_block", {"target": "10.0.0.1", "ttl_hours": 24, "confidence": .95}), ("propose_block", {"target": "5.5.5.5", "ttl_hours": 72, "confidence": .95}),
         ("propose_block", {"target": "5.5.5.5", "ttl_hours": 24, "confidence": .5}), ("propose_block", {"target": "5.5.5.5", "ttl_hours": 24, "confidence": .9}), "done"], "policy")
tm = [m.content for m in r["messages"] if isinstance(m, ToolMessage)]
print("  all non-error results wrapped:", all(t.startswith("<untrusted_log_data>") or t.startswith('{"error"') for t in tm))
for t in tm: print("   ", t.replace("\n", " ")[:100])
