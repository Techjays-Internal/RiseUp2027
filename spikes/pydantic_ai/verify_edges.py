import json, pathlib, tempfile, os, warnings
os.environ["PYDANTIC_AI_NO_BANNER"]="1"
from pydantic_ai.messages import TextPart, ModelResponse, ToolCallPart, ToolReturnPart, RetryPromptPart
from pydantic_ai.models.function import FunctionModel
from agent.tools import ToolBox
from agent.trace import Trace
from verify_offline import load
import spike
from pydantic_ai import Agent

key, store, period = load("03_sqli_single_a")
tb = ToolBox(store, period.start, period.end)

# a) schema comparison
ours = {s["function"]["name"]: s["function"]["parameters"] for s in tb.schemas()}
a = Agent(FunctionModel(lambda m, i: None), tools=spike.make_tools(tb))
captured = {}
def grab(m, info):
    for t in info.function_tools: captured[t.name] = t.parameters_json_schema
    return ModelResponse(parts=[TextPart("done")])
Agent(FunctionModel(grab), tools=spike.make_tools(tb)).run_sync("hi")
print("(a) from_schema identical to ToolBox.schemas():", all(captured[n] == ours[n] for n in ours))
# alternative: Args model as typed param
def q(args: __import__("agent.tools", fromlist=["x"]).QueryLogsArgs) -> dict: return tb.call("query_logs", args.model_dump())
cap2 = {}
def grab2(m, info):
    cap2.update(info.function_tools[0].parameters_json_schema); return ModelResponse(parts=[TextPart("done")])
Agent(FunctionModel(grab2), tools=[q]).run_sync("hi")
print("(a) Model-as-param schema:", json.dumps(cap2)[:260])
print("    ours:", json.dumps(ours["query_logs"])[:260])
print("    ReportBody output tool schema keys:", end=" ")
def grab3(m, info):
    print(list(info.output_tools[0].parameters_json_schema.keys()), info.output_tools[0].name); return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"verdict":"benign","summary":"x"})])
Agent(FunctionModel(grab3), output_type=spike.ReportBody).run_sync("hi")

# b) bad outputs: invented IDs twice then valid; and schema-invalid
def mk(script):
    it = iter(script)
    def f(messages, info):
        out = next(it)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, out)])
    return f
good = {"verdict":"benign","summary":"ok"}
bad_ids = {"verdict":"attack","summary":"x","evidence":["r_nope"]}
bad_schema = {"verdict":"maybe","summary":"x"}
seen_retry = []
def run(script, **kw):
    tr = Trace(directory=pathlib.Path(tempfile.mkdtemp()))
    f = mk(script)
    def wrapped(messages, info):
        last = messages[-1].parts[-1]
        if isinstance(last, RetryPromptPart): seen_retry.append(str(last.content)[:150])
        return f(messages, info)
    return spike.investigate(period, store, model=FunctionModel(wrapped), trace=tr, **kw)
rep, res, tr = run([bad_ids, bad_schema, good]); print("(b) bad ids -> bad schema -> good:", res.stop_reason, rep.verdict.value, "steps", res.steps)
print("    retry msgs sent to model:", seen_retry)
rep, res, tr = run([bad_ids]*5); print("(b) 3 bad (budget 2):", res.stop_reason, "incomplete", rep.incomplete, [e.get("error") for e in tr.events if e["type"]=="error"])

# e) step cap: policy never submits
n = {"i": 0}
def loopy(messages, info):
    return ModelResponse(parts=[ToolCallPart("log_stats", {})])
tr = Trace(directory=pathlib.Path(tempfile.mkdtemp()))
rep, res, tr = spike.investigate(period, store, model=FunctionModel(loopy), trace=tr, max_steps=5)
print("(e) step cap:", res.stop_reason, "steps", res.steps, "incomplete", rep.incomplete, [e["error"] for e in tr.events if e["type"]=="error"])
# cost cap
from pydantic_ai.usage import UsageLimits
from decimal import Decimal
try:
    Agent(FunctionModel(loopy), tools=spike.make_tools(tb)).run_sync("x", usage_limits=UsageLimits(cost_limit=Decimal("0.0001"), request_limit=20))
except Exception as e: print("(d) cost_limit with FunctionModel (no price info):", type(e).__name__, str(e)[:120])

# e) tool error dict + bad args + raising tool + unknown tool
res_seen = []
def bad_calls(messages, info):
    parts = [p for m in messages for p in m.parts if isinstance(p, (ToolReturnPart, RetryPromptPart))]
    res_seen.extend(str(getattr(p, "content", ""))[:140] for p in parts[len(res_seen):])
    k = len(parts)
    calls = [("query_logs", {"limit": 9999}), ("query_logs", {"top": 1}), ("log_stats", {"top_n": "abc"}), ("nope", {})]
    if k < len(calls): return ModelResponse(parts=[ToolCallPart(*calls[k])])
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, good)])
tr = Trace(directory=pathlib.Path(tempfile.mkdtemp()))
rep, res, tr = spike.investigate(period, store, model=FunctionModel(bad_calls), trace=tr)
print("(e) bad tool calls:", res.stop_reason); [print("    ", r) for r in res_seen]
print("    trace tool_call errors:", [(e["tool"], e["error"]) for e in tr.events if e["type"]=="tool_call"])
# model string routing
for s in ["anthropic/claude-haiku-5-5", "openai/gpt-5", "litellm/anthropic/claude-haiku-5-5"]:
    os.environ.setdefault("ANTHROPIC_API_KEY","x"); os.environ.setdefault("OPENAI_API_KEY","x"); os.environ.setdefault("LITELLM_API_BASE","http://localhost:4000")
    m = spike.resolve_model(s)
    from pydantic_ai.models import infer_model
    print("route", s, "->", type(infer_model(m)).__name__, getattr(infer_model(m), "model_name", ""))
