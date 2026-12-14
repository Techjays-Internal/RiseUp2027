"""Extra offline checks: retries, caps, errors, cost cap, schema comparison."""
import json, tempfile, pathlib
from uuid import uuid4
from langchain_core.messages import AIMessage
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.errors import GraphRecursionError
from spike import *
from spike import _load
from evals.fake_model import ScriptedModel
from agent.tools import ToolBox, LogStatsArgs

class Seq(BaseChatModel):
    seq: Any = None; i: int = 0
    @property
    def _llm_type(self): return "seq"
    def bind_tools(self, tools, **kw): return self
    def _generate(self, messages, stop=None, run_manager=None, **kw):
        n = self.seq[min(self.i, len(self.seq) - 1)]; self.i += 1
        n = n() if callable(n) else n
        ai = AIMessage("", tool_calls=[{"id": uuid4().hex[:6], "name": n[0], "args": n[1]}] if n else [],
                       usage_metadata={"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100})
        return ChatResult(generations=[ChatGeneration(message=ai)])

def run(seq, case="01_benign_a", **kw):
    key, store, period = _load(case)
    td = pathlib.Path(tempfile.mkdtemp())
    r = investigate(period, store, Seq(seq=seq), "fake", trace=Trace(directory=td), **kw)
    return r
ok = ScriptedModel._report("benign", [], "fine")
bad_ev = {**ok, "evidence": ["r9999999"]}

rep, tr, stop = run([("submit_report", {"verdict": "maybe"}), ("submit_report", ok)])
print("invalid report then ok:", stop, rep.verdict.value, [e["accepted"] for e in tr.events if e["type"] == "report_submit"])
rep, tr, stop = run([("submit_report", bad_ev), ("submit_report", ok)])
print("hallucinated ids then ok:", stop, [e["accepted"] for e in tr.events if e["type"] == "report_submit"], tr.events[-2]["detail"] if False else "")
rep, tr, stop = run([("nope", {}), ("query_logs", {"limit": 999}), ("log_stats", {"top_n": "x"}), ("submit_report", ok)])
print("bad tool/args:", stop, [(e["tool"], e["error"], e.get("result_chars")) for e in tr.events if e["type"] == "tool_call"])
print("   trace error events:", [e["type"] for e in tr.events])
rep, tr, stop = run([("log_stats", {})], max_steps=3)
print("step cap 3 w/ forever model (forced final call is also log_stats):", stop, rep.incomplete, rep.verdict.value, [e["type"] for e in tr.events].count("model_call"))
rep, tr, stop = run([("log_stats", {})] * 3 + [("submit_report", ok)], max_steps=3)
print("step cap, final forced submit works:", stop, rep.incomplete, rep.verdict.value)
rep, tr, stop = run([("log_stats", {})], max_steps=20, recursion_limit=7)
print("recursion_limit=7:", stop, rep.verdict.value, rep.incomplete)
rep, tr, stop = investigate(_load("01_benign_a")[2] and __import__("spike")._load("01_benign_a")[2], _load("01_benign_a")[1], Seq(seq=[("log_stats", {})]), "anthropic/claude-haiku-5-5", trace=Trace(directory=pathlib.Path(tempfile.mkdtemp())), cost_cap=0.0003)
print("cost cap:", stop)
print("ours:", json.dumps(ToolBox.schemas.__call__(ToolBox(_load('01_benign_a')[1], *[_load('01_benign_a')[2].start, _load('01_benign_a')[2].end]))[1]["function"]["parameters"]["properties"]["status"]))
from langchain_core.utils.function_calling import convert_to_openai_tool
t = make_tools(ToolBox(_load('01_benign_a')[1], _load('01_benign_a')[2].start, _load('01_benign_a')[2].end))
lc = {x.name: convert_to_openai_tool(x) for x in t}
print("lc  :", json.dumps(lc["query_logs"]["function"]["parameters"]["properties"]["status"]))
tb = ToolBox(_load('01_benign_a')[1], _load('01_benign_a')[2].start, _load('01_benign_a')[2].end)
ours = {s["function"]["name"]: s["function"]["parameters"] for s in tb.schemas()}
for n in ours:
    print(n, "schema equal:", ours[n] == lc[n]["function"]["parameters"], "len", len(json.dumps(ours[n])), len(json.dumps(lc[n]["function"]["parameters"])))
print("submit schema equal:", ReportBody.model_json_schema() == lc["submit_report"]["function"]["parameters"], sorted(lc["submit_report"]["function"]["parameters"])[:6])

a=ReportBody.model_json_schema(); b=lc["submit_report"]["function"]["parameters"]
print([k for k in set(a)|set(b) if a.get(k)!=b.get(k)], [k for k in a.get("$defs",{}) if a["$defs"][k]!=b.get("$defs",{}).get(k)][:5], list(b)[:6])
print(json.dumps(b)[:200]); print(json.dumps(a)[:200])
