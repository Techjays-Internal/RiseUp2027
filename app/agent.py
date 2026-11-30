"""Shopping agent: an intent router plus three specialist agents, built with LangGraph.

    shopper message
          │
       router  ── decides the intent (one small LLM call)
          │
   ┌──────┼───────────┬───────────┐
discovery  orders    support    general
 (find,    (cart,    (returns,  (greetings,
 compare)  checkout, policies)   help)
           tracking)

Each specialist is a ReAct agent (LLM ⇄ tools) that only sees the MCP tools it needs.
Tools come from the commerce MCP server; tool results that have an MCP Apps UI are
returned to the web page so it can render them as cards.
"""


import os
import re
import time
import uuid
from typing import Any

import httpx
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import create_react_agent
from mcp import Client

from app import prompts
from app.trace_callback import TraceCallback
from app.tracing import Trace, traces

INTENTS = ["discovery", "orders", "support", "general"]

# Hard cap on graph steps per shopper message (router + each LLM/tool step of the specialist).
# The ReAct agent stops itself when it runs low; GraphRecursionError is the backstop.
MAX_STEPS = int(os.getenv("MAX_STEPS", "12"))
STEP_LIMIT_REPLY = "Sorry, that took too many steps. Could you say it a bit more simply?"

# Which MCP tools each specialist may use.
AGENT_TOOLS = {
    "discovery": ["search_products", "get_product_details", "compare_products", "add_to_cart"],
    "orders": ["view_cart", "add_to_cart", "remove_from_cart", "checkout", "list_orders", "get_order_status"],
    "support": ["list_orders", "get_order_status", "check_return_eligibility", "get_store_policy"],
}



# Which LLM API to use:
#   openai-compatible  any OpenAI-style endpoint; in development the local subAPI gateway (no prompt caching)
#   openai             OpenAI: caches a repeated prefix of 1,024+ tokens automatically; prompt_cache_key per agent
#   anthropic          Anthropic: we mark the end of the system prompt with cache_control, so tools + system
#                      prompt are cached as one prefix (5-minute cache)
PROVIDER = os.getenv("LLM_PROVIDER", "openai-compatible")


def llm(model: str, cache_key: str) -> Any:
    """The chat model for one agent. cache_key groups that agent's requests for OpenAI's prompt cache."""
    if PROVIDER == "anthropic":
        from langchain_anthropic import ChatAnthropic  # only needed for this provider
        return ChatAnthropic(model=model, max_retries=0, timeout=180, max_tokens=1024)
    if PROVIDER == "openai":
        return ChatOpenAI(model=model, max_retries=0, timeout=180,
                          model_kwargs={"prompt_cache_key": f"commerce-agent-kit:{cache_key}"})
    return ChatOpenAI(
        model=model,
        base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
        api_key=os.getenv("LLM_API_KEY", "local-dev"),
        max_retries=0,
        timeout=180,
    )


def system(text: str) -> SystemMessage:
    """The system prompt. For Anthropic it carries a cache breakpoint, so everything up to here
    (the agent's tools, which come first, plus this prompt) is cached and reused on the next call."""
    if PROVIDER == "anthropic":
        return SystemMessage(content=[{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}])
    return SystemMessage(text)


def llm_problem() -> str | None:
    """None if the LLM API looks usable, otherwise a message saying how to fix it."""
    if PROVIDER in ("anthropic", "openai"):
        key = "ANTHROPIC_API_KEY" if PROVIDER == "anthropic" else "OPENAI_API_KEY"
        return None if os.getenv(key) else f"LLM_PROVIDER={PROVIDER} needs {key} in .env."
    url = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1")
    try:
        httpx.get(f"{url.rstrip('/')}/models", headers={"Authorization": f"Bearer {os.getenv('LLM_API_KEY', '')}"},
                  timeout=5).raise_for_status()
        return None
    except Exception as e:  # noqa: BLE001
        return f"LLM gateway not reachable at {url} ({e}). Start subAPI (see README, Run it) or set LLM_BASE_URL in .env."


