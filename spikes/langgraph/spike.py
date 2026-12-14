"""LangGraph spike: custom StateGraph agent over the existing ToolBox. Offline: `python spike.py`."""
from __future__ import annotations
import json, pathlib, sys, tempfile, time
from datetime import datetime
from typing import Annotated, Any
from typing_extensions import TypedDict
from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage)
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import ValidationError

from agent.engine import DEFAULT_MODEL
from agent.prompts import SYSTEM_PROMPT, USER_TEMPLATE
from agent.schemas import InvestigationReport, Period, ReportBody, Verdict
from agent.store import LogStore
from agent.tools import ToolBox
from agent.trace import Trace

MAX_STEPS, MAX_REJECTIONS = 20, 2


# ---- model routing: any LiteLLM string, switched by config ---------------------------------
def build_model(name: str = DEFAULT_MODEL) -> BaseChatModel:
    from langchain_litellm import ChatLiteLLM
    return ChatLiteLLM(model=name, temperature=0, max_tokens=4096, max_retries=2, request_timeout=90)


# ---- tools: wrap existing ToolBox, reuse its pydantic Args models as args_schema -----------
def make_tools(tb: ToolBox) -> list[StructuredTool]:
    tools = [StructuredTool(name=n, description=d, args_schema=m,
                            func=lambda _n=n, **kw: json.dumps(tb.call(_n, kw), default=str))
             for n, (d, m, _) in tb.registry.items()]
    tools.append(StructuredTool(name="submit_report", description="Submit the final investigation report. "
                                "Call exactly once, when you can answer.", args_schema=ReportBody,
                                func=lambda **kw: {"status": "submitted"}))  # real handling is in the graph
    return tools


# ---- tracing: callbacks -> the same JSONL events as agent.loop (the "glue") ----------------
class TraceHandler(BaseCallbackHandler):
    raise_error = True  # lets a cost-cap exception propagate out of the graph

    def __init__(self, trace: Trace, model: str, cost_cap: float | None = None):
        self.trace, self.model, self.cost_cap = trace, model, cost_cap
        self.step, self.t, self.tin, self.tout, self.cost = 0, {}, 0, 0, 0.0

    def on_chat_model_start(self, serialized, messages, *, run_id, **kw):
        self.step += 1; self.t[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kw):
        msg = response.generations[0][0].message
        u = msg.usage_metadata or {}
        pin, pout = u.get("input_tokens", 0), u.get("output_tokens", 0)
        try:
            if self.model == "fake": raise KeyError
            import litellm
            a, b = litellm.cost_per_token(model=self.model, prompt_tokens=pin, completion_tokens=pout)
            cost = a + b
        except Exception:
            cost = None
        self.tin += pin; self.tout += pout; self.cost += cost or 0.0
        self.trace.log("model_call", step=self.step, model=self.model, input_tokens=pin, output_tokens=pout,
                       cost_usd=cost, latency_ms=round((time.perf_counter() - self.t.pop(run_id)) * 1e3, 1),
                       tool_calls=[c["name"] for c in msg.tool_calls], finish_reason=None)
        if self.cost_cap is not None and self.cost > self.cost_cap:
            raise CostCapExceeded(self.cost)

    def on_tool_start(self, serialized, input_str, *, run_id, name=None, inputs=None, **kw):
        self.t[run_id] = (time.perf_counter(), serialized.get("name"), inputs)

    def on_tool_end(self, output, *, run_id, **kw):
        t0, name, args = self.t.pop(run_id)
        out = output.content if hasattr(output, "content") else output
        self.trace.log("tool_call", step=self.step, tool=name, arguments=json.dumps(args),
                       latency_ms=round((time.perf_counter() - t0) * 1e3, 1), error=str(out).startswith('{"error"'),
                       result_chars=len(str(out)), result_preview=str(out)[:300])


class CostCapExceeded(Exception):
    pass


