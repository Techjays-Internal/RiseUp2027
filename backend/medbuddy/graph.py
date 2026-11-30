"""The Medicine Buddy agent as a LangGraph graph.

    START -> agent --(tool calls)--> tools -> agent
                   --(submit_answer)--> finalize -> END
                   --(plain text)--> nudge -> agent

The agent ends a run by calling submit_answer, so every run returns a structured,
schema-checked answer that the evals can grade exactly.
"""
import uuid
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import ValidationError

from . import config
from .prompts import SYSTEM_PROMPT
from .tools import TOOLS, FinalAnswer, submit_answer
from .trace import TraceCallback, Tracer

INCOMPLETE_MESSAGE = ("I couldn't finish checking this list. Please try again with fewer medicines "
                      "at a time. Please show this list to the doctor before changing anything.")


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    steps: int
    answer: dict | None
    stop_reason: str | None


def incomplete_answer():
    return {"verdict": "incomplete", "medicines": [], "interactions": [], "message": INCOMPLETE_MESSAGE}


def make_model(model_name=None):
    return ChatOpenAI(
        model=model_name or config.MODEL_NAME,
        base_url=config.OPENAI_BASE_URL or None,
        api_key=config.OPENAI_API_KEY or "missing",
        # No temperature: the bootcamp subAPI rejects sampling parameters with a 400.
        timeout=150,
        max_retries=2,
    )


def build_graph(model=None, checkpointer=None, max_steps=None):
    llm = (model or make_model()).bind_tools([*TOOLS, submit_answer])
    max_steps = max_steps or config.MAX_STEPS

    def agent(state, config):
        if state["steps"] >= max_steps:
            return {"answer": incomplete_answer(), "stop_reason": "max_steps"}
        reply = llm.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]], config)
        return {"messages": [reply], "steps": state["steps"] + 1}

    def route_after_agent(state):
        if state.get("answer"):
            return END
        calls = state["messages"][-1].tool_calls
        if not calls:
            return "nudge"
        if any(c["name"] == "submit_answer" for c in calls):
            return "finalize"
        return "tools"

    def finalize(state):
        calls = state["messages"][-1].tool_calls
        submitted = next(c for c in calls if c["name"] == "submit_answer")
        try:
            answer = FinalAnswer.model_validate(submitted["args"])
        except ValidationError as e:
            return {"messages": [ToolMessage(f"Error: the answer did not match the schema: {e}. "
                                             "Fix it and call submit_answer again.",
                                             tool_call_id=c["id"], name=c["name"]) for c in calls]}
        # Every tool call needs a reply before the next turn in this thread.
        replies = [ToolMessage("Answer recorded." if c is submitted else "Skipped: answer already submitted.",
                               tool_call_id=c["id"], name=c["name"]) for c in calls]
        return {"messages": [*replies, AIMessage(answer.message)],
                "answer": answer.model_dump(), "stop_reason": "answered"}

    def nudge(state):
        return {"messages": [HumanMessage("Reply only by calling submit_answer with your final answer.")]}

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(TOOLS, handle_tool_errors=True))
    graph.add_node("finalize", finalize)
    graph.add_node("nudge", nudge)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_agent, ["tools", "finalize", "nudge", END])
    graph.add_edge("tools", "agent")
    graph.add_conditional_edges("finalize", lambda s: END if s.get("answer") else "agent", ["agent", END])
    graph.add_edge("nudge", "agent")
    return graph.compile(checkpointer=checkpointer or InMemorySaver())


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def run_agent(message, thread_id=None, graph=None):
    """Run one user message through the agent and return the answer plus its trace."""
    graph = graph or get_graph()
    thread_id = thread_id or uuid.uuid4().hex[:12]
    tracer = Tracer()
    tracer.log("run_start", message=message, thread_id=thread_id, model=config.MODEL_NAME,
               max_steps=config.MAX_STEPS)
    run_config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": [TraceCallback(tracer)],
        "recursion_limit": config.MAX_STEPS * 3 + 5,
    }
    fresh_turn = {"messages": [HumanMessage(message)], "steps": 0, "answer": None, "stop_reason": None}
    try:
        state = graph.invoke(fresh_turn, run_config)
        answer, stop_reason = state["answer"], state["stop_reason"]
    except GraphRecursionError:
        answer, stop_reason = incomplete_answer(), "recursion_limit"
    except Exception as e:
        tracer.close(stop_reason="error", error=repr(e)[:500])
        raise
    tracer.log("final_answer", answer=answer)
    usage = tracer.close(stop_reason=stop_reason)
    return {
        "run_id": tracer.run_id,
        "thread_id": thread_id,
        "answer": answer,
        "stop_reason": stop_reason,
        "tools_called": tracer.tools_called(),
        "usage": usage,
        "trace_path": str(tracer.path),
        "trace": tracer.records,
    }
