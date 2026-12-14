"""F6: vendor-neutral tracing (OpenTelemetry via a ~25-line BaseCallbackHandler, no LangSmith) + trajectory extraction for graders."""
import os, json
for k in list(os.environ):
    if k.startswith(("LANGCHAIN_", "LANGSMITH_")): del os.environ[k]
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from common import ScriptChat, tool_loop

exp = InMemorySpanExporter(); prov = TracerProvider(); prov.add_span_processor(SimpleSpanProcessor(exp)); tr = prov.get_tracer("sherlog")

class OTelHandler(BaseCallbackHandler):          # swap exporter for OTLP -> Langfuse/Tempo/Datadog; nothing LangChain-specific on the wire
    def __init__(self): self.spans = {}; self.root = None
    def _start(self, run_id, name, parent_run_id, **attrs):
        ctx = trace.set_span_in_context(self.spans[parent_run_id]) if parent_run_id in self.spans else None
        self.spans[run_id] = tr.start_span(name, context=ctx, attributes=attrs)
    def on_chain_start(self, s, i, *, run_id, parent_run_id=None, name=None, **kw): self._start(run_id, f"chain {name}", parent_run_id)
    def on_chain_end(self, o, *, run_id, **kw): self.spans.pop(run_id).end()
    def on_chat_model_start(self, s, m, *, run_id, parent_run_id=None, **kw): self._start(run_id, "chat", parent_run_id, **{"gen_ai.operation.name": "chat", "gen_ai.system": "scripted"})
    def on_llm_end(self, r, *, run_id, **kw):
        sp = self.spans.pop(run_id); u = r.generations[0][0].message.usage_metadata or {}
        sp.set_attribute("gen_ai.usage.input_tokens", u.get("input_tokens", 0)); sp.set_attribute("gen_ai.usage.output_tokens", u.get("output_tokens", 0)); sp.end()
    def on_tool_start(self, s, inp, *, run_id, parent_run_id=None, name=None, **kw): self._start(run_id, f"tool {name}", parent_run_id, **{"gen_ai.tool.name": name, "gen_ai.operation.name": "execute_tool"})
    def on_tool_end(self, o, *, run_id, **kw): self.spans.pop(run_id).end()

script = [("log_stats", {}), ("query_logs", {"ip": "1.1.1.1"}), ("decode_payload", {"payload": "%27"}), ("classify", {"c": "sqli"}), "done"]
from langchain_core.tools import StructuredTool
from pydantic import BaseModel
class Any_(BaseModel):
    model_config = {"extra": "allow"}
TOOLS = {n: StructuredTool(name=n, description=n, args_schema=Any_, func=lambda **kw: "ok") for n in ["log_stats", "query_logs", "decode_payload", "classify"]}
def tool_node(s, config):   # same pattern as spikes/langgraph/spike.py: tools invoked through LangChain with config -> callbacks fire
    return {"messages": [ToolMessage(TOOLS[c["name"]].invoke(c["args"], config), tool_call_id=c["id"], name=c["name"]) for c in s["messages"][-1].tool_calls]}
g = tool_loop(ScriptChat(script=script), {}, tool_node=tool_node)
r = g.invoke({"messages": [HumanMessage("go")]}, {"callbacks": [OTelHandler()]})
spans = exp.get_finished_spans()
from collections import Counter
print("OTel spans exported:", dict(Counter(s.name.split()[0] for s in spans)), "| gen_ai attrs on chat span:", {k: v for k, v in [s for s in spans if s.name == "chat"][0].attributes.items()})
print("parent links form one trace:", len({s.context.trace_id for s in spans}) , "trace id(s)")

def trajectory(messages) -> list[str]:            # framework-light: works on state messages OR a stored JSONL
    return [c["name"] for m in messages if isinstance(m, AIMessage) for c in m.tool_calls]
traj = trajectory(r["messages"]); print("trajectory:", traj)
def before(t, a, b): return a in t and b in t and t.index(a) < t.index(b)
print("grader log_stats before query_logs:", before(traj, "log_stats", "query_logs"), "| decode_payload before classify:", before(traj, "decode_payload", "classify"))
# trajectory from the checkpointer history (post-hoc, no handler needed) is also possible, see f3; and from graph.stream(stream_mode='updates')
print("stream updates order:", [list(u)[0] for u in g.stream({"messages": [HumanMessage("go")]}, stream_mode="updates")][:6])
import langsmith, sys; print("langsmith imported by langchain-core (hard dep):", langsmith.__version__, "| tracing env set:", os.environ.get("LANGSMITH_TRACING"))
