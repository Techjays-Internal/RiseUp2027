"""The LangGraph agent: a model node and a tool node in a loop, capped at max_steps model calls.

    START -> agent --(tool calls?)--> tools -> agent ... --(no tool calls)--> END
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .config import settings
from .desk import HotelDesk
from .prompts import complaint_message, system_prompt
from .schemas import GetGuestArgs, LogTicketArgs, LookupIssuePolicyArgs
from .store import TicketStore, fmt_time
from .tracing import TraceRecorder


def make_chat_model() -> ChatOpenAI:
    """Any OpenAI-compatible Chat Completions endpoint. In development this is the local subAPI gateway."""
    return ChatOpenAI(
        base_url=settings.base_url,
        api_key=settings.api_key,
        model=settings.model,
        timeout=settings.timeout_s,
        max_retries=0,
    )


def make_tools(desk: HotelDesk) -> list[StructuredTool]:
    def get_guest(guest_ref: str) -> str:
        return json.dumps(desk.get_guest(guest_ref))

    def lookup_issue_policy(issue_code: str) -> str:
        return json.dumps(desk.lookup_issue_policy(issue_code))

    def log_ticket(**kwargs) -> str:
        return json.dumps(desk.log_ticket(LogTicketArgs(**kwargs)))

    return [
        StructuredTool.from_function(
            get_guest, name="get_guest", args_schema=GetGuestArgs,
            description="Look up a guest by guest ID or room number. Returns stay status, tier and this stay's complaint tickets.",
        ),
        StructuredTool.from_function(
            lookup_issue_policy, name="lookup_issue_policy", args_schema=LookupIssuePolicyArgs,
            description="Get the department, standard fix, fix time and compensation for an issue code.",
        ),
        StructuredTool.from_function(
            log_ticket, name="log_ticket", args_schema=LogTicketArgs,
            description="Write the complaint to the log. Checked against hotel policy; returns REJECTED with reasons if a field is wrong.",
        ),
    ]


def build_graph(desk: HotelDesk, llm: BaseChatModel):
    tools = make_tools(desk)
    model = llm.bind_tools(tools, parallel_tool_calls=False)
    system = SystemMessage(system_prompt(desk.now, desk.data.issues))

    def agent(state: MessagesState) -> dict:
        return {"messages": [model.invoke([system, *state["messages"]])]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools, handle_tool_errors=True))  # bad arguments go back to the model as text
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile()


@dataclass
class RunResult:
    run_id: str
    status: str  # completed | max_steps | error
    ticket: dict | None
    final_message: str
    trace_path: str
    totals: dict
    latency_ms: int
    tool_sequence: list[str] = field(default_factory=list)
    rejections: list[str] = field(default_factory=list)
    error: str | None = None


def run_complaint(
    complaint: str,
    guest_ref: str,
    now: datetime,
    store: TicketStore,
    channel: str = "phone",
    llm: BaseChatModel | None = None,
    max_steps: int | None = None,
    run_id: str | None = None,
) -> RunResult:
    run_id = run_id or f"{now.strftime('%Y%m%d-%H%M')}-{uuid.uuid4().hex[:6]}"
    max_steps = max_steps or settings.max_steps
    desk = HotelDesk(store, now)
    llm = llm or make_chat_model()
    app = build_graph(desk, llm)
    tracer = TraceRecorder(run_id)

    status, error, final_message = "completed", None, ""
    started = time.perf_counter()
    try:
        state = app.invoke(
            {"messages": [HumanMessage(complaint_message(complaint, guest_ref, channel, now))]},
            config={"recursion_limit": 2 * max_steps, "callbacks": [tracer]},
        )
        final_message = state["messages"][-1].content or ""
    except GraphRecursionError:
        status, error = "max_steps", f"Stopped after {max_steps} model calls without finishing."
    except Exception as exc:  # model gateway down, timeout, etc. Surface it instead of crashing the caller.
        status, error = "error", f"{type(exc).__name__}: {exc}"
        if "Connection" in type(exc).__name__:
            error += f" (is the model gateway running at {settings.base_url}?)"
    latency_ms = round((time.perf_counter() - started) * 1000)

    tool_sequence = [e["name"] for e in tracer.events if e["type"] in ("tool_call", "tool_error")]
    trace_path = tracer.write(
        settings.trace_dir,
        start={"now": fmt_time(now), "guest_ref": guest_ref, "channel": channel, "complaint": complaint,
               "model": settings.model, "base_url": settings.base_url, "max_steps": max_steps},
        end={"status": status, "error": error, "latency_ms": latency_ms, "ticket": desk.logged_ticket,
             "rejections": desk.rejections, "final_message": final_message},
    )
    return RunResult(
        run_id=run_id, status=status, ticket=desk.logged_ticket, final_message=final_message,
        trace_path=str(trace_path), totals=tracer.totals(), latency_ms=latency_ms,
        tool_sequence=tool_sequence, rejections=list(desk.rejections), error=error,
    )
