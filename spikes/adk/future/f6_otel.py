"""F6: vendor-neutral OpenTelemetry spans from ADK (plain opentelemetry-sdk, in-memory exporter) + programmatic trajectory.
Run: ../.venv/bin/python f6_otel.py"""
import asyncio, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
exp = InMemorySpanExporter(); tp = TracerProvider(); tp.add_span_processor(SimpleSpanProcessor(exp)); trace.set_tracer_provider(tp)
from adk_sherlog import ScriptedLlm, investigate_async, trajectory
from agent.schemas import Period
from agent.store import LogStore, parse_time
CASE = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev/03_sqli_single_a")
key = json.loads((CASE / "answer.json").read_text()); store = LogStore.from_parquet(CASE / "window.parquet")
period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
rep, events = asyncio.run(investigate_async(period, store, ScriptedLlm()))
print("trajectory:", [(n, list(a)) for n, a in trajectory(events)])
spans = exp.get_finished_spans()
print(f"{len(spans)} spans via standard OTel SDK; names:", sorted({s.name for s in spans}))
for s in spans:
    if s.name.startswith(("generate_content", "execute_tool", "invoke_agent", "call_llm")) or "tool" in s.name:
        print("  ", s.name, {k: (str(v)[:50]) for k, v in s.attributes.items() if k.startswith(("gen_ai", "gcp", "adk"))})
        break
tool = [s for s in spans if s.attributes.get("gen_ai.operation.name") == "execute_tool"]
print("execute_tool spans:", [(s.attributes.get("gen_ai.tool.name")) for s in tool])
print("any gen_ai usage attrs:", sorted({k for s in spans for k in s.attributes if "usage" in k or "token" in k}))
print("OTLP exporter extras installed:", __import__("importlib").util.find_spec("opentelemetry.exporter.otlp") is not None)