# ---- graph ---------------------------------------------------------------------------------
class State(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    report: ReportBody | None
    rejections: int
    steps: int
    incomplete: bool


def build_graph(store: LogStore, tb: ToolBox, llm: BaseChatModel, trace: Trace, max_steps: int = MAX_STEPS):
    tools = make_tools(tb); by_name = {t.name: t for t in tools}
    bound, forced = llm.bind_tools(tools), llm.bind_tools([by_name["submit_report"]])

    def known(ids):
        return {r[0] for r in store.rows(
            f"SELECT request_id FROM requests WHERE request_id IN ({','.join('?' * len(ids))})", ids)}

    def model_node(s: State, config):
        final = s["steps"] >= max_steps          # step cap: force a tool-restricted last call
        msgs = list(s["messages"])
        if final:
            msgs.append(HumanMessage("Step limit reached. Submit what you have now by calling submit_report."))
        ai = (forced if final else bound).invoke(msgs, config)
        return {"messages": [ai], "steps": s["steps"] + 1, "incomplete": final or s["incomplete"]}

    def tool_node(s: State, config):
        out, report, rej = [], s["report"], s["rejections"]
        for c in s["messages"][-1].tool_calls:
            if c["name"] == "submit_report":
                try:
                    body = ReportBody(**c["args"])
                    cited = set(body.evidence) | {i for k in body.campaigns for i in k.evidence}
                    unknown = sorted(cited - known(sorted(cited))) if cited else []
                    if unknown and rej < MAX_REJECTIONS:
                        raise ValueError(f"these request IDs do not exist in the window: {unknown[:10]}")
                    report, res = body, {"status": "report accepted"}
                except (ValidationError, ValueError) as e:
                    rej += 1
                    m = e.errors()[0]["msg"] if isinstance(e, ValidationError) else str(e)
                    res = {"error": f"report rejected: {m}", "hint": "fix it and call submit_report again"}
                trace.log("report_submit", step=s["steps"], accepted=report is not None, detail=None if report else res)
            else:
                try:   # goes through LangChain: args_schema validation + callbacks
                    res = json.loads(by_name[c["name"]].invoke(c["args"], config))
                except Exception:  # unknown tool / bad args: validation fires BEFORE callbacks, so log by hand
                    res = tb.call(c["name"], c["args"])  # reuse our own error dict
                    trace.log("tool_call", step=s["steps"], tool=c["name"], arguments=json.dumps(c["args"]),
                              latency_ms=0, error=True, result_chars=len(json.dumps(res)))
            out.append(ToolMessage(json.dumps(res, default=str), tool_call_id=c["id"], name=c["name"]))
        return {"messages": out, "report": report, "rejections": rej}

    def route(s: State):
        if s["messages"][-1].tool_calls:
            return "tools"
        return END if s["incomplete"] else "nudge"

    def nudge(s: State):
        return {"messages": [HumanMessage("Call submit_report with your findings when you are ready, "
                                          "or use a tool to keep investigating.")]}

    g = StateGraph(State)
    g.add_node("model", model_node); g.add_node("tools", tool_node); g.add_node("nudge", nudge)
    g.add_edge(START, "model")
    g.add_conditional_edges("model", route, ["tools", "nudge", END])
    g.add_edge("nudge", "model")
    g.add_conditional_edges("tools", lambda s: END if s["report"] is not None or s["incomplete"] else "model", ["model", END])
    return g.compile()


def investigate(period: Period, store: LogStore, llm: BaseChatModel, model_name: str, *, trace=None,
                max_steps=MAX_STEPS, cost_cap=None, recursion_limit=100):
    trace = trace or Trace()
    tb = ToolBox(store, period.start, period.end)
    graph = build_graph(store, tb, llm, trace, max_steps)
    h = TraceHandler(trace, model_name, cost_cap)
    trace.log("run_start", model=model_name, max_steps=max_steps)
    state = {"messages": [SystemMessage(SYSTEM_PROMPT), HumanMessage(
        USER_TEMPLATE.format(start=period.start.isoformat(), end=period.end.isoformat()))],
        "report": None, "rejections": 0, "steps": 0, "incomplete": False}
    stop, final = "submitted", state
    try:
        final = graph.invoke(state, {"callbacks": [h], "recursion_limit": recursion_limit})
    except Exception as e:
        stop = type(e).__name__
        trace.log("error", error=f"{type(e).__name__}: {str(e)[:200]}")
    body = final["report"] or ReportBody(verdict=Verdict.unclear,
                                         summary=f"Investigation did not produce a report (stopped: {stop}).")
    if final["report"] is None and stop == "submitted":
        stop = "max_steps"
    report = InvestigationReport(**body.model_dump(), period=period,
                                 incomplete=final["incomplete"] or final["report"] is None)
    trace.log("run_end", stop_reason=stop, steps=h.step, input_tokens=h.tin, output_tokens=h.tout,
              cost_usd=h.cost, has_report=final["report"] is not None, incomplete=report.incomplete)
    return report, trace, stop


# ---- offline fake: reuse evals ScriptedModel's policy behind a BaseChatModel ---------------
class FakeChat(BaseChatModel):
    policy: Any = None
    forever: bool = False
    @property
    def _llm_type(self): return "fake"
    def bind_tools(self, tools, **kw): return self.bind(tools=[t.name for t in tools])

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        d, calls = [], {}
        for m in messages:
            if isinstance(m, AIMessage):
                for c in m.tool_calls: calls[c["id"]] = c["name"]
                d.append({"role": "assistant", "tool_calls": [{"id": c["id"], "function": {"name": c["name"]}} for c in m.tool_calls]})
            elif isinstance(m, ToolMessage):
                d.append({"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content})
            else:
                d.append({"role": "user", "content": m.content})
        if self.forever:
            tc = [] if kw.get("tools") == ["submit_report"] else [{"id": uuid4().hex[:6], "name": "log_stats", "args": {}}]
            if not tc:
                tc = [{"id": "z", "name": "submit_report", "args": self.policy._report("unclear", [], "ran out")}]
            ai = AIMessage("", tool_calls=tc, usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110})
        else:
            r = self.policy(messages=d)
            c = r.choices[0].message.tool_calls[0]
            ai = AIMessage("", tool_calls=[{"id": c.id, "name": c.function.name, "args": json.loads(c.function.arguments)}],
                           usage_metadata={"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100})
        return ChatResult(generations=[ChatGeneration(message=ai)])


def _load(case):
    root = pathlib.Path(__file__).resolve().parents[2] / "evals/cases/dev" / case
    key = json.loads((root / "answer.json").read_text())
    p = key["period"]
    return key, LogStore.from_parquet(root / "window.parquet"), Period(
        start=datetime.fromisoformat(p["start"]), end=datetime.fromisoformat(p["end"]))


if __name__ == "__main__":
    from evals.fake_model import ScriptedModel
    from evals.graders.code import grade
    tdir = pathlib.Path(tempfile.mkdtemp(prefix="lg-trace-"))
    for case in ["03_sqli_single_a", "09_low_and_slow", "01_benign_a"]:
        key, store, period = _load(case)
        rep, tr, stop = investigate(period, store, FakeChat(policy=ScriptedModel()), "fake",
                                    trace=Trace(directory=tdir))
        InvestigationReport.model_validate(rep.model_dump())
        g = grade(key, rep.model_dump(mode="json"), store)
        print(case, stop, rep.verdict.value, "grade_passed=", g["passed"], g["failed"], "events=", [e["type"] for e in tr.events])
    print(tr.path.read_text().splitlines()[2])
