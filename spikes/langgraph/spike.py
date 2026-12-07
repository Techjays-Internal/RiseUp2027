"""LangGraph spike: Forkcast's lookup_nutrition and log_meal in a LangGraph StateGraph.

Runs examples E1 and E2 (docs/superpowers/plans/2026-12-04-week1-rubric.md) as one
conversation, on one checkpointer thread:

    E1  "I had two boiled eggs and a slice of white toast for breakfast."
    E2  "Yes, log it."

Model: without a key (or with --offline) it is OfflineModel, a rule-based stand-in for the
model written for this spike, not Gemini. It reads the conversation and the tool results,
and every number it says comes from a tool result. With GEMINI_API_KEY set and
langchain-google-genai installed, the same graph runs on Gemini through
ChatGoogleGenerativeAI (default gemini-2.5-flash, FORKCAST_SPIKE_MODEL to change).

Tools: Forkcast's own functions from forkcast.tools.make_tools, unchanged, over a SQLite
store in a temporary directory and a fixed clock. The FoodData Central client is the real
one (forkcast.nutrition.NutritionClient, with its result picker), but its HTTP calls are
answered from the searches recorded in evals/data/fdc_fixtures.json, so nothing goes to the
network.

    uv run --with langgraph --with langchain-core python spikes/langgraph/spike.py
    uv run --with langgraph --with langchain-core --with langchain-google-genai \\
        python spikes/langgraph/spike.py        # Gemini when GEMINI_API_KEY is set
"""

import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # forkcast is not an installed package

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import BaseTool, StructuredTool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from forkcast.clock import FakeClock
from forkcast.ids import new_user_id
from forkcast.nutrition import NutritionClient
from forkcast.store import Store
from forkcast.tools import make_tools

REPO = Path(__file__).resolve().parents[2]
TURNS = [
    ("E1", "I had two boiled eggs and a slice of white toast for breakfast."),
    ("E2", "Yes, log it."),
]
FIXTURES = REPO / "evals" / "data" / "fdc_fixtures.json"
BREAKFAST_TIME = datetime(2026, 12, 4, 8, 30, tzinfo=UTC)
MAX_STEPS = 12  # LangGraph's recursion_limit: graph steps per turn
THREAD = "e1-e2"

INSTRUCTION = """\
You are Forkcast, a warm food companion. Keep replies to one or two short sentences.
When the user tells you what they ate, call lookup_nutrition once for the whole plate. Name
each food the way a nutrition database does ("egg, boiled", "white bread, toasted") and
estimate grams. Never say a calorie number that did not come from lookup_nutrition. Give
the plate range (plate_kcal_low to plate_kcal_high) and ask "want me to log it?".
Call log_meal only after the user says yes, with every food and its grams, and a label
(breakfast, lunch, dinner or snack). Never give medical advice."""


# --- the keyless stand-in for the model ------------------------------------------------

NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3}
# A word in the user's text -> (database-style name, grams per unit, fallback kcal per 100 g
# used only if FoodData Central has no match).
FOODS = {
    "egg": ("egg, boiled", 50, 155),
    "toast": ("white bread, toasted", 30, 290),
}
FOOD_PHRASE = re.compile(
    r"\b(a|an|one|two|three|\d+)\s+(?:slices?\s+of\s+)?(?:boiled\s+|white\s+)?(eggs?|toast)\b"
)
YES = re.compile(r"\b(yes|yeah|yep|sure|log it)\b")
LABELS = ("breakfast", "lunch", "dinner", "snack")


def _tool_result(msg: ToolMessage) -> dict:
    try:
        result = json.loads(msg.content) if isinstance(msg.content, str) else {}
    except ValueError:
        result = {}
    return result if isinstance(result, dict) else {}


def _call_args(messages: list[AnyMessage], call_id: str) -> dict:
    for msg in reversed(messages):
        for call in getattr(msg, "tool_calls", None) or []:
            if call["id"] == call_id:
                return call["args"]
    return {}


def _label(messages: list[AnyMessage], hour: int) -> str:
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            for label in LABELS:
                if label in str(msg.content).lower():
                    return label
    return "breakfast" if hour < 11 else "lunch" if hour < 16 else "dinner"


