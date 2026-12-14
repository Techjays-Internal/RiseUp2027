"""F4: context management. (a) trim_messages as a model-view hook at 60% of window; (b) summarise-old-steps node via RemoveMessage;
(c) tool-output cap; (d) system prompt byte-stable across calls. No langchain package needed (only langchain-core)."""
import json
from langchain_core.messages import (AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage, trim_messages)
from common import ScriptChat, tool_loop

WINDOW = 4000; BUDGET = int(WINDOW * 0.6)
tok = lambda msgs: sum(len(str(m.content)) + 40 * len(getattr(m, "tool_calls", []) or []) for m in msgs) // 4   # crude counter; swap tiktoken/provider counter
SYSTEM = SystemMessage("You are Sherlog. (stable prompt)")
CAP = 1200
cap = lambda s: s if len(s) <= CAP else s[:CAP] + f"...[+{len(s)-CAP} chars]"

seen_views = []
def pre_model(msgs):
    # GOTCHA found: start_on="human" collapses a tool loop to [system] (no later human msgs). Pin system+task, trim the rest, start on an AI turn.
    head, rest = list(msgs[:2]), list(msgs[2:])
    kept = trim_messages(rest, max_tokens=BUDGET - tok(head), token_counter=tok, strategy="last", start_on="ai", end_on=("tool", "human"), allow_partial=False)
    view = head + kept; seen_views.append(view); return view

llm = ScriptChat(script=[("query_logs", {"i": i}) for i in range(12)] + ["final"], stateful=True)
g = tool_loop(llm, {"query_logs": lambda a: cap("row " * 2000)}, pre_model=pre_model)  # 8000-char raw output per call, capped to 1200
r = g.invoke({"messages": [SYSTEM, HumanMessage("investigate window")]}, {"recursion_limit": 60})
full = r["messages"]
print("state keeps full history:", len(full), "msgs,", tok(full), "tok;  last model view:", len(seen_views[-1]), "msgs,", tok(seen_views[-1]), "tok (budget", BUDGET, ")")
print("every view <= budget:", all(tok(v) <= BUDGET for v in seen_views), "| max view tok:", max(tok(v) for v in seen_views))
# tool-call/result pairing must stay valid after trimming (providers reject orphan ToolMessages)
def valid(v):
    ids = set()
    for m in v:
        if isinstance(m, AIMessage): ids |= {c["id"] for c in m.tool_calls}
        if isinstance(m, ToolMessage) and m.tool_call_id not in ids: return False
    return True
print("no orphan ToolMessage in any view:", all(valid(v) for v in seen_views), "| view sizes (msgs) per model call:", [len(v) for v in seen_views])
print("system prompt byte-identical in all views:", len({v[0].content for v in seen_views}) == 1 and seen_views[-1][0] is not None and seen_views[-1][0].type == "system")
print("tool outputs capped:", max(len(m.content) for m in full if isinstance(m, ToolMessage)), "chars")

# (b) summarisation node: replace old messages in STATE with a summary, keeping the system prompt and last 4 messages
def summarise(msgs, keep=4):
    body = msgs[1:]; old, recent = body[:-keep], body[-keep:]
    while recent and isinstance(recent[0], ToolMessage): recent, old = recent[1:], old + [recent[0]]   # do not split a call/result pair
    summ = HumanMessage("Summary of earlier steps: " + "; ".join(f"{m.name or m.type}" for m in old if isinstance(m, ToolMessage)))
    # add_messages appends new msgs at the END, so to keep order we remove everything and re-add [summary]+recent
    return [RemoveMessage(id=m.id) for m in body] + [summ] + [m.model_copy(update={"id": None}) for m in recent]
ops = summarise(full)
print("summarise op: removes", sum(isinstance(o, RemoveMessage) for o in ops), "msgs, re-adds summary + recent; (reducer add_messages applies RemoveMessage natively)")
from langgraph.graph.message import add_messages
new = add_messages(full, ops); print("after applying:", len(full), "->", len(new), "msgs; pairs valid:", valid(new), "| order:", [m.type for m in new])
