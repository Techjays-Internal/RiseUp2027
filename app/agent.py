"""Shopping agent: a planner, a handoff loop and four specialist agents, built with LangGraph,
wrapped in the Week 2 harness.

    shopper message
          │
       planner ── one small LLM call: split the message into steps, one specialist each (max 3),
          │       lasting facts about the shopper for semantic memory, and the retrieval gate
          │       (does this turn need semantic + episodic memory?)
       handoff ◄──────────────┐   pops the next step and hands it over with what is already done
          │                   │
   ┌──────┼──────────┬────────┴──┐
discovery  orders   support   general    each specialist: context builder → LLM ⇄ hardened MCP tools
          │
         END   (no steps left)

Harness (app/harness.py, app/context.py, app/memory.py), in the order a turn meets it:
    memory + context builder  before every LLM call: profile facts, past sessions, playbooks, latest
                              products, history trimmed and summarised to fit CONTEXT_TOKENS
    budget                    before every LLM call and tool call: caps, loop detection, clean stop
    tool hardening            around every MCP call: schema check, timeout, retries, error envelope
    guardrails                writes wait for the shopper's yes (LangGraph interrupt); tool output is
                              untrusted; the reply's ids and prices are checked against tool results
    session state             the checkpointer is saved to disk after every turn
    consolidation             every CONSOLIDATE_EVERY exchanges, one background LLM call distills the chat log
                              into facts and episode summaries (its own trace, kind "consolidation")
"""

import asyncio
import json
import os
import re
import time
import uuid
from typing import Any, NotRequired

import httpx
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.messages.ai import add_usage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import create_react_agent
from langgraph.prebuilt.chat_agent_executor import AgentState
from langgraph.types import Command, interrupt
from mcp import Client

from app import harness, prompts
from app.context import PAST_RE, ContextBuilder, latest_products, system_message
from app.memory import CONSOLIDATE_EVERY, CONSOLIDATION_PROMPT, FileSaver, Memory, memory_dir, parse_consolidation
from app.trace_callback import TraceCallback
from app.tracing import Trace, traces

INTENTS = ["discovery", "orders", "support", "general"]
MAX_PLAN_STEPS = 3
DEFAULT_USER = os.getenv("SHOPPER_ID", "demo-shopper")  # the store has one demo shopper

# Graph super-steps per turn: only a backstop now. The real caps are in the budget (app/harness.py).
MAX_STEPS = int(os.getenv("MAX_STEPS", "40"))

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
LLM_TIMEOUT_S, LLM_RETRIES = float(os.getenv("LLM_TIMEOUT_S", "90")), int(os.getenv("LLM_RETRIES", "2"))


class GatewayChat(ChatOpenAI):
    """The gateway emulates tool calls, so a small model sometimes reports a tool as unavailable without calling it.
    The harness catches that and asks once more (harness.false_outage)."""

    async def _agenerate(self, messages: list, *args: Any, **kwargs: Any) -> Any:
        result = await super()._agenerate(messages, *args, **kwargs)
        first = result.generations[0].message
        last_human = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=0)
        called = any(isinstance(m, ToolMessage) for m in messages[last_human:])
        if not kwargs.get("tools") or first.tool_calls or not harness.false_outage(str(first.content), called):
            return result
        again = await super()._agenerate([*messages, AIMessage(str(first.content)), HumanMessage(harness.OUTAGE_NUDGE)],
                                         *args, **kwargs)
        second = again.generations[0].message
        second.usage_metadata = add_usage(first.usage_metadata, second.usage_metadata)  # both calls are paid for
        return again


def llm(model: str, cache_key: str) -> Any:
    """The chat model for one agent. Timeout + retries with exponential backoff (the client's own) on every call."""
    if PROVIDER == "anthropic":
        from langchain_anthropic import ChatAnthropic  # only needed for this provider
        return ChatAnthropic(model=model, max_retries=LLM_RETRIES, timeout=LLM_TIMEOUT_S, max_tokens=1024)
    if PROVIDER == "openai":
        return ChatOpenAI(model=model, max_retries=LLM_RETRIES, timeout=LLM_TIMEOUT_S,
                          model_kwargs={"prompt_cache_key": f"commerce-agent-kit:{cache_key}"})
    return GatewayChat(
        model=model,
        base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
        api_key=os.getenv("LLM_API_KEY", "local-dev"),
        max_retries=LLM_RETRIES,
        timeout=LLM_TIMEOUT_S,
    )