class OfflineModel(BaseChatModel):
    """A rule-based stand-in for the model, so the spike runs without an API key.

    It is not a language model. It reads the latest message and answers the way the
    instruction asks: a food mention becomes one lookup_nutrition call for the plate, a
    lookup result becomes the plate range and an offer to log, a "yes" becomes log_meal for
    the foods of the last lookup in this thread (which only works if LangGraph's checkpointer
    kept the earlier turn), and a log_meal result becomes a confirmation.
    """

    hour: int = BREAKFAST_TIME.hour
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "forkcast-offline-stand-in"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "OfflineModel":
        return self  # it already knows the two tools it calls

    def _generate(self, messages: list[AnyMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        reply = self._decide([m for m in messages if not isinstance(m, SystemMessage)])
        return ChatResult(generations=[ChatGeneration(message=reply)])

    def _call(self, name: str, args: dict) -> AIMessage:
        self.calls += 1
        return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{self.calls}"}])

    def _decide(self, messages: list[AnyMessage]) -> AIMessage:
        last = messages[-1]
        if isinstance(last, ToolMessage):
            result = _tool_result(last)
            if "error" in result:
                return AIMessage(content=f"Sorry, that didn't work: {result['error']}")
            if last.name == "lookup_nutrition":
                rough = " as a rough estimate" if result["confidence"] == "low" else ""
                return AIMessage(
                    content=f"That's about {result['plate_kcal_low']} to {result['plate_kcal_high']} "
                    f"calories{rough}, want me to log it?"
                )
            if last.name == "log_meal":
                label = _call_args(messages, last.tool_call_id).get("label", "meal")
                return AIMessage(
                    content=f"Logged your {label}: about {result['kcal_low']} to {result['kcal_high']} "
                    "calories."
                )
        text = str(last.content).lower()
        if YES.search(text):
            for msg in reversed(messages):
                for call in getattr(msg, "tool_calls", None) or []:
                    if call["name"] == "lookup_nutrition":
                        items = [{"food": i["food"], "grams": i["grams"]} for i in call["args"]["items"]]
                        label = _label(messages, self.hour)
                        return self._call("log_meal", {"items": items, "label": label, "source": "voice"})
            return AIMessage(content="There's nothing to log yet. What did you eat?")
        items = []
        for count, word in FOOD_PHRASE.findall(text):
            food, grams, fallback = FOODS[word.rstrip("s")]
            qty = int(count) if count.isdigit() else NUMBERS[count]
            items.append({"food": food, "grams": grams * qty, "fallback_kcal_per_100g": fallback})
        if items:
            return self._call("lookup_nutrition", {"items": items})
        return AIMessage(content="Tell me what you ate and I'll look it up.")


def gemini_model() -> BaseChatModel | None:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError:
        print("GEMINI_API_KEY is set, but langchain-google-genai is not installed: add")
        print("--with langchain-google-genai to use Gemini. Using the offline stand-in.\n")
        return None
    model = os.environ.get("FORKCAST_SPIKE_MODEL", "gemini-2.5-flash")
    # The key is passed explicitly, so a stray GOOGLE_API_KEY cannot win (see docs/devlog.md).
    return ChatGoogleGenerativeAI(model=model, api_key=key, temperature=0)


# --- the graph ---------------------------------------------------------------------------


def recorded_fooddata_central() -> httpx.AsyncClient:
    """An HTTP client that answers every FoodData Central search with all recorded results;
    the real picker in forkcast.nutrition chooses among them."""
    searches = json.loads(FIXTURES.read_text())["searches"]
    foods = [food for search in searches.values() for food in search["foods"]]
    return httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"foods": foods}))
    )


def forkcast_tools(
    store: Store, nutrition: NutritionClient, clock: FakeClock, user_id: str
) -> list[BaseTool]:
    """lookup_nutrition and log_meal from forkcast/tools.py, wrapped as LangChain tools."""
    by_name = {fn.__name__: fn for fn in make_tools(store, nutrition, clock, user_id)}
    return [
        StructuredTool.from_function(coroutine=by_name[name]) for name in ("lookup_nutrition", "log_meal")
    ]


