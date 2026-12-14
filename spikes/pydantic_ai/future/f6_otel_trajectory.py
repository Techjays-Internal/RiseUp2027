"""F6: vendor-neutral OTel spans via InstrumentationSettings + plain OTel SDK InMemory exporter (no Logfire account/SDK use);
and a programmatic ordered tool trajectory + graders ('log_stats before query_logs', 'decode_payload before classify')."""
from common import *
from pydantic import BaseModel
from pydantic_ai import Agent, Tool
from pydantic_ai.capabilities import Instrumentation
from pydantic_ai.models.instrumented import InstrumentationSettings
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.messages import ToolCallPart
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from agent.tools import _clean

exp = InMemorySpanExporter(); tp = TracerProvider(); tp.add_span_processor(SimpleSpanProcessor(exp))
tb, store, period = toolbox()
class Out(BaseModel):
    summary: str
SEQ = [("log_stats", {}), ("query_logs", {"limit": 2}), ("decode_payload", {"payload": "%27%20OR%201%3D1"}), ("match_signatures", {})]
def policy(m, info):
    n = len(returned(m))
    return call(*SEQ[n], n + 1) if n < len(SEQ) else call(info.output_tools[0].name, {"summary": "x"}, 99)
tools = [Tool.from_schema(function=(lambda _n=n, **kw: tb.call(_n, kw)), name=n, description=d, json_schema=_clean(m.model_json_schema())) for n, (d, m, _f) in tb.registry.items()]
agent = Agent(FunctionModel(policy), output_type=Out, tools=tools, capabilities=[Instrumentation(InstrumentationSettings(tracer_provider=tp))])
r = agent.run_sync("go")

traj = [p.tool_name for m in r.all_messages() for p in m.parts if isinstance(p, ToolCallPart) and p.tool_name in tb.registry]
print("trajectory from run messages:", traj)
def before(t, a, b): return a in t and (b not in t or t.index(a) < t.index(b))
print("grader log_stats<query_logs:", before(traj, "log_stats", "query_logs"), "| decode_payload<match_signatures:", before(traj, "decode_payload", "match_signatures"))
spans = exp.get_finished_spans()
print("OTel spans:", len(spans), sorted({s.name for s in spans}))
tool_spans = [s for s in spans if s.attributes.get("gen_ai.tool.name")]
print("trajectory from spans (OTel gen_ai.* semconv):", [s.attributes["gen_ai.tool.name"] for s in sorted(tool_spans, key=lambda s: s.start_time)])
print("sample span attrs:", {k: str(v)[:50] for k, v in list(tool_spans[0].attributes.items())[:6]})
