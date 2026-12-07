"""Shopping agent, hand-written: an intent router plus three specialists, with NO agent framework.

Week 1, Tuesday: the loop written by hand before choosing a framework (also on branch `raw-loop`).
Same behaviour as the LangGraph version in app/agent.py, but the orchestration is a plain Python
loop over the OpenAI chat-completions API. Run it: uv run python raw_loop/ask.py "show my cart"

    router (one LLM call -> intent)
      -> specialist loop: LLM -> tool_calls -> MCP -> tool results -> LLM ... until no tool_calls

What we had to hand-roll that LangGraph / LangChain gave us for free:
- Tool schema conversion: MCP inputSchema -> OpenAI function format, per specialist.
- Message / tool-call bookkeeping: assistant tool_calls must be echoed back verbatim and every
  tool_call_id answered with a "tool" message, in order, or the next call is rejected.
  Arguments arrive as a JSON *string* that we must parse (and may be invalid).
- Per-session state: a plain dict session_id -> messages. Lost on restart, grows without bound,
  no locking if two requests for one session overlap.
- Retries / timeouts: only what the SDK does; no per-node retry policy.
- Max steps: our own MAX_STEPS counter and fallback reply (LangGraph has recursion_limit).
- Tracing by hand: every span (router, agent, LLM, tool, MCP, UI card) is opened and closed
  explicitly; no callbacks, no LangSmith.
- No checkpoint / interrupt: "confirm before checkout" would need us to persist a paused loop
  and resume it on the next request ourselves.
- No streaming of tokens or intermediate steps.
"""

import json
import os
import re
import time
from typing import Any

from mcp import Client
from openai import AsyncOpenAI

from app.tracing import Trace, _short, add_service_spans

MAX_STEPS = 8  # LLM calls per specialist turn before we give up

INTENTS = ["discovery", "orders", "support", "general"]

# Which MCP tools each specialist may use.
AGENT_TOOLS = {
    "discovery": ["search_products", "get_product_details", "compare_products", "add_to_cart"],
    "orders": ["view_cart", "add_to_cart", "remove_from_cart", "checkout", "list_orders", "get_order_status"],
    "support": ["list_orders", "get_order_status", "check_return_eligibility", "get_store_policy"],
}

STYLE = (
    "You are the shopping assistant of RiseUp Store. Prices are in US dollars. "
    "Tool results that show up as cards appear right below your message, so do NOT repeat product lists, "
    "prices or order details in your text (say 'below' if you refer to them). Reply in 1-3 short sentences: highlight a recommendation, say what you did, "
    "or ask one question. Never invent products, ids, prices or order details; only use what tools returned. "
    "Product ids look like B07J1TD61J; find them in earlier tool results when the shopper says 'the second one' etc."
)

PROMPTS = {
    "discovery": STYLE + (
        "\n\nYou are the product discovery specialist. Shoppers describe needs, not keywords "
        "(e.g. 'a gift for my brother who games, under $60'). Turn the intent into concrete product keywords and filters "
        "and call search_products right away. If results are poor, try one different keyword. "
        "Only ask a clarifying question if the request has no clue at all about what kind of product is wanted. "
        "Use compare_products when asked to compare, get_product_details for questions about one product, "
        "and add_to_cart when the shopper asks to add something. Store categories: {categories}."
    ),
    "orders": STYLE + (
        "\n\nYou are the cart and orders specialist. Show the cart with view_cart, add or remove items, "
        "and track orders with list_orders / get_order_status. Call checkout only when the shopper clearly asks to "
        "place or confirm the order; payment is cash on delivery."
    ),
    "support": STYLE + (
        "\n\nYou are the customer support specialist for returns, refunds, shipping and payment questions. "
        "For a return question about an order, call check_return_eligibility (call list_orders first if you need the "
        "order id). For general questions call get_store_policy. Base every answer on tool results."
    ),
    "general": STYLE + (
        "\n\nThe shopper is chatting or asking what you can do. Briefly explain that you can find products from a "
        "description, compare them, manage the cart and checkout, track orders and answer return or shipping questions."
    ),
}