def build_graph(model: BaseChatModel, tools: list[BaseTool]):
    bound = model.bind_tools(tools)

    async def agent(state: MessagesState) -> dict:
        reply = await bound.ainvoke([SystemMessage(INSTRUCTION), *state["messages"]])
        return {"messages": [reply]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)  # tool calls -> "tools", else END
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=InMemorySaver())


# --- printing ----------------------------------------------------------------------------


def _short(value: Any) -> str:
    return json.dumps(value, separators=(", ", ": "))


def _tokens(msg: AIMessage) -> str:
    usage = msg.usage_metadata
    if not usage:
        return "tokens n/a"
    return f"tokens {usage['input_tokens']} in / {usage['output_tokens']} out"


def describe(msg: AnyMessage) -> list[str]:
    if isinstance(msg, AIMessage):
        lines = [f"tool_call {c['name']} {_short(c['args'])}" for c in msg.tool_calls]
        if msg.text:
            lines.append(f'reply: "{msg.text}"')
        return [f"{line}  ({_tokens(msg)})" for line in lines]
    if isinstance(msg, ToolMessage):
        result = _tool_result(msg)
        if msg.name == "lookup_nutrition" and "items" in result:
            foods = "; ".join(
                f"{i['food']} {i['grams']:g} g -> {i['matched_name'] or 'model estimate'} "
                f"({i['kcal_low']}-{i['kcal_high']} kcal)"
                for i in result["items"]
            )
            return [
                f"tool_result lookup_nutrition: {foods}; plate {result['plate_kcal_low']}-"
                f"{result['plate_kcal_high']} kcal, confidence {result['confidence']}"
            ]
        return [f"tool_result {msg.name}: {_short(result) if result else msg.content}"]
    return [str(msg.content)]


async def run_turn(graph, config: dict, text: str) -> None:
    """One user turn: stream the graph's node updates and print each step with its latency."""
    step, started = 0, time.perf_counter()
    async for update in graph.astream({"messages": [HumanMessage(text)]}, config, stream_mode="updates"):
        now = time.perf_counter()
        for node, delta in update.items():
            step += 1
            for line in (line for msg in delta["messages"] for line in describe(msg)):
                print(f"  step {step}  {node:<5}  {(now - started) * 1000:6.1f} ms  {line}")
        started = now


async def run(offline: bool) -> None:
    model = None if offline else gemini_model()
    if model is None:
        model = OfflineModel()
        print("Model: OfflineModel, a rule-based stand-in for the model written for this spike, not Gemini.")
    else:
        print(f"Model: {model.model} through langchain-google-genai (GEMINI_API_KEY is set).")
    print("Tools: lookup_nutrition and log_meal from forkcast/tools.py; FoodData Central answered")
    print("from evals/data/fdc_fixtures.json; SQLite in a temporary directory.")

    with tempfile.TemporaryDirectory() as tmp, Store(str(Path(tmp) / "spike.db")) as store:
        clock = FakeClock(BREAKFAST_TIME)
        user_id = new_user_id()
        store.create_user(user_id, "Sam")
        async with recorded_fooddata_central() as http:
            nutrition = NutritionClient("unused-offline", store, http=http, clock=clock)
            graph = build_graph(model, forkcast_tools(store, nutrition, clock, user_id))
            config = {"configurable": {"thread_id": THREAD}, "recursion_limit": MAX_STEPS}
            for name, text in TURNS:
                print(f'\n== {name}  user: "{text}"')
                await run_turn(graph, config, text)
                meals = store.today_summary(user_id, clock.now().date())["meals"]
                print(f"  meals in the log after {name}: {len(meals)}")
            state = await graph.aget_state(config)

        print()
        for meal in store.today_summary(user_id, clock.now().date())["meals"]:
            foods = ", ".join(f"{i['food']} {i['grams']:g} g" for i in meal["items"])
            print(
                f"Logged: {meal['label']} (meal_id {meal['id']}): {foods}; "
                f"{meal['kcal_low']}-{meal['kcal_high']} kcal, confidence {meal['confidence']}"
            )
        count = len(state.values["messages"])
        print(f"The checkpointer's thread {THREAD!r} holds {count} messages from both turns.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--offline", action="store_true", help="use the stand-in even if GEMINI_API_KEY is set"
    )
    asyncio.run(run(parser.parse_args().offline))


if __name__ == "__main__":
    main()