def system(text: str) -> SystemMessage:
    """A fixed system prompt (the planner's). For Anthropic it carries a cache breakpoint."""
    return system_message(PROVIDER)(text, "")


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
    """Loads tools from the MCP server and wraps each one in the tool harness."""

    def __init__(self, url: Any):
        self.url = url  # Streamable HTTP URL, or an MCPServer instance (in-process, used by evals/CLI)
        self.tools: dict[str, StructuredTool] = {}
        self.schemas: dict[str, dict] = {}
        self.ui_uri: dict[str, str | None] = {}
        self.visibility: dict[str, list[str]] = {}

    async def _request(self, send) -> Any:
        """One MCP request (list tools, call a tool, read a card) with the harness timeout. Every MCP request goes
        through here, including the harness's own lookups and the store page's card buttons."""
        async def go() -> Any:
            async with Client(self.url) as client:
                return await send(client)
        return await asyncio.wait_for(go(), harness.TOOL_TIMEOUT_S)

    async def load(self) -> None:
        listed = await self._request(lambda c: c.list_tools())
        for t in listed.tools:
            ui = (t.meta or {}).get("ui") or {}
            self.ui_uri[t.name] = ui.get("resourceUri")
            self.visibility[t.name] = ui.get("visibility", ["model", "app"])
            self.schemas[t.name] = t.input_schema
            self.tools[t.name] = self._wrap(t)

    async def call(self, name: str, arguments: dict) -> Any:
        return await self._request(lambda c: c.call_tool(name, arguments))

    async def call_timed(self, name: str, arguments: dict) -> tuple[Any, str, dict]:
        """Call a tool and return (result, its text, a timing record for the trace)."""
        started = time.time() * 1000
        result = await self.call(name, arguments)
        text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
        record = {"server": "commerce MCP server", "tool": name, "arguments": arguments, "text": text,
                  "is_error": bool(result.is_error), "start": started, "end": time.time() * 1000}
        return result, text, record

    async def read_resource(self, uri: str) -> Any:
        return await self._request(lambda c: c.read_resource(uri))

    async def _data(self, name: str, args: dict) -> dict | None:
        """Structured result of a read-only lookup the harness makes for itself (e.g. to word a confirmation)."""
        try:  # read-only, so it gets the same retries with backoff as the agent's own tool calls
            result, _ = await harness.call_with_retries(name, lambda: self.call(name, args), is_write=False)
        except Exception:  # noqa: BLE001
            return None
        data = result.structured_content if not result.is_error else None
        return data.get("result", data) if isinstance(data, dict) else None

    async def confirmation(self, name: str, args: dict) -> tuple[str | None, str | None]:
        """(question to ask the shopper, or an error that makes asking pointless)."""
        if name == "add_to_cart":
            p = await self._data("get_product_details", {"product_id": args["product_id"]})
            if not p:
                return None, harness.error("not_found", f"No product with id {args['product_id']}.",
                                           "Use an id from <latest_products> or search again.")
            q = args.get("quantity", 1)
            return f"Add {q} × {p['title'][:80]} (${p['price']} each) to your cart?", None
        cart = await self._data("view_cart", {}) or {"items": [], "total": 0}
        if name == "remove_from_cart":
            item = next((i for i in cart["items"] if i["id"] == args["product_id"]), None)
            if not item:
                inside = ", ".join(f"{i['id']} ({i['title'][:40]})" for i in cart["items"]) or "nothing"
                return None, harness.error("not_in_cart", f"{args['product_id']} is not in the cart.",
                                           f"Tell the shopper; the cart has: {inside}.")
            return f"Remove {item['title'][:80]} from your cart?", None
        if not cart["items"]:
            return None, harness.error("empty_cart", "The cart is empty.", "Nothing to order; tell the shopper.")
        n = sum(i["quantity"] for i in cart["items"])
        return f"Place an order for {n} item(s), total ${cart['total']}, paid cash on delivery?", None

    def _wrap(self, tool: Any) -> StructuredTool:
        name, ui_uri, schema = tool.name, self.ui_uri.get(tool.name), tool.input_schema
        is_write = name in harness.WRITE_TOOLS

        async def run(**kwargs: Any) -> tuple[str, dict]:
            artifact: dict[str, Any] = {}
            # 1. budget: tool-call cap and loop detection
            if blocked := harness.count_tool_call(name) or harness.loop_check(name, kwargs):
                return blocked, artifact
            # 2. tool hardening: validate the arguments before anything runs
            if problems := harness.validate(schema, kwargs):
                harness.mark("tools", f"Schema check failed · {name}", "blocked", "; ".join(problems))
                return harness.error("invalid_arguments", "; ".join(problems) + ".",
                                     "Fix the arguments (or ask the shopper) and call again.", retryable=True), artifact
            # 3. guardrail: writes wait for the shopper's yes
            if is_write:
                question, problem = await self.confirmation(name, kwargs)
                if problem:
                    harness.mark("guardrail", f"Write refused before asking · {name}", "blocked", problem)
                    return problem, artifact
                run_ = harness.current()
                if not (run_ and run_.resuming):
                    harness.mark("guardrail", f"Confirmation required · {name}", "acted", question)
                approved = interrupt({"tool": name, "args": kwargs, "question": question})
                harness.mark("guardrail", f"Shopper {'confirmed' if approved else 'declined'} · {name}",
                             "pass" if approved else "blocked", question)
                if not approved:
                    return (f"The shopper declined: {name} was NOT done. Tell them it was cancelled; "
                            "do not try again unless they ask."), artifact
            # 4. tool hardening: timeout, retries with backoff, result shape
            started = time.time() * 1000
            try:
                result, attempts = await harness.call_with_retries(name, lambda: self.call(name, kwargs), is_write)
            except harness.ToolFault as e:
                harness.mark("tools", f"Tool failed · {name}", "fail", str(e))
                hint = ("It may or may not have been applied: call view_cart to check before trying again."
                        if is_write else "Tell the shopper this part is unavailable right now. Do not guess.")
                return harness.error("tool_unavailable", f"{name} failed: {e}.", hint), artifact
            text = "\n".join(c.text for c in result.content if getattr(c, "type", "") == "text")
            artifact["mcp"] = {"server": "commerce MCP server", "tool": name, "arguments": kwargs, "text": text,
                               "is_error": bool(result.is_error), "start": started, "end": time.time() * 1000}
            if result.is_error:
                message = harness.clean_server_error(text)
                harness.mark("tools", f"Tool error returned to the model · {name}", "acted", message)
                return harness.error("tool_error", message, "Read the message, fix the call or tell the shopper."), \
                    artifact
            if is_write and (run_ := harness.current()):
                run_.state_version += 1
            empty = name == "search_products" and not (result.structured_content or {}).get("products")
            harness.mark("tools", f"Tool guard · {name}", "acted" if empty or attempts > 1 else "pass",
                         f"schema ok · attempt {attempts} · result shape ok" + (" · empty result" if empty else ""))
            # 5. guardrail: tool output is untrusted data
            text = harness.untrusted(name, text)
            if ui_uri:
                artifact.update({"tool": name, "resourceUri": ui_uri, "arguments": kwargs,
                                 "result": result.model_dump(mode="json", by_alias=True, exclude_none=True)})
                text += "\n[Shown to the shopper as an interactive card.]"
            return text, artifact

        return StructuredTool(name=name, description=tool.description or name, args_schema=tool.input_schema,
                              coroutine=run, response_format="content_and_artifact")

    def pick(self, names: list[str]) -> list[StructuredTool]:
        return [self.tools[n] for n in names]