ROUTER_PROMPT = """Classify the shopper's latest message into exactly one intent:
- discovery: looking for, browsing, recommending, comparing products, or questions about a product
- orders: cart (show/add/remove), placing an order, checkout, order history, tracking an order
- support: returns, refunds, return eligibility, shipping/payment/store policy questions
- general: greetings, thanks, what can you do, anything else
Use the conversation for context ("add the second one" = orders).
Answer with JSON only, like {"intent": "discovery"}."""


class MCPToolbox:
    """Loads tools from the MCP server and converts them to OpenAI function schemas."""

    def __init__(self, url: str):
        self.url = url
        self.tools: dict[str, dict] = {}  # name -> OpenAI tool schema
        self.ui_uri: dict[str, str | None] = {}
        self.visibility: dict[str, list[str]] = {}

    async def load(self) -> None:
        async with Client(self.url) as client:
            listed = await client.list_tools()
        for t in listed.tools:
            ui = (t.meta or {}).get("ui") or {}
            self.ui_uri[t.name] = ui.get("resourceUri")
            self.visibility[t.name] = ui.get("visibility", ["model", "app"])
            self.tools[t.name] = {"type": "function", "function": {
                "name": t.name, "description": t.description or t.name,
                "parameters": t.input_schema or {"type": "object", "properties": {}}}}

    async def call(self, name: str, arguments: dict) -> Any:
        async with Client(self.url) as client:
            return await client.call_tool(name, arguments)

    async def read_resource(self, uri: str) -> Any:
        async with Client(self.url) as client:
            return await client.read_resource(uri)

    async def run(self, name: str, args: dict) -> tuple[str, dict]:
        """Call one tool. Returns (text for the LLM, artifact with MCP timing and the optional UI card)."""
        started = time.time() * 1000
        try:
            result = await self.call(name, args)
            text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
            is_error = bool(result.is_error)
        except Exception as e:  # a transport error would otherwise kill the whole turn  # noqa: BLE001
            result, text, is_error = None, str(e), True
        artifact: dict[str, Any] = {"mcp": {
            "server": "commerce MCP server", "tool": name, "arguments": args, "text": text,
            "is_error": is_error, "start": started, "end": time.time() * 1000}}
        if is_error:
            return f"ERROR: {text}", artifact
        if uri := self.ui_uri.get(name):
            artifact.update(tool=name, resourceUri=uri, arguments=args,
                            result=result.model_dump(mode="json", by_alias=True, exclude_none=True))
            text += "\n[Shown to the shopper as an interactive card.]"
        return text, artifact


def transcript(messages: list[dict], turns: int = 6) -> str:
    """Plain-text view of the last few shopper/assistant turns (for the router)."""
    lines = [f"{'Shopper' if m['role'] == 'user' else 'Assistant'}: {m['content']}" for m in messages
             if m.get("content") and (m["role"] == "user" or (m["role"] == "assistant" and not m.get("tool_calls")))]
    return "\n".join(lines[-turns:])


