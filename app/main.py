"""FastAPI app: serves the store page, the chat API, and the MCP server (at /mcp)."""

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # before LangChain imports read LANGSMITH_* settings

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.agent import ShoppingAgent
from app.tracing import add_service_spans, langsmith_project_url, traces
from mcp_server import store
from mcp_server.server import mcp

PORT = int(os.getenv("PORT", "8000"))
WEB = Path(__file__).resolve().parent.parent / "web"

agent = ShoppingAgent(os.getenv("MCP_URL", f"http://127.0.0.1:{PORT}/mcp"))
mcp_http = mcp.streamable_http_app(streamable_http_path="/mcp")


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Commerce Agent Kit", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.middleware("http")
async def no_stale_pages(request, call_next):
    """Pages and their JS/CSS change while developing: make the browser revalidate instead of reusing old copies."""
    response = await call_next(request)
    if request.url.path in ("/", "/trace") or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


class ChatIn(BaseModel):
    session_id: str
    message: str
    trace_id: str | None = None  # set by the page so it can follow progress while it waits


class ToolCallIn(BaseModel):
    name: str
    arguments: dict = {}
    trace_id: str | None = None  # the chat turn whose card was clicked, if any


class UiStep(BaseModel):
    name: str
    start: float
    end: float
    detail: str = ""


class UiEventIn(BaseModel):
    """What the store page (the MCP Apps host) did with a card, timed in the browser."""
    name: str
    start: float
    end: float
    detail: dict = {}
    steps: list[UiStep] = []


@app.get("/")
def home() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/trace")
def trace_page() -> FileResponse:
    return FileResponse(WEB / "trace.html")


# Homepage "shop by asking" tiles: each shows rotating top products and example prompts.
CAMPAIGNS = [
    {"category": "Gaming", "kicker": "🎮 Game night", "title": "Gifts for the gamer", "theme": "lav", "size": "big",
     "prompts": ["a gift for my brother who games, under $60", "a mechanical keyboard that lights up",
                 "something fun for a Nintendo Switch owner"]},
    {"category": "Pet Supplies", "kicker": "🐾 Pet corner", "title": "Toys that survive", "theme": "mint", "size": "wide",
     "prompts": ["my puppy destroys every toy", "a cozy hideout for my cat", "healthy treats for a picky dog"]},
    {"category": "Books", "kicker": "📚 Cozy reads", "title": "Lose a weekend", "theme": "peach", "size": "small",
     "prompts": ["a gripping true story", "a cozy book for a rainy day"]},
    {"category": "Home & Kitchen", "kicker": "🍳 Kitchen", "title": "Small upgrades", "theme": "sky", "size": "small",
     "prompts": ["oven mitts that actually protect", "a gift for someone who loves baking"]},
]


@app.get("/api/home")
def home_data() -> dict:
    """Homepage content. The storefront reads the store directly, like any existing site would."""
    campaigns = [{**c, "products": store.top_in(c["category"], 6)} for c in CAMPAIGNS]
    return {"categories": store.categories(), "trending": store.trending(24), "campaigns": campaigns}


@app.get("/api/cart")
def cart() -> dict:
    return store.cart()


@app.get("/api/returns")
def returns() -> dict:
    """Returns view: policy plus eligibility for each delivered order. Read straight from the store, no LLM."""
    delivered = [o for o in store.orders() if o["delivered_on"]]
    return {"policy": store.POLICY, "orders": [{**store.return_eligibility(o["id"]), "total": o["total"],
                                                 "images": [i["image"] for i in o["items"]]} for o in delivered],
            "pending": [{"id": o["id"], "status": o["status"]} for o in store.orders() if not o["delivered_on"]]}


@app.post("/api/chat")
async def chat(body: ChatIn) -> dict:
    result, trace = await agent.run(body.session_id, body.message, body.trace_id)
    if "error" in result:
        raise HTTPException(502, f"Agent error: {result['error']}")
    return {**result, "trace_id": trace.id}


def last_eval_run() -> dict | None:
    """Summary of the latest offline eval run (evals/run.py writes it), for the overview."""
    path = Path(__file__).resolve().parent.parent / "evals" / "results" / "latest.json"
    try:
        data = json.loads(path.read_text())
        return {k: data[k] for k in ("run_at", "cases", "passed")}
    except (OSError, ValueError, KeyError):
        return None


@app.get("/api/topology")
async def topology() -> dict:
    """The agent design, for the trace page's architecture and graph views."""
    from app import harness
    from app.agent import AGENT_TOOLS, MAX_STEPS, PROVIDER
    if not agent.toolbox.tools:
        await agent.toolbox.load()
    return {
        "agents": {**AGENT_TOOLS, "general": []},
        "tools": list(agent.toolbox.tools),  # everything the MCP server offers
        "tool_info": {n: t.description for n, t in agent.toolbox.tools.items()},
        "ui_tools": {t: u.rsplit("/", 1)[-1] for t, u in agent.toolbox.ui_uri.items() if u},
        "models": {"router": os.getenv("ROUTER_MODEL", "claude/haiku"), "agents": os.getenv("AGENT_MODEL", "claude")},
        "llm_gateway": os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
        "provider": PROVIDER,
        "max_steps": MAX_STEPS,
        "budget": {"max_llm_calls": harness.MAX_LLM_CALLS, "max_tool_calls": harness.MAX_TOOL_CALLS,
                   "max_cost_usd": harness.MAX_COST_USD, "tool_timeout_s": harness.TOOL_TIMEOUT_S,
                   "tool_retries": harness.TOOL_RETRIES, "write_tools": sorted(harness.WRITE_TOOLS)},
        "evals": last_eval_run(),
        "langsmith_project": os.getenv("LANGSMITH_PROJECT") if os.getenv("LANGSMITH_TRACING") == "true" else None,
        "langsmith_url": await asyncio.to_thread(langsmith_project_url),  # None if links can't be built
    }


