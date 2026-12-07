"""LangChain spike: create_agent + ChatOpenAI (pointed at subAPI) + @tool.

What LangChain provides here (vs Tuesday's raw loop):
- the model -> tools -> model loop (create_agent, running on the LangGraph runtime)
- tool JSON schemas generated from type hints, argument validation via Pydantic
- tool-call / tool-message bookkeeping in the message history
- a model-call limit via ModelCallLimitMiddleware
- tracing hooks via callbacks (BaseCallbackHandler)
"""

import json
import time
from uuid import UUID

import openai
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain.tools import tool
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

from common import QUESTION, SYSTEM_PROMPT, MutualFundTools, Settings, SpikeTrace, load_settings
from tools.definitions import GET_MUTUAL_FUND_NAV, SEARCH_MUTUAL_FUNDS  # same descriptions as Tuesday


def build_tools(mf: MutualFundTools):
    @tool(description=SEARCH_MUTUAL_FUNDS["function"]["description"])
    def search_mutual_funds(query: str) -> str:
        return json.dumps(mf.search_mutual_funds(query), ensure_ascii=False)

    @tool(description=GET_MUTUAL_FUND_NAV["function"]["description"])
    def get_mutual_fund_nav(scheme_code: int) -> str:
        return json.dumps(mf.get_mutual_fund_nav(scheme_code), ensure_ascii=False)

    return [search_mutual_funds, get_mutual_fund_nav]


class TraceCallbackHandler(BaseCallbackHandler):
    """Fills SpikeTrace from LangChain callback events."""

    def __init__(self, trace: SpikeTrace):
        self.trace = trace
        self.started: dict[UUID, float] = {}
        self.tool_inputs: dict[UUID, tuple[str, object]] = {}
        self.model_message_ids: set[str] = set()

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self.started[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kwargs):
        latency = (time.perf_counter() - self.started.pop(run_id, time.perf_counter())) * 1000
        message = response.generations[0][0].message
        if message.id:
            self.model_message_ids.add(message.id)
        usage = None
        if getattr(message, "usage_metadata", None):
            u = message.usage_metadata
            usage = {"prompt_tokens": u.get("input_tokens"), "completion_tokens": u.get("output_tokens"),
                     "total_tokens": u.get("total_tokens")}
        self.trace.model_call(latency, usage, [tc["name"] for tc in message.tool_calls])

    def on_llm_error(self, error, *, run_id, **kwargs):
        self.trace.errors.append(f"model error: {type(error).__name__}: {error}")

    def on_tool_start(self, serialized, input_str, *, run_id, inputs=None, **kwargs):
        self.started[run_id] = time.perf_counter()
        self.tool_inputs[run_id] = (serialized.get("name", "?"), inputs if inputs is not None else input_str)

    def on_tool_end(self, output, *, run_id, **kwargs):
        latency = (time.perf_counter() - self.started.pop(run_id, time.perf_counter())) * 1000
        name, args = self.tool_inputs.pop(run_id, ("?", None))
        content = getattr(output, "content", output)
        try:
            content = json.loads(content)
        except (TypeError, ValueError):
            pass
        self.trace.tool_call(name, args, content, latency)

    def on_tool_error(self, error, *, run_id, **kwargs):
        latency = (time.perf_counter() - self.started.pop(run_id, time.perf_counter())) * 1000
        name, args = self.tool_inputs.pop(run_id, ("?", None))
        self.trace.tool_call(name, args, f"{type(error).__name__}: {error}", latency, status="error")


def run(question: str = QUESTION, max_model_calls: int = 5, settings: Settings | None = None) -> SpikeTrace:
    settings = settings or load_settings()
    trace = SpikeTrace("langchain", question, settings.openai_model)
    handler = TraceCallbackHandler(trace)

    model = ChatOpenAI(
        model=settings.openai_model,
        base_url=settings.openai_base_url,
        api_key=settings.openai_api_key,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )
    agent = create_agent(
        model,
        tools=build_tools(MutualFundTools(settings)),
        system_prompt=SYSTEM_PROMPT,
        middleware=[ModelCallLimitMiddleware(run_limit=max_model_calls, exit_behavior="end")],
    )

    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": question}]},
            config={"callbacks": [handler], "recursion_limit": 4 * max_model_calls + 5},
        )
    except openai.APIError as exc:
        trace.errors.append(f"{type(exc).__name__}: {exc}")
        return trace.finish("model_error", None)
    except GraphRecursionError as exc:
        trace.errors.append(f"GraphRecursionError: {exc}")
        return trace.finish("recursion_limit", None)
    except Exception as exc:  # anything else LangChain lets escape (e.g. a raising tool)
        trace.errors.append(f"{type(exc).__name__}: {exc}")
        return trace.finish("crashed", None)

    last = result["messages"][-1]
    answer = last.content if isinstance(last.content, str) else json.dumps(last.content)
    # ModelCallLimitMiddleware(exit_behavior="end") injects its own AIMessage when the limit is hit.
    if isinstance(last, AIMessage) and last.id not in handler.model_message_ids:
        trace.notes.append("final message was injected by ModelCallLimitMiddleware, not produced by the model")
        return trace.finish("max_iterations_reached", answer)
    return trace.finish("completed" if answer.strip() else "empty_response", answer)


def invoke_tool_layer(name: str, args: dict, settings: Settings | None = None) -> str:
    """Send one tool call through ToolNode (what create_agent uses) with default error handling.

    ToolNode needs the graph runtime, so it is wrapped in a one-node graph.
    """
    graph = StateGraph(MessagesState)
    graph.add_node("tools", ToolNode(build_tools(MutualFundTools(settings or load_settings()))))
    graph.add_edge(START, "tools")
    graph.add_edge("tools", END)
    call = {"name": name, "args": args, "id": "spike-call", "type": "tool_call"}
    try:
        out = graph.compile().invoke({"messages": [AIMessage(content="", tool_calls=[call])]})
        return f"returned to model: {out['messages'][-1].content}"
    except Exception as exc:
        return f"RAISED (run would crash): {type(exc).__name__}: {str(exc)[:300]}"
