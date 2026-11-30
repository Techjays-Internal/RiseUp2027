"""The same assessment on LangGraph, the third framework in the Week 1 comparison (DECISIONS.md).

Same prompt, same Toolbox (evidence gate, proof checks, finish guard, permission prompt), same RunResult. Only the loop
differs: a two-node graph (model -> tools -> model) that ends when the model makes no tool call. Out of the box: no nudge
and no retry, like the pydantic-ai build. LangGraph is in the `compare` dependency group, not the main install:

    uv sync --group compare
    uv run python -m evals.run_evals --loop langgraph
"""
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from verity import prompts
from verity.agent.loop import RunResult
from verity.agent.tools import Toolbox
from verity.agent.trace import Tracer
from verity.sources.env import CompanyEnv


class State(TypedDict):
    messages: Annotated[list, add_messages]


def run_assessment_langgraph(env: CompanyEnv, model_name: str | None = None, trace_dir: str | Path = "traces",
                             max_steps: int = 20, on_event=None) -> RunResult:
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    tracer = Tracer(Path(trace_dir) / f"{run_id}.jsonl", on_event)
    box = Toolbox(env)
    prompt = prompts.system_prompt("assessor")
    tracer.event("run_start", run_id=run_id, company=env.company, max_steps=max_steps, loop="langgraph",
                 prompt={"name": prompt.name, "version": prompt.version, "mode": prompt.mode, "sha": prompt.sha})
    # use_responses_api=False: subAPI serves Chat Completions only
    llm = ChatOpenAI(model=model_name or os.getenv("VERITY_MODEL", "claude"),
                     base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
                     api_key=os.getenv("OPENAI_API_KEY", "local-dev"), use_responses_api=False,
                     max_retries=0, timeout=180).bind_tools(box.schemas())
    usage = {"calls": 0, "in": 0, "out": 0}

    def model(state: State) -> dict:
        box.ledger.turn += 1  # "evidence from an earlier turn" = an earlier model response
        usage["calls"] += 1
        reply = llm.invoke(state["messages"])
        meta = reply.usage_metadata or {}
        usage["in"] += meta.get("input_tokens", 0)
        usage["out"] += meta.get("output_tokens", 0)
        return {"messages": [reply]}

    def tools(state: State) -> dict:
        out = []
        for c in state["messages"][-1].tool_calls:
            if box.done:
                result = "SKIPPED: the assessment already finished."
            else:
                start = time.perf_counter()
                result = box.call(c["name"], json.dumps(c["args"]))  # our validator wants the raw JSON text
                status = result.split(":", 1)[0] if result.startswith(("ERROR", "REJECTED")) else "ok"
                tracer.event("tool_call", step=box.ledger.turn, name=c["name"], args=json.dumps(c["args"]),
                             status=status, result_chars=len(result),
                             latency_ms=int((time.perf_counter() - start) * 1000), result=result[:1000])
            out.append(ToolMessage(content=result, tool_call_id=c["id"]))
        return {"messages": out}

    def after_model(state: State) -> str:
        if not state["messages"][-1].tool_calls:
            return END  # text answer with no tool call: LangGraph stops, as pydantic-ai does
        return END if usage["calls"] >= max_steps else "tools"

    def after_tools(state: State) -> str:
        return END if box.done or usage["calls"] >= max_steps else "model"

    g = StateGraph(State)
    g.add_node("model", model)
    g.add_node("tools", tools)
    g.add_edge(START, "model")
    g.add_conditional_edges("model", after_model, {"tools": "tools", END: END})
    g.add_conditional_edges("tools", after_tools, {"model": "model", END: END})
    app = g.compile()

    t0, stop = time.perf_counter(), "finished"
    try:
        app.invoke({"messages": [SystemMessage(content=prompt.text),
                                 HumanMessage(content="Assess this company:\n" + json.dumps(env.company, indent=2))]},
                   config={"recursion_limit": max_steps * 3 + 5})
        if not box.done:
            stop = "max_steps" if usage["calls"] >= max_steps else "no_tool_calls"
    except Exception as e:  # a gateway error: report the run as unfinished, never clean
        stop = "error"
        tracer.event("error", message=f"{type(e).__name__}: {str(e)[:300]}")

    result = RunResult(run_id, box.findings, box.unknowns, box.not_assessed, box.withdrawn, box.summary, stop,
                       usage["calls"], box.rejected, usage["in"], usage["out"], int((time.perf_counter() - t0) * 1000),
                       tracer.path, box.sources)
    tracer.event("run_end", stop_reason=stop, steps=usage["calls"], findings=[f.weakness for f in box.findings],
                 rejected=box.rejected, prompt_tokens=usage["in"], completion_tokens=usage["out"],
                 latency_ms=result.latency_ms)
    tracer.close()
    return result