@app.get("/api/memory")
def memory_view(user: str | None = None) -> dict:
    """Everything the agent remembers about one shopper, for the trace page's Memory view."""
    from app.agent import DEFAULT_USER
    from app.memory import CONSOLIDATE_EVERY, memory_dir
    user = user or DEFAULT_USER
    m, log = agent.memory, agent.memory.chat_log(user)
    return {"user": user, "dir": str(memory_dir()), "consolidate_every": CONSOLIDATE_EVERY,
            "facts": m.facts(user), "episodes": m.episodes(user)[::-1],
            "procedural": [{k: pb.get(k) for k in ("id", "kind", "agents", "when", "always", "steps", "source",
                                                   "description")} for pb in m.playbooks],
            "pending": [e for e in log if not e["consolidated"]], "logged": len(log),
            "consolidating": user in agent._consolidating}


@app.post("/api/memory/consolidate")
async def consolidate_now(user: str | None = None) -> dict:
    """Run consolidation now instead of waiting for the Nth exchange."""
    from app.agent import DEFAULT_USER
    trace = await agent.consolidate(user or DEFAULT_USER)
    if trace is None:
        raise HTTPException(400, "Nothing queued, or a consolidation is already running")
    return {"trace_id": trace.id, "status": trace.status}


@app.delete("/api/memory/{kind}")
def clear_memory(kind: str, user: str | None = None) -> dict:
    """Empty one memory type for a shopper: semantic, episodic, consolidation (the chat log) or all."""
    from app.agent import DEFAULT_USER
    from app.memory import CLEARABLE
    user = user or DEFAULT_USER
    if kind != "all" and kind not in CLEARABLE:
        raise HTTPException(400, f"Can't clear '{kind}': choose one of {', '.join(CLEARABLE)} or all "
                                 "(procedural memory is files in the repo)")
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]{0,63}", user):
        raise HTTPException(400, "Invalid user id")
    if user in agent._consolidating and kind in ("consolidation", "all"):
        raise HTTPException(409, "A consolidation is running; try again when it finishes")
    return {"user": user, "cleared": agent.memory.clear(user, kind)}


@app.get("/api/traces")
def list_traces(limit: int = 50) -> list[dict]:
    return traces.recent(limit)


@app.get("/api/traces/{trace_id}")
def get_trace(trace_id: str) -> dict:
    trace = traces.get(trace_id)
    if not trace:
        raise HTTPException(404, "No such trace")
    return trace.full()


# ----- MCP Apps host endpoints: the page proxies view requests to the MCP server -----

@app.get("/api/ui-resource")
async def ui_resource(uri: str) -> dict:
    if not uri.startswith("ui://"):
        raise HTTPException(400, "Only ui:// resources")
    result = await agent.toolbox.read_resource(uri)
    content = result.contents[0]
    return {"uri": uri, "html": content.text, "meta": content.meta or {}}


@app.post("/api/traces/{trace_id}/ui")
def ui_event(trace_id: str, body: UiEventIn) -> dict:
    """The store page reports how it rendered an MCP App card, so the turn's trace shows it."""
    trace = traces.get(trace_id)
    if not trace:
        raise HTTPException(404, "No such trace")
    span = trace.record(trace.root, "ui", body.name, body.start, body.end,
                        service="store page (MCP Apps host)", input=body.detail)
    for step in body.steps:
        trace.record(span, "ui", step.name, step.start, step.end, output=step.detail)
    trace.save()
    return {"ok": True}


@app.post("/api/tools/call")
async def tools_call(body: ToolCallIn, response: Response) -> dict:
    """A card button calling a server tool. Only tools marked visible to apps are allowed."""
    if not agent.toolbox.tools:
        await agent.toolbox.load()
    if "app" not in agent.toolbox.visibility.get(body.name, []) or not agent.toolbox.ui_uri.get(body.name):
        raise HTTPException(403, f"Tool {body.name} is not callable from a card")
    # Card buttons skip the agent and the LLM; trace them too so the trace page shows it.
    trace = traces.start("card", f"{body.name}({body.arguments})")
    tool_span = trace.add_span(trace.root, "tool", body.name, input=body.arguments, via="card button (no LLM)")
    try:
        result, text, record = await agent.toolbox.call_timed(body.name, body.arguments)
    except TimeoutError:
        trace.end_span(tool_span, "error", error="timed out")
        trace.finish("error", error=f"{body.name} timed out")
        raise HTTPException(504, f"{body.name} did not answer in time; try again") from None
    trace.end_span(tool_span, "error" if result.is_error else "ok", output=text[:800])
    add_service_spans(trace, tool_span, {"mcp": record, "resourceUri": agent.toolbox.ui_uri.get(body.name)})
    trace.finish("error" if result.is_error else "ok", reply=text[:300])
    # Also note the click on the chat turn that showed the card, so that turn's trace tells the whole story.
    origin = traces.get(body.trace_id) if body.trace_id else None
    if origin:
        origin.record(origin.root, "ui", f"Card button → tools/call {body.name}", trace.started, trace.ended,
                      "error" if result.is_error else "ok", via="card button (no LLM)", tool=body.name,
                      input=body.arguments, output=text[:600], card_trace=trace.id)
        origin.save()
    response.headers["X-Trace-Id"] = trace.id
    return result.model_dump(mode="json", by_alias=True, exclude_none=True)


# The MCP endpoint (/mcp) last, so the routes above take precedence.
app.mount("/", mcp_http)
