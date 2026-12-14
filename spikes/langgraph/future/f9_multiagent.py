"""F9: triage graph -> Send fan-out to per-IP sub-investigator SUBGRAPHS; shared usage accounting via (a) one callback handler in config
(propagates into subgraphs) and (b) a reducer-summed cost field; per-sub budget slice + parent cap."""
import operator
from typing import Annotated
from typing_extensions import TypedDict
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from common import ScriptChat, S, tool_loop

class Usage(BaseCallbackHandler):
    def __init__(self): self.tin = 0; self.calls = 0
    def on_llm_end(self, r, **kw): self.calls += 1; self.tin += r.generations[0][0].message.usage_metadata["input_tokens"]

# sub-investigator = our existing single-agent loop, compiled graph, used as a node via a wrapper (input/output mapping is ours)
def make_sub():
    llm = ScriptChat(script=[("query_logs", {"ip": "x"}), ("match_signatures", {}), "verdict: attack"], in_tokens=1000)
    return tool_loop(llm, {"query_logs": lambda a: "rows", "match_signatures": lambda a: "hits"})
sub = make_sub()

class Parent(TypedDict):
    ips: list[str]; findings: Annotated[list[str], operator.add]; cost_tokens: Annotated[int, operator.add]; budget: int

def triage(s): return {}
def fan_out(s): return [Send("sub_investigate", {"ip": ip, "slice": s["budget"] // len(s["ips"])}) for ip in s["ips"]]
def sub_investigate(inp, config):               # config (callbacks, recursion_limit) is passed through explicitly
    r = sub.invoke({"messages": [HumanMessage(f"investigate {inp['ip']}")]}, config)
    used = len(r["messages"]) // 2 * 1000       # tokens from reducer-side accounting (handler gives the authoritative count)
    over = used > inp["slice"]
    return {"findings": [f"{inp['ip']}: {r['messages'][-1].content}" + (" [INCOMPLETE: slice exceeded]" if over else "")], "cost_tokens": used}
def merge(s): return {}

g = StateGraph(Parent); g.add_node("triage", triage); g.add_node("sub_investigate", sub_investigate); g.add_node("merge", merge)
g.add_edge(START, "triage"); g.add_conditional_edges("triage", fan_out, ["sub_investigate"]); g.add_edge("sub_investigate", "merge"); g.add_edge("merge", END)
app = g.compile()
u = Usage()
r = app.invoke({"ips": ["1.1.1.1", "2.2.2.2", "3.3.3.3"], "findings": [], "cost_tokens": 0, "budget": 9000}, {"callbacks": [u], "recursion_limit": 50})
print("findings:", r["findings"])
print("reducer-summed tokens:", r["cost_tokens"], "| shared callback handler saw (across ALL subgraph LLM calls):", u.calls, "calls,", u.tin, "input tokens")
u2 = Usage(); r2 = app.invoke({"ips": ["1.1.1.1", "2.2.2.2", "3.3.3.3"], "findings": [], "cost_tokens": 0, "budget": 3000}, {"callbacks": [u2]})
print("tight budget (1000/sub):", r2["findings"])