class MCPToolbox:
    """Loads tools from the MCP server and wraps them as LangChain tools."""

    def __init__(self, url: Any):
        self.url = url  # Streamable HTTP URL, or an MCPServer instance (in-process, used by evals/CLI)
        self.tools: dict[str, StructuredTool] = {}
        self.ui_uri: dict[str, str | None] = {}
        self.visibility: dict[str, list[str]] = {}

    async def load(self) -> None:
        async with Client(self.url) as client:
            listed = await client.list_tools()
        for t in listed.tools:
            ui = (t.meta or {}).get("ui") or {}
            self.ui_uri[t.name] = ui.get("resourceUri")
            self.visibility[t.name] = ui.get("visibility", ["model", "app"])
            self.tools[t.name] = self._wrap(t)

    async def call(self, name: str, arguments: dict) -> Any:
        async with Client(self.url) as client:
            return await client.call_tool(name, arguments)

    async def call_timed(self, name: str, arguments: dict) -> tuple[Any, str, dict]:
        """Call a tool and return (result, its text, a timing record for the trace)."""
        started = time.time() * 1000
        result = await self.call(name, arguments)
        text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
        record = {"server": "commerce MCP server", "tool": name, "arguments": arguments, "text": text,
                  "is_error": bool(result.is_error), "start": started, "end": time.time() * 1000}
        return result, text, record

    async def read_resource(self, uri: str) -> Any:
        async with Client(self.url) as client:
            return await client.read_resource(uri)

    def _wrap(self, tool: Any) -> StructuredTool:
        name, ui_uri = tool.name, self.ui_uri.get(tool.name)

        async def run(**kwargs: Any) -> tuple[str, dict]:
            result, text, record = await self.call_timed(name, kwargs)
            # The artifact is not sent to the LLM. It carries MCP timing for the trace and,
            # for tools with a UI, the result the web page renders as an MCP App card.
            artifact: dict[str, Any] = {"mcp": record}
            if result.is_error:
                return f"ERROR: {text}", artifact
            if ui_uri:
                artifact.update({
                    "tool": name,
                    "resourceUri": ui_uri,
                    "arguments": kwargs,
                    "result": result.model_dump(mode="json", by_alias=True, exclude_none=True),
                })
                text += "\n[Shown to the shopper as an interactive card.]"
            return text, artifact

        return StructuredTool(
            name=name,
            description=tool.description or name,
            args_schema=tool.input_schema,
            coroutine=run,
            response_format="content_and_artifact",
        )

    def pick(self, names: list[str]) -> list[StructuredTool]:
        return [self.tools[n] for n in names]


class State(MessagesState):
    intent: str


def transcript(messages: list, turns: int = 6) -> str:
    """Plain-text view of the last few shopper/assistant turns (for the router)."""
    lines = []
    for m in messages:
        if isinstance(m, HumanMessage):
            lines.append(f"Shopper: {m.content}")
        elif isinstance(m, AIMessage) and m.content and not m.tool_calls:
            lines.append(f"Assistant: {m.content}")
    return "\n".join(lines[-turns:])