class ShoppingAgent:
    def __init__(self, mcp_url: str):
        self.toolbox = MCPToolbox(mcp_url)
        self.client: AsyncOpenAI | None = None
        self.prompts: dict[str, str] = {}
        self.memory: dict[str, list[dict]] = {}  # session_id -> OpenAI-format messages (hand-rolled)
        self.agent_model = os.getenv("AGENT_MODEL", "claude")
        self.router_model = os.getenv("ROUTER_MODEL", "claude/haiku")

    async def setup(self) -> None:
        await self.toolbox.load()
        listed = await self.toolbox.call("list_categories", {})
        categories = (listed.structured_content or {}).get("result") or [c.text for c in listed.content]
        self.prompts = {k: v.replace("{categories}", ", ".join(categories)) for k, v in PROMPTS.items()}
        self.client = AsyncOpenAI(base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
                                  api_key=os.getenv("LLM_API_KEY", "local-dev"), max_retries=0, timeout=180)

    async def _llm(self, trace: Trace | None, parent: str | None, model: str, messages: list[dict],
                   tools: list[dict] | None = None) -> Any:
        """One chat-completions call, recorded as an llm span."""
        span = trace and trace.add_span(
            parent, "llm", f"LLM · {model}", model=model, service="subAPI (OpenAI-compatible)",
            input=[{"role": m["role"], "content": _short(m.get("content") or "", 600)} for m in messages[-4:]],
            message_count=len(messages))
        try:
            extra = {"tools": tools} if tools else {}
            resp = await self.client.chat.completions.create(model=model, messages=messages, **extra)
        except Exception as e:
            if span:
                trace.end_span(span, "error", error=_short(str(e)))
            raise
        msg, u = resp.choices[0].message, resp.usage
        if span:
            calls = [{"name": c.function.name, "args": c.function.arguments} for c in msg.tool_calls or []]
            trace.end_span(span, output=_short(msg.content or ""), tool_calls=calls or None, tokens={
                "input": u.prompt_tokens if u else 0, "output": u.completion_tokens if u else 0,
                "total": u.total_tokens if u else 0})
        return msg

    async def _route(self, history: list[dict], trace: Trace | None) -> str:
        span = trace and trace.add_span(trace.root, "orchestrator", "Orchestrator (intent router)", agent="router")
        msg = await self._llm(trace, span, self.router_model, [
            {"role": "system", "content": ROUTER_PROMPT}, {"role": "user", "content": transcript(history)}])
        match = re.search(r'"intent"\s*:\s*"(\w+)"', msg.content or "")
        intent = match.group(1) if match and match.group(1) in INTENTS else "general"
        if trace:
            trace.intent = intent
            trace.end_span(span, output=f"routed to: {intent}", routed_to=intent)
        return intent

    async def _specialist(self, intent: str, history: list[dict], trace: Trace | None) -> tuple[str, list[str], dict]:
        """The ReAct loop. Appends assistant/tool messages to history; returns (reply, steps, cards)."""
        span = trace and trace.add_span(trace.root, "agent", f"{intent.capitalize()} agent", agent=intent)
        system = {"role": "system", "content": self.prompts[intent]}
        if intent == "general":  # no tools: one call on the transcript
            msg = await self._llm(trace, span, self.agent_model, [system, {"role": "user", "content": transcript(history)}])
            history.append({"role": "assistant", "content": msg.content or ""})
            if span:
                trace.end_span(span)
            return msg.content or "", [], {}
        tools = [self.toolbox.tools[n] for n in AGENT_TOOLS[intent]]
        steps: list[str] = []
        cards: dict[str, dict] = {}
        for _ in range(MAX_STEPS):
            msg = await self._llm(trace, span, self.agent_model, [system, *history], tools)
            calls = msg.tool_calls or []
            # Echo the assistant message back exactly, including tool_calls, or the next call is rejected.
            assistant: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
            if calls:
                assistant["tool_calls"] = [{"id": c.id, "type": "function", "function": {
                    "name": c.function.name, "arguments": c.function.arguments}} for c in calls]
            history.append(assistant)
            if not calls:
                if span:
                    trace.end_span(span)
                return msg.content or "", steps, cards
            for c in calls:  # every tool_call_id must get a tool message back
                name = c.function.name
                steps.append(name)
                tspan = trace and trace.add_span(span, "tool", name, input=c.function.arguments)
                artifact: dict[str, Any] = {}
                try:
                    args = json.loads(c.function.arguments or "{}")
                except json.JSONDecodeError as e:
                    text = f"ERROR: invalid JSON arguments: {e}"
                else:
                    if name not in AGENT_TOOLS[intent]:
                        text = f"ERROR: tool {name} is not available to this agent"
                    else:
                        text, artifact = await self.toolbox.run(name, args)
                if tspan:
                    trace.end_span(tspan, "error" if text.startswith("ERROR:") else "ok", output=_short(text))
                    add_service_spans(trace, tspan, artifact)
                if artifact.get("resourceUri"):
                    cards[artifact["resourceUri"]] = {k: v for k, v in artifact.items() if k != "mcp"}
                history.append({"role": "tool", "tool_call_id": c.id, "content": text})
        reply = "Sorry, that took more steps than I'm allowed. Could you rephrase or narrow it down?"
        history.append({"role": "assistant", "content": reply})
        if span:
            trace.end_span(span, "error", error=f"stopped after MAX_STEPS={MAX_STEPS}")
        return reply, steps, cards

    async def chat(self, session_id: str, message: str, trace: Trace | None = None) -> dict:
        if self.client is None:
            await self.setup()
        history = self.memory.setdefault(session_id, [])
        history.append({"role": "user", "content": message})
        intent = await self._route(history, trace)
        reply, steps, cards = await self._specialist(intent, history, trace)
        return {"reply": reply, "intent": intent, "steps": steps, "ui": list(cards.values())}