class State(MessagesState):
    intent: str  # the first specialist of the plan (Week 1 field, kept for the UI and evals)
    plan: list  # steps still to do this turn: [{agent, task, n, of}]
    current: dict | None  # the step being worked on
    done: list  # steps finished this turn, with their reply


class SpecialistState(AgentState):
    current: NotRequired[dict | None]
    done: NotRequired[list]


ADD_RE = re.compile(r"\b(add|buy|put)\b", re.IGNORECASE)


def parse_plan(text: str, shopper: str, shown: bool = True) -> tuple[list[dict], dict, str | None]:
    """(steps, facts, problem). Accepts the Week 1 {"intent": ...} shape too.

    shown=False means no product list is in this chat yet: then "add <a product>" cannot go to orders (it has no
    search tool and would have to guess an id), so it is moved to discovery, which can find the product first.
    """
    match = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return [{"agent": "general", "task": shopper}], {}, f"planner reply is not JSON: {text[:120]!r}"
    raw = data.get("steps") or ([{"agent": data["intent"], "task": shopper}] if data.get("intent") else [])
    steps: list[dict] = []
    fixed: list[str] = []
    for s in raw if isinstance(raw, list) else []:
        if not isinstance(s, dict) or s.get("agent") not in INTENTS:
            continue
        task = str(s.get("task") or shopper)[:200]
        if s["agent"] == "orders" and not shown and ADD_RE.search(task):
            s = {**s, "agent": "discovery"}
            fixed.append(task)
        if steps and steps[-1]["agent"] == s["agent"]:
            steps[-1]["task"] += f"; then {task}"  # one specialist twice in a row = one step
        else:
            steps.append({"agent": s["agent"], "task": task})
    problem = None if steps else f"no valid steps in {str(raw)[:120]}"
    if fixed and not problem:
        harness.mark("plan", "Plan fixed · add moved orders → discovery", "acted",
                     "no product list shown yet, so the product must be found first: " + "; ".join(fixed))
    steps = steps[:MAX_PLAN_STEPS] or [{"agent": "general", "task": shopper}]
    facts = data.get("facts") if isinstance(data.get("facts"), dict) else {}
    return steps, facts, problem