class ShoppingAgent:
    def __init__(self, mcp_url: Any):
        self.toolbox = MCPToolbox(mcp_url)
        self.graph = None

    async def setup(self) -> None:
        await self.toolbox.load()
        listed = await self.toolbox.call("list_categories", {})
        categories = (listed.structured_content or {}).get("result") or [c.text for c in listed.content]
        agent_model, router_model = os.getenv("AGENT_MODEL", "claude"), os.getenv("ROUTER_MODEL", "claude/haiku")
        router_llm = llm(router_model, "router")
        router_prompt = system(prompts.load("router"))

        async def router(state: State) -> dict:
            reply = await router_llm.ainvoke(
                [router_prompt, HumanMessage(transcript(state["messages"]))]
            )
            match = re.search(r'"intent"\s*:\s*"(\w+)"', str(reply.content))
            intent = match.group(1) if match and match.group(1) in INTENTS else "general"
            return {"intent": intent}

        general_llm, general_prompt = llm(agent_model, "general"), system(prompts.load("general"))

        async def general(state: State) -> dict:
            reply = await general_llm.ainvoke([general_prompt, HumanMessage(transcript(state["messages"]))])
            return {"messages": [AIMessage(content=reply.content, name="general")]}

        graph = StateGraph(State)
        graph.add_node("router", router)
        graph.add_node("general", general)
        for name, tool_names in AGENT_TOOLS.items():
            # Tools in a fixed order + a system prompt that never changes between turns = a cacheable prefix.
            prompt = system(prompts.load(name, categories=", ".join(categories)))
            graph.add_node(name, create_react_agent(llm(agent_model, name), self.toolbox.pick(tool_names),
                                                    prompt=prompt, name=name))
            graph.add_edge(name, END)
        graph.add_edge(START, "router")
        graph.add_conditional_edges("router", lambda s: s["intent"], {i: i for i in INTENTS})
        graph.add_edge("general", END)
        # MemorySaver keeps each chat's history in memory, keyed by session id.
        self.graph = graph.compile(checkpointer=MemorySaver())

    async def run(self, session_id: str, message: str, trace_id: str | None = None) -> tuple[dict, Trace]:
        """One shopper turn with a trace. Used by the web API, scripts/ask.py and the evals.
        Never raises: a failure comes back as {"error": ...} and an error trace."""
        trace = traces.start("chat", message, session_id, trace_id)
        try:
            result = await self.chat(session_id, message, trace)
            trace.finish("ok", reply=result["reply"])
        except Exception as e:  # noqa: BLE001
            trace.finish("error", error=str(e))
            result = {"reply": "", "intent": "error", "steps": [], "tool_calls": [], "ui": [], "error": str(e)}
        return result, trace

    async def chat(self, session_id: str, message: str, trace: Trace | None = None) -> dict:
        if self.graph is None:
            await self.setup()
        # A fixed root run id: LangSmith stores this turn under the same id, so the trace page can link to it.
        run_id = uuid.uuid4()
        if trace:
            trace.langsmith_run_id = str(run_id)
        config: dict[str, Any] = {"configurable": {"thread_id": session_id}, "run_name": "shopping-agent", "run_id": run_id,
                                  "metadata": {"session_id": session_id}, "recursion_limit": MAX_STEPS}
        if trace:
            config["callbacks"] = [TraceCallback(trace)]
        try:
            state = await self.graph.ainvoke({"messages": [HumanMessage(message)]}, config=config)
        except GraphRecursionError:
            if trace:
                span = trace.add_span(trace.root, "harness", "Step limit reached", limit=MAX_STEPS)
                trace.end_span(span, "error", output=STEP_LIMIT_REPLY)
            return {"reply": STEP_LIMIT_REPLY, "intent": "unknown", "steps": [], "tool_calls": [], "ui": [],
                    "step_limit": True}
        # Collect what happened in this turn (everything after the latest shopper message).
        messages = state["messages"]
        start = max(i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
        turn = messages[start + 1:]
        reply = next((m.content for m in reversed(turn) if isinstance(m, AIMessage) and m.content), "")
        steps = [c["name"] for m in turn if isinstance(m, AIMessage) for c in m.tool_calls]
        outputs = {m.tool_call_id: str(m.content) for m in turn if isinstance(m, ToolMessage)}
        tool_calls = [{"name": c["name"], "args": c["args"], "output": outputs.get(c["id"], "")}
                      for m in turn if isinstance(m, AIMessage) for c in m.tool_calls]
        cards: dict[str, dict] = {}
        for m in turn:
            if isinstance(m, ToolMessage) and isinstance(m.artifact, dict) and m.artifact.get("resourceUri"):
                card = {k: v for k, v in m.artifact.items() if k != "mcp"}
                cards[card["resourceUri"]] = card  # keep the latest card of each kind
        return {"reply": reply if isinstance(reply, str) else str(reply), "intent": state["intent"],
                "steps": steps, "tool_calls": tool_calls, "ui": list(cards.values())}
