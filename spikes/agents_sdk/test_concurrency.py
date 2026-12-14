"""Same experiment as spikes/langgraph/test_concurrency.py, for the OpenAI Agents SDK.

No real model: a scripted Model returns one response with many parallel tool calls for orders
that exist, then a text answer. Every tool output is checked. Two ways of writing tools:

- "adapter": the spike's FunctionTool whose on_invoke_tool is async and calls our sync code directly.
- "function_tool": the SDK's usual @function_tool on a plain (sync) function, which the SDK
  runs with asyncio.to_thread.

Run: uv run --group spike pytest spikes/agents_sdk/test_concurrency.py -v -s -p no:cacheprovider -o addopts=""
"""

import asyncio
import json
import sqlite3
import threading

from agents import Agent, RunContextWrapper, Runner, function_tool, set_tracing_disabled
from agents.items import ModelResponse, ToolCallOutputItem
from agents.models.interface import Model
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText

import spikes.agents_sdk.run as sdk
from support_resolver.store.seed import build_db
from support_resolver.tools import call_tool, make_context

set_tracing_disabled(True)

EMAIL = "maya.k@example.com"
ORDERS = [f"O-{n}" for n in range(1042, 1048)]
OVERRIDES = {"orders": [{"id": o, "customer_email": EMAIL, "status": "delivered",
                         "delivered_days_ago": 5, "total": 24.99} for o in ORDERS]}
ROUNDS, CALLS_PER_ROUND = 40, 12
THREADS: set[int] = set()


class ParallelCallsModel(Model):
    """First call: CALLS_PER_ROUND parallel tool calls. Second call: plain text, which ends the run."""

    def __init__(self, round_no: int):
        self.round_no, self.calls = round_no, 0

    async def get_response(self, *args, **kwargs) -> ModelResponse:
        self.calls += 1
        if self.calls == 1:
            out = [ResponseFunctionToolCall(
                type="function_call", id=f"fc{self.round_no}-{i}", call_id=f"c{self.round_no}-{i}",
                name="get_order" if i % 2 == 0 else "check_refund_eligibility",
                arguments=json.dumps({"order_id": ORDERS[i % len(ORDERS)]}))
                for i in range(CALLS_PER_ROUND)]
        else:
            out = [ResponseOutputMessage(type="message", id="m", role="assistant", status="completed",
                                         content=[ResponseOutputText(type="output_text", text="done", annotations=[])])]
        return ModelResponse(output=out, usage=Usage(requests=1, input_tokens=1, output_tokens=1), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError


# The usual SDK style: a sync function, context first. The SDK runs these on worker threads.
@function_tool
def get_order(w: RunContextWrapper[sdk.Deps], order_id: str) -> str:
    """Look up an order."""
    THREADS.add(threading.get_ident())
    return json.dumps(call_tool("get_order", {"order_id": order_id}, w.context.ctx), default=str)


@function_tool
def check_refund_eligibility(w: RunContextWrapper[sdk.Deps], order_id: str) -> str:
    """Check refund eligibility."""
    THREADS.add(threading.get_ident())
    return json.dumps(call_tool("check_refund_eligibility", {"order_id": order_id}, w.context.ctx), default=str)


def _tools(style: str):
    if style == "adapter":
        return [sdk.adapt("get_order"), sdk.adapt("check_refund_eligibility")]
    return [get_order, check_refund_eligibility]


def _run(tmp_path, style: str, monkeypatch=None) -> tuple[int, int, set[int], list[str]]:
    THREADS.clear()
    if style == "adapter" and monkeypatch is not None:
        real = sdk.call_tool

        def spy(*a, **k):
            THREADS.add(threading.get_ident())
            return real(*a, **k)

        monkeypatch.setattr(sdk, "call_tool", spy)
    db = build_db(tmp_path / f"{style}.db", OVERRIDES)
    conn = sqlite3.connect(db, check_same_thread=False)  # same shared connection as the LangGraph test
    conn.row_factory = sqlite3.Row
    deps = sdk.Deps(make_context(conn, EMAIL, approver=None))
    wrong, total, samples = 0, 0, []

    async def go():
        nonlocal wrong, total
        for r in range(ROUNDS):
            agent = Agent[sdk.Deps](name="t", instructions="x", model=ParallelCallsModel(r), tools=_tools(style))
            result = await Runner.run(agent, "go", context=deps, max_turns=3)
            for item in result.new_items:
                if not isinstance(item, ToolCallOutputItem):
                    continue
                total += 1
                try:
                    res = json.loads(item.output)
                except Exception:
                    res = {"error": f"unparseable: {str(item.output)[:80]}"}
                if "error" in res or res.get("order_id") not in ORDERS:
                    wrong += 1
                    if len(samples) < 3:
                        samples.append(json.dumps(res)[:160])

    asyncio.run(go())
    conn.close()
    return wrong, total, set(THREADS), samples


def test_adapter_runs_on_one_thread_and_is_correct(tmp_path, monkeypatch):
    wrong, total, threads, samples = _run(tmp_path, "adapter", monkeypatch)
    print(f"\nadapter: {wrong}/{total} wrong, {len(threads)} thread(s)")
    assert total == ROUNDS * CALLS_PER_ROUND
    assert len(threads) == 1
    assert wrong == 0, samples


def test_function_tool_style(tmp_path):
    wrong, total, threads, samples = _run(tmp_path, "function_tool")
    print(f"\nfunction_tool: {wrong}/{total} wrong, {len(threads)} thread(s); e.g. {samples}")
    assert total == ROUNDS * CALLS_PER_ROUND
    assert len(threads) > 1, "expected the SDK to run sync tools on worker threads"