def wants_memory(text: str) -> bool | None:
    """The planner's retrieval-gate answer ("memory": true/false), or None if it gave none."""
    m = re.search(r'"memory"\s*:\s*(true|false)', text)
    return None if not m else m.group(1) == "true"


def retrieval_gate(wants: bool | None, shopper: str, steps: list[dict]) -> tuple[bool, str]:
    """(open?, why). The planner's answer, with two overrides that keep memory evals safe: a message about
    the past always opens the gate, and so does a product search when the planner gave no answer."""
    if PAST_RE.search(shopper):
        return True, "the message refers to an earlier session"
    if wants is not None:
        return wants, "planner: " + ("this turn benefits from what is stored about the shopper" if wants
                                     else "the message stands on its own")
    if any(s["agent"] == "discovery" for s in steps):
        return True, "no planner answer; a product search uses the shopper's budget and likes"
    return False, "no planner answer and nothing in the plan needs stored memory"


class ShoppingAgent:
    def __init__(self, mcp_url: Any):
        self.toolbox = MCPToolbox(mcp_url)
        self.memory = Memory()
        self.context = ContextBuilder(self.memory)
        self.saver = FileSaver(memory_dir() / "checkpoints.pkl")
        self.system = system_message(PROVIDER)
        self.reported: dict[str, int] = {}  # session -> messages already reported (across a confirmation pause)
        self.graph = None
        self.consolidation_llm = None
        self._consolidating: set[str] = set()  # users with a consolidation running
        self._tasks: set[asyncio.Task] = set()  # keep background tasks referenced until they finish

    async def setup(self) -> None:
        await self.toolbox.load()
        listed = await self.toolbox.call("list_categories", {})
        categories = (listed.structured_content or {}).get("result") or [c.text for c in listed.content]
        agent_model, planner_model = os.getenv("AGENT_MODEL", "claude"), os.getenv("ROUTER_MODEL", "claude/haiku")
        planner_llm, planner_prompt = llm(planner_model, "planner"), system(prompts.load("planner"))
        self.consolidation_llm = llm(planner_model, "consolidation")

        async def planner(state: State) -> dict:
            shopper = str(state["messages"][-1].content)
            harness.before_llm_call("planner")
            text = self.context.for_planner(state["messages"])
            reply = await planner_llm.ainvoke([planner_prompt, HumanMessage(text)])
            steps, facts, problem = parse_plan(str(reply.content), shopper, bool(latest_products(state["messages"])))
            if problem:
                harness.mark("plan", "Plan fallback → general", "fail", problem)
            for i, s in enumerate(steps, 1):
                s.update(n=i, of=len(steps))
            harness.mark("plan", f"Plan · {len(steps)} step{'s' if len(steps) > 1 else ''}: "
                         + " → ".join(s["agent"] for s in steps), "acted" if len(steps) > 1 else "pass",
                         "\n".join(f"{s['n']}. {s['agent']}: {s['task']}" for s in steps), steps=steps)
            run = harness.current()
            if run and not run.resuming:
                gate, why = retrieval_gate(wants_memory(str(reply.content)), shopper, steps)
                run.gate = gate
                harness.mark("memory", f"Retrieval gate · {'retrieve' if gate else 'skip'}", "acted" if gate else "pass",
                             why + (" → semantic + episodic memory loaded for the specialists" if gate else
                                    " → specialists get no semantic or episodic memory"),
                             memory="gate", op="read", used=gate, agent="planner")
            self.memory.guard_sensitive(shopper)
            if run:
                self.memory.remember(run.user_id, run.session_id, facts, shopper)
            return {"plan": steps, "done": [], "current": None, "intent": steps[0]["agent"]}

        async def handoff(state: State) -> dict:
            done, plan, cur = list(state.get("done") or []), list(state.get("plan") or []), state.get("current")
            if cur:
                reply = next((str(m.content) for m in reversed(state["messages"])
                              if isinstance(m, AIMessage) and m.content and not m.tool_calls), "")
                done.append({**cur, "reply": reply[:300]})
            nxt = plan.pop(0) if plan else None
            if nxt and nxt["of"] > 1:
                harness.mark("plan", f"Handoff → {nxt['agent']} (step {nxt['n']}/{nxt['of']})", "acted",
                             f"task: {nxt['task']}" + (f"\nalready done: {', '.join(d['agent'] for d in done)}"
                                                       if done else ""))
            return {"done": done, "plan": plan, "current": nxt}

        general_llm, general_static = llm(agent_model, "general"), prompts.load("general")

        async def general(state: State) -> dict:
            note = harness.before_llm_call("general")
            reply = await general_llm.ainvoke(self.context.for_specialist("general", state, general_static,
                                                                          self.system, note))
            return {"messages": [AIMessage(content=reply.content, name="general")]}

        def context_hook(name: str, static: str):
            async def pre_model_hook(state: dict) -> dict:
                note = harness.before_llm_call(name)  # budget: may raise BudgetStop
                return {"llm_input_messages": self.context.for_specialist(name, state, static, self.system, note)}
            return pre_model_hook

        graph = StateGraph(State)
        graph.add_node("planner", planner)
        graph.add_node("handoff", handoff)
        graph.add_node("general", general)
        for name, tool_names in AGENT_TOOLS.items():
            # Tools in a fixed order + a system prompt that never changes = a cacheable prefix; the per-call
            # context block comes after it.
            static = prompts.load(name, categories=", ".join(categories))
            graph.add_node(name, create_react_agent(llm(agent_model, name), self.toolbox.pick(tool_names),
                                                    pre_model_hook=context_hook(name, static),
                                                    state_schema=SpecialistState, name=name))
            graph.add_edge(name, "handoff")
        graph.add_edge(START, "planner")
        graph.add_edge("planner", "handoff")
        graph.add_conditional_edges("handoff", lambda s: s["current"]["agent"] if s.get("current") else END,
                                    {**{i: i for i in INTENTS}, END: END})
        graph.add_edge("general", "handoff")
        self.graph = graph.compile(checkpointer=self.saver)

    async def run(self, session_id: str, message: str, trace_id: str | None = None,
                  user_id: str | None = None) -> tuple[dict, Trace]:
        """One shopper turn with a trace. Used by the web API, scripts/ask.py and the evals.
        Never raises: a failure comes back as {"error": ...} and an error trace."""
        trace = traces.start("chat", message, session_id, trace_id)
        try:
            result = await self.chat(session_id, message, trace, user_id)
            trace.finish("ok", reply=result["reply"])
        except Exception as e:  # noqa: BLE001
            trace.finish("error", error=str(e))
            result = {"reply": "", "intent": "error", "plan": [], "steps": [], "tool_calls": [], "ui": [],
                      "error": str(e)}
        return result, trace

    async def chat(self, session_id: str, message: str, trace: Trace | None = None, user_id: str | None = None) -> dict:
        if self.graph is None:
            await self.setup()
        run = harness.start_run(trace, session_id, user_id or DEFAULT_USER)
        # A fixed root run id: LangSmith stores this turn under the same id, so the trace page can link to it.
        run_id = uuid.uuid4()
        if trace:
            trace.langsmith_run_id = str(run_id)
        config: dict[str, Any] = {"configurable": {"thread_id": session_id}, "run_name": "shopping-agent",
                                  "run_id": run_id, "metadata": {"session_id": session_id},
                                  "recursion_limit": MAX_STEPS}
        if trace:
            config["callbacks"] = [TraceCallback(trace)]
        snap = await self.graph.aget_state(config)
        before = self.reported.pop(session_id, None) or len((snap.values or {}).get("messages", []))
        stopped = None
        try:
            if snap.interrupts:  # the previous turn is waiting for the shopper's yes / no
                answer = harness.confirmation_answer(message)
                run.resuming = True
                harness.mark("guardrail", f"Confirmation answer: {answer}", "pass" if answer == "yes" else "blocked",
                             f"shopper said {message!r} → " + ("go ahead" if answer == "yes" else "cancel"),
                             parent=trace.root if trace else None)
                await self.graph.ainvoke(Command(resume={i.id: answer == "yes" for i in snap.interrupts}), config)
                if answer == "other" and not (await self.graph.aget_state(config)).interrupts:
                    run.resuming = False  # not a yes/no: cancel, then handle it as a new request
                    await self.graph.ainvoke({"messages": [HumanMessage(message)]}, config)
            else:
                await self.graph.ainvoke({"messages": [HumanMessage(message)]}, config)
        except harness.BudgetStop as e:
            stopped = str(e)
        except GraphRecursionError:
            stopped = f"graph step limit ({MAX_STEPS})"
            harness.mark("budget", "Graph step limit reached", "stop", stopped, parent=trace.root if trace else None)
        return await self._result(session_id, message, config, before, stopped)

    def log_and_maybe_consolidate(self, user: str, session: str, message: str, reply: str, root: str | None) -> None:
        """Append the exchange to the chat log; every CONSOLIDATE_EVERY exchanges, distill it in the background."""
        queued = self.memory.log_exchange(user, session, message, reply)
        due = CONSOLIDATE_EVERY > 0 and queued >= CONSOLIDATE_EVERY and user not in self._consolidating
        harness.mark("memory", f"Chat log · {queued}/{CONSOLIDATE_EVERY} exchanges queued"
                     + (" → consolidation started" if due else ""), "acted" if due else "pass",
                     f"exchange appended to chat_log.json; consolidation runs every {CONSOLIDATE_EVERY} exchanges "
                     "in the background (its own trace)", parent=root, memory="consolidation", op="write",
                     used=due, agent="end of turn", file=f"{user}/chat_log.json")
        if due:
            task = asyncio.create_task(self.consolidate(user))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def consolidate(self, user: str = DEFAULT_USER) -> Trace | None:
        """Distill the queued chat log into semantic facts (through the memory write guard) and a summary on each
        session's episode. One small LLM call, traced as its own trace of kind "consolidation"."""
        if self.graph is None:
            await self.setup()
        log = [e for e in self.memory.chat_log(user) if not e["consolidated"]]
        if not log or user in self._consolidating:
            return None
        self._consolidating.add(user)
        trace = traces.start("consolidation", f"Consolidate {len(log)} exchanges into memory", "memory")
        harness.start_run(trace, "memory", user)
        try:
            text = "\n".join(f"[{e['at']}] Shopper: {e['shopper']}\nAssistant: {e['assistant'][:300]}" for e in log)
            reply = await self.consolidation_llm.ainvoke([HumanMessage(CONSOLIDATION_PROMPT + text)],
                                                         config={"callbacks": [TraceCallback(trace)],
                                                                 "run_name": "consolidation"})
            facts, summary = parse_consolidation(str(reply.content))
            said = " ".join(e["shopper"] for e in log)  # the write guard checks values against the shopper's words
            self.memory.remember(user, "consolidation", facts, said)
            sessions = self.memory.store_consolidation(user, len(log), summary)
            harness.mark("memory", f"Consolidation · {len(log)} exchanges → {len(facts)} facts, "
                         f"{'1 summary' if summary else 'no summary'}", "acted", (summary or "(no summary)")
                         + f"\nsummary saved on {len(sessions)} session episode(s)", memory="consolidation",
                         op="write", used=True, agent="consolidation", file=f"{user}/episodes.json")
            trace.finish("ok", reply=summary)
        except Exception as e:  # noqa: BLE001  (background work: a failure stays in its trace)
            trace.finish("error", error=str(e))
        finally:
            self._consolidating.discard(user)
        return trace

    async def _result(self, session_id: str, message: str, config: dict, before: int, stopped: str | None) -> dict:
        run = harness.current()
        snap = await self.graph.aget_state(config, subgraphs=True)
        messages = list(snap.values.get("messages", []))
        for task in snap.tasks:  # a specialist paused mid-run: its messages live in its own (subgraph) state
            if task.interrupts and task.state is not None and hasattr(task.state, "values"):
                messages = list(task.state.values.get("messages", messages))
        new = messages[before:]
        confirm = None
        if snap.interrupts:
            confirm = snap.interrupts[0].value
            # Next turn (the yes / no) reports again from the paused tool call, now with its real result.
            self.reported[session_id] = max((i for i, m in enumerate(messages)
                                             if isinstance(m, AIMessage) and m.tool_calls), default=len(messages))
        outputs = {m.tool_call_id: str(m.content) for m in new if isinstance(m, ToolMessage)}
        tool_calls = [{"name": c["name"], "args": c["args"],
                       "output": outputs.get(c["id"], "(waiting for the shopper's confirmation)")}
                      for m in new if isinstance(m, AIMessage) for c in m.tool_calls]
        replies = [str(m.content) for m in new if isinstance(m, AIMessage) and m.content and not m.tool_calls]
        if stopped:
            done = ", ".join(f"{c['name']}" for c in tool_calls) or "nothing yet"
            stop_text = (f"I had to stop here ({stopped}). What I finished: {done}. "
                         "Could you ask for the rest in a separate message?")
            replies.append(stop_text)
            await self.graph.aupdate_state(config, {"messages": [AIMessage(stop_text, name="harness")], "plan": [],
                                                    "current": None}, as_node="handoff")
        if confirm:
            replies.append(f"{confirm['question']} (yes / no)")
        reply = "\n\n".join(replies)
        cards: dict[str, dict] = {}
        for m in new:
            if isinstance(m, ToolMessage) and isinstance(m.artifact, dict) and m.artifact.get("resourceUri"):
                card = {k: v for k, v in m.artifact.items() if k != "mcp"}
                cards[card["resourceUri"]] = card  # keep the latest card of each kind
        values = snap.values or {}
        plan = [s["agent"] for s in (values.get("done") or [])] + (
            [values["current"]["agent"]] if values.get("current") else [])
        # guardrail: everything the reply states as fact must come from a tool result or memory
        seen = " ".join(str(m.content) for m in messages if isinstance(m, ToolMessage))
        if run:
            if not stopped:
                harness.mark("budget", "Budget check · within caps", "acted" if run.wrap_up else "pass",
                             harness.budget_status(), parent=run.trace.root if run.trace else None)
            harness.grounding(reply, seen + " " + " ".join(run.memory_texts))
            root = run.trace.root if run.trace else None
            if not confirm:
                self.log_and_maybe_consolidate(run.user_id, session_id, message, reply, root)
                ep = self.memory.record_turn(run.user_id, session_id, message, plan, tool_calls)
                harness.mark("memory", f"Episodic · session summary saved ({ep['outcome']})", "acted",
                             f"session {session_id}: asked {len(ep['asked'])}× · {len(ep['products'])} products seen · "
                             f"{len(ep['added'])} added · outcome: {ep['outcome']}", parent=root, memory="episodic",
                             op="write", used=True, agent="end of turn", file=f"{run.user_id}/episodes.json")
            else:
                harness.mark("memory", "Episodic · saved after the shopper answers", "pass",
                             "the turn is paused on a confirmation; the session summary is written when it finishes",
                             parent=root, memory="episodic", op="write", used=False, agent="end of turn",
                             file=f"{run.user_id}/episodes.json")
        self.saver.flush()  # session state survives a restart
        if run:
            harness.mark("memory", "Session state · checkpoint saved", "pass",
                         f"chat {session_id}: {len(messages)} messages" + (" · paused on a confirmation" if confirm else "")
                         + " · LangGraph checkpoint pickled to disk", parent=run.trace.root if run.trace else None,
                         memory="session", op="write", used=True, agent="end of turn", file="checkpoints.pkl")
        if run and run.trace:
            t = run.trace
            t.intent, t.plan, t.budget = values.get("intent"), plan, harness.budget_status()
        return {"reply": reply, "intent": values.get("intent", "unknown"), "plan": plan,
                "steps": [c["name"] for c in tool_calls], "tool_calls": tool_calls, "ui": list(cards.values()),
                "confirm": confirm, "budget_stop": stopped, "step_limit": bool(stopped and "graph step" in stopped),
                "cost": round(run.cost, 5) if run else 0, "usage": harness.budget_status()}
