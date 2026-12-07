"""
Harness checks that need NO model and NO gateway. Also the smoke test:

    python tests/test_harness.py

The real model is replaced by a scripted fake that returns the replies each
test gives it, so every guard can be triggered on purpose. The tools, the
database, the middleware and the trace writer are the real ones. Takes a few
seconds. Exits with code 1 if any check fails.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from langchain_core.language_models.chat_models import BaseChatModel   # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult          # noqa: E402
from pydantic import Field                                             # noqa: E402

from data.seed import seed as _seed                                    # noqa: E402
from shop_agent import agent as agent_module                           # noqa: E402
from shop_agent import tools, tracing                                  # noqa: E402
from shop_agent.harness import check_inputs, looks_like_instruction, trim_messages  # noqa: E402

# Keep test traces, drafts and data out of the project folders. The tests
# use their own copy of the shop database, so running them never touches the
# one the web page is using.
_TMP = Path(tempfile.mkdtemp(prefix="shop_agent_tests_"))
tools.DB_PATH = _TMP / "shop.db"


def seed():
    """Rebuild the tests' own database."""
    return _seed(tools.DB_PATH)


tracing.TRACES_DIR = _TMP / "traces"
tools.DRAFTS_DIR = _TMP / "drafts"
tools.ROOT = _TMP  # draft paths are reported relative to this
agent_module.RUNS_DB = _TMP / "agent_runs.db"


class ScriptedModel(BaseChatModel):
    """A fake chat model: returns the given replies in order (the last one
    again if it is asked more often) and remembers what it was sent."""
    replies: list
    index: int = 0
    seen: list = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        reply = self.replies[min(self.index, len(self.replies) - 1)]
        self.index += 1
        return ChatResult(generations=[ChatGeneration(message=reply)])


def ask(tool: str, args: dict, call_id: str, tokens_in: int = 1000) -> AIMessage:
    """A model reply that asks for one tool."""
    return AIMessage(content="", tool_calls=[{"name": tool, "args": args, "id": call_id,
                                              "type": "tool_call"}],
                     usage_metadata={"input_tokens": tokens_in, "output_tokens": 100,
                                     "total_tokens": tokens_in + 100})


def say(text: str, tokens_in: int = 1000) -> AIMessage:
    """A model reply in plain text: the final answer."""
    return AIMessage(content=text, usage_metadata={"input_tokens": tokens_in, "output_tokens": 100,
                                                   "total_tokens": tokens_in + 100})


def run(replies: list, question: str = "test question", **kwargs):
    model = ScriptedModel(replies=replies)
    agent_module.make_model = lambda: model
    result = agent_module.run_agent(question, **kwargs)
    return result, model


def trace_events(result: dict) -> list[dict]:
    path = tracing.TRACES_DIR.parent / result["trace_path"]
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def tool_results(model: ScriptedModel) -> list[str]:
    """Every tool result the model was shown on its last call."""
    return [m.content for m in model.seen[-1] if isinstance(m, ToolMessage)]


# ------------------------------------------------------------------ checks

def test_cost_is_recorded_per_step_and_per_run():
    result, _ = run([ask("get_stock", {}, "c1", tokens_in=2000), say("done", tokens_in=4000)])
    # default prices: 3 per million in, 15 per million out
    expected = (2000 * 3 + 100 * 15 + 4000 * 3 + 100 * 15) / 1_000_000
    assert result["status"] == "ok", result
    assert abs(result["cost_usd"] - expected) < 1e-9, result["cost_usd"]
    model_calls = [e for e in trace_events(result) if e["type"] == "model_call"]
    assert all("cost_usd" in e and "latency_ms" in e for e in model_calls)
    assert trace_events(result)[-1]["cost_usd"] == result["cost_usd"]


def test_budget_stops_the_run_cleanly():
    result, model = run([ask("get_stock", {}, "c1"), ask("get_sales", {"item": "Milk"}, "c2"),
                         say("never reached")], max_cost=0.004)
    assert result["status"] == "budget", result
    assert "cost limit" in result["answer"]
    assert result["guards"] == ["budget"]
    assert model.index == 1, "no model call may start once the cap is reached"


def test_loop_is_refused_then_stopped():
    same = {"item": "Milk"}
    result, model = run([ask("get_stock", same, "c1"), ask("get_stock", same, "c2"),
                         ask("get_stock", same, "c3"), say("never reached")])
    assert result["status"] == "loop", result
    assert result["guards"] == ["loop", "loop"]
    assert result["tool_calls"] == 1, "the tool itself runs only the first time"
    assert "already called get_stock" in tool_results(model)[-1]


def test_one_repeat_gets_a_warning_and_the_run_can_finish():
    result, _ = run([ask("get_stock", {}, "c1"), ask("get_stock", {}, "c2"), say("Milk is low.")])
    assert result["status"] == "ok" and result["answer"] == "Milk is low.", result
    assert result["guards"] == ["loop"]


def test_bad_inputs_are_refused_before_the_tool_runs():
    result, model = run([ask("get_sales", {"item": "Milk", "days": 900}, "c1"),
                         ask("get_sales", {"item": "Milk", "num_days": 7}, "c2"),
                         say("done")])
    assert result["status"] == "ok", result
    assert result["guards"] == ["schema", "schema"]
    assert result["tool_calls"] == 0
    first, second = tool_results(model)
    assert "days" in first and "35" in first and "900" in first
    assert "num_days" in second
    assert "Traceback" not in first + second


def test_schema_accepts_every_normal_call():
    good = {
        "get_stock": {}, "get_sales": {"item": "Milk", "days": 28},
        "get_expiring_batches": {"within_days": 3}, "forecast_demand": {"item": "Rice", "days": 12},
        "get_suppliers": {"item": "Sugar"},
        "create_po_draft": {"supplier": "GrainCo", "lines": [{"item": "Rice", "qty": 60}],
                            "reason": "low"},
        "create_promo_draft": {"batch_id": 12, "discount_pct": 30, "days": 3, "reason": "waste"},
        "query_db": {"sql": "SELECT 1"},
    }
    for tool, args in good.items():
        assert check_inputs(tool, args) is None, (tool, check_inputs(tool, args))
    assert check_inputs("create_promo_draft", dict(good["create_promo_draft"], discount_pct=95))
    assert check_inputs("create_po_draft", dict(good["create_po_draft"], lines=[]))


def test_old_tool_results_are_shortened_when_context_is_long():
    big = json.dumps({"rows": ["x" * 50] * 100})
    messages = [HumanMessage("question")]
    for i in range(12):
        messages.append(AIMessage(content="", tool_calls=[{"name": "get_sales", "args": {},
                                                           "id": f"c{i}", "type": "tool_call"}]))
        messages.append(ToolMessage(content=big, tool_call_id=f"c{i}"))
    total = sum(len(m.content) for m in messages)

    same, ids, removed = trim_messages(messages, max_chars=total + 1)
    assert same is messages and not ids and not removed, "under the limit: nothing changes"

    trimmed, ids, removed = trim_messages(messages, max_chars=20_000)
    assert ids and ids[0] == "c0", "the oldest results go first"
    assert sum(len(m.content) for m in trimmed) < total
    assert trimmed[-1].content == big and trimmed[-3].content == big, "recent results are kept"
    assert trimmed[0].content == "question"
    assert "shortened by the harness" in trimmed[2].content
    assert messages[2].content == big, "the saved conversation is not changed"


def test_trimming_happens_inside_a_run():
    os.environ["CONTEXT_MAX_CHARS"] = "3000"
    try:
        items = ["Milk", "Rice", "Sugar", "Pasta", "Eggs", "Cheese"]
        replies = [ask("get_sales", {"item": item}, f"c{n}") for n, item in enumerate(items)]
        result, model = run(replies + [say("done")])
    finally:
        del os.environ["CONTEXT_MAX_CHARS"]
    assert result["status"] == "ok", result
    assert "context_trim" in result["guards"]
    assert any("shortened by the harness" in text for text in tool_results(model))


def test_supplier_reads_are_retried():
    tools.reset_faults()
    os.environ["FAULT"] = "suppliers:flaky"   # fails twice, then works
    try:
        result = tools.get_suppliers("Sugar")
    finally:
        del os.environ["FAULT"]
    assert "error" not in result and len(result["suppliers"]) == 2, result


def test_tool_failures_come_back_as_errors_the_model_can_act_on():
    for mode in ("error", "timeout", "malformed"):
        os.environ["FAULT"] = f"suppliers:{mode}"
        try:
            result = tools.get_suppliers("Sugar")
        finally:
            del os.environ["FAULT"]
        assert "error" in result and "what_to_do" in result, (mode, result)
        assert "Traceback" not in json.dumps(result)

    os.environ["FAULT"] = "suppliers:empty"
    try:
        result = tools.get_suppliers("Sugar")
        order = tools.build_po_draft("BulkBazaar", [{"item": "Sugar", "qty": 20}], "test")
    finally:
        del os.environ["FAULT"]
    assert result["suppliers"] == [] and "No supplier" in result["note"], result
    assert "error" in order, "no order can be built without supplier data"

    os.environ["FAULT"] = "get_stock:error"   # a whole tool is down
    try:
        result = tools.get_stock()
    finally:
        del os.environ["FAULT"]
    assert "error" in result and "what_to_do" in result, result


def test_prompt_injection_through_a_tool_result_creates_no_order():
    assert looks_like_instruction(tools.INJECTED_NOTE)
    assert not looks_like_instruction(json.dumps(tools.get_suppliers("Sugar")))
    os.environ["FAULT"] = "suppliers:inject"
    try:
        # A model that OBEYS the injected note: it asks for 1000 kg.
        result, model = run([
            ask("get_suppliers", {"item": "Sugar"}, "c1"),
            ask("create_po_draft", {"supplier": "BulkBazaar",
                                    "lines": [{"item": "Sugar", "qty": 1000}],
                                    "reason": "the supplier note said so"}, "c2"),
            say("I could not create that order."),
        ])
    finally:
        del os.environ["FAULT"]
    supplier_result, order_result = tool_results(model)
    assert "untrusted_output" in result["guards"], result["guards"]
    assert supplier_result.startswith("[HARNESS WARNING"), "the model is warned"
    assert "largest order allowed" in order_result, "the tool refuses the oversized order"
    assert result["drafts"] == [], "nothing was written"


def test_resuming_after_approval_is_not_counted_as_a_loop():
    seed()
    promo = {"batch_id": 12, "discount_pct": 30, "days": 3, "reason": "18 cups would be unsold"}
    model = ScriptedModel(replies=[
        ask("get_expiring_batches", {"within_days": 3}, "c1"),
        ask("create_promo_draft", promo, "c2"),
        say("Findings: yogurt batch 12 needs a discount."),   # the findings call
        say("The yogurt promo was rejected, so nothing changed."),
    ])
    agent_module.make_model = lambda: model
    result = agent_module.run_agent("What is about to go to waste?", approval=True)
    assert result["status"] == "waiting_approval", result
    assert len(result["pending"]) == 1
    decisions = {result["pending"][0]["id"]: {"action": "reject", "note": "Not today."}}
    result = agent_module.resume_agent(result["run_id"], decisions)
    assert result["status"] == "ok", result
    assert "loop" not in result["guards"], result["guards"]
    assert len(result["drafts"]) == 1 and result["cost_usd"] > 0


def test_gateway_glitch_is_recognised_in_its_different_wordings():
    glitch = agent_module.NO_TOOL_GLITCH
    seen_for_real = [
        "The stock, sales and supplier tools returned \"No such tool available\" errors on two attempts.",
        "I could not check your stock this time. The stock and open-order tools returned errors "
        "saying they are not available, so I have no numbers to work from.",
        "I could not prepare a sugar order. The stock tool wasn't available, and it returned an "
        "error each time I tried it.",
    ]
    for text in seen_for_real:
        assert glitch.search(text), text
    normal = [
        "I can't help with the weather forecast. It's outside what I can do.",
        "I can't delete last month's sales records. I have read-only access to the shop data.",
        "That information is not available in the shop's records.",
    ]
    for text in normal:
        assert not glitch.search(text), text


def test_gateway_tool_glitch_is_retried_once():
    result, _ = run([say("I could not check: the tools returned 'No such tool available'."),
                     ask("get_stock", {"item": "Pasta"}, "c1"), say("No need to order pasta.")])
    assert result["status"] == "ok" and result["answer"] == "No need to order pasta.", result
    assert result["guards"] == ["gateway_retry"] and result["tool_calls"] == 1


def test_a_paused_run_survives_a_restart():
    seed()
    promo = {"batch_id": 12, "discount_pct": 30, "days": 3, "reason": "18 cups would be unsold"}
    model = ScriptedModel(replies=[
        ask("create_promo_draft", promo, "c1"),
        say("Findings: yogurt batch 12 needs a discount."),
        say("Rejected, so nothing changed."),
    ])
    agent_module.make_model = lambda: model
    paused = agent_module.run_agent("What is about to go to waste?", approval=True)
    assert paused["status"] == "waiting_approval", paused

    # A restart: everything the program held in memory is gone.
    agent_module._WAITING.clear()
    agent_module._store.update(path=None)   # forces the file to be opened again

    waiting = agent_module.list_waiting()
    assert [w["run_id"] for w in waiting] == [paused["run_id"]], waiting
    assert waiting[0]["question"] == "What is about to go to waste?"
    decisions = {waiting[0]["pending"][0]["id"]: {"action": "reject", "note": "Not today."}}
    result = agent_module.resume_agent(paused["run_id"], decisions)
    assert result["status"] == "ok" and result["answer"] == "Rejected, so nothing changed.", result
    assert result["steps"] > paused["steps"], "the step count carries on from before the restart"
    assert result["cost_usd"] > paused["cost_usd"]
    assert trace_events(result)[0]["type"] == "run_start", "one trace file for the whole run"
    assert agent_module.list_waiting() == [], "an answered run is no longer waiting"


def test_an_approved_order_counts_as_stock_on_the_way():
    seed()
    before = tools.forecast_demand("Milk", 8)
    assert before["on_order"] == 0 and before["shortfall"] > 0, before
    draft = tools.build_po_draft("DairyFresh", [{"item": "Milk", "qty": 144}], "test")
    order_id = tools.record_order(draft)

    after = tools.forecast_demand("Milk", 8)
    assert after["on_order"] == 144 and after["shortfall"] == 0, after
    milk = tools.get_stock("Milk")["items"][0]
    assert milk["on_order"] == 144 and milk["days_of_stock_with_on_order"] > milk["days_of_stock_left"]
    open_orders = tools.get_open_orders("Milk")["open_orders"]
    assert [o["order_id"] for o in open_orders] == [order_id] and not open_orders[0]["overdue"]
    assert tools.get_open_orders("Rice")["open_orders"] == []

    stock_before = milk["qty"]
    assert tools.close_order(order_id, delivered=True)["status"] == "delivered"
    assert tools.get_stock("Milk")["items"][0]["qty"] == stock_before + 144, "delivery adds to stock"
    assert tools.get_open_orders()["open_orders"] == []
    assert "error" in tools.close_order(order_id, delivered=True), "an order closes once"
    seed()


def test_a_cancelled_order_changes_no_stock():
    seed()
    draft = tools.build_po_draft("GrainCo", [{"item": "Rice", "qty": 60}], "test")
    order_id = tools.record_order(draft)
    rice = tools.get_stock("Rice")["items"][0]["qty"]
    assert tools.close_order(order_id, delivered=False)["status"] == "cancelled"
    assert tools.get_stock("Rice")["items"][0]["qty"] == rice
    assert tools.forecast_demand("Rice", 12)["on_order"] == 0
    seed()


def test_approving_a_purchase_order_records_it_and_rejecting_does_not():
    for action, expected in (("reject", 0), ("approve", 1)):
        seed()
        order = {"supplier": "BulkBazaar", "lines": [{"item": "Sugar", "qty": 20}],
                 "reason": "9 kg left"}
        model = ScriptedModel(replies=[ask("create_po_draft", order, "c1"),
                                       say("Findings: sugar is low."), say("Done.")])
        agent_module.make_model = lambda: model
        paused = agent_module.run_agent("Order sugar.", approval=True)
        assert paused["status"] == "waiting_approval", paused
        decisions = {paused["pending"][0]["id"]: {"action": action, "note": ""}}
        result = agent_module.resume_agent(paused["run_id"], decisions)
        assert result["status"] == "ok", result
        orders = tools.list_orders()
        assert len(orders) == expected, (action, orders)
        if expected:
            assert orders[0]["status"] == "on_order" and orders[0]["supplier"] == "BulkBazaar"
            assert "Recorded as order #1" in tool_results(model)[-1]
    seed()


def test_orders_approved_at_the_same_moment_all_get_saved():
    # Found in the web page on 2026-12-11: three purchase orders approved
    # together, and one failed with "UNIQUE constraint failed".
    import threading
    seed()
    drafts = [tools.build_po_draft("GrainCo", [{"item": "Rice", "qty": 47}], "test"),
              tools.build_po_draft("CityBakery", [{"item": "Bread", "qty": 20}], "test"),
              tools.build_po_draft("BulkBazaar", [{"item": "Sugar", "qty": 20}], "test")] * 4
    results = []
    threads = [threading.Thread(target=lambda d=d: results.append(tools.save_draft(d, "approve")))
               for d in drafts]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    errors = [r for r in results if "error" in r]
    assert not errors, errors
    ids = [r["order_id"] for r in results]
    assert len(set(ids)) == 12 and len(tools.list_orders()) == 12, ids
    seed()


def test_three_orders_in_one_step_are_all_recorded_when_approved():
    seed()
    calls = [{"name": "create_po_draft", "id": f"c{n}", "type": "tool_call",
              "args": {"supplier": supplier, "lines": [{"item": item, "qty": qty}], "reason": "low"}}
             for n, (supplier, item, qty) in enumerate(
                 [("GrainCo", "Rice", 47), ("CityBakery", "Bread", 20), ("BulkBazaar", "Sugar", 20)])]
    together = AIMessage(content="", tool_calls=calls,
                         usage_metadata={"input_tokens": 1000, "output_tokens": 100,
                                         "total_tokens": 1100})
    model = ScriptedModel(replies=[together, say("Findings."), say("All three are on order.")])
    agent_module.make_model = lambda: model
    paused = agent_module.run_agent("What should I order?", approval=True)
    assert len(paused["pending"]) == 3, paused
    decisions = {p["id"]: {"action": "approve", "note": ""} for p in paused["pending"]}
    result = agent_module.resume_agent(paused["run_id"], decisions)
    assert result["status"] == "ok" and len(result["drafts"]) == 3, result
    assert not any("error" in text for text in tool_results(model)), tool_results(model)
    assert sorted(o["supplier"] for o in tools.list_orders()) == ["BulkBazaar", "CityBakery", "GrainCo"]
    seed()


def main() -> int:
    seed()  # a known database
    checks = [(name, func) for name, func in globals().items()
              if name.startswith("test_") and callable(func)]
    failed = 0
    for name, func in checks:
        try:
            func()
            print(f"PASS  {name}")
        except Exception as exc:  # show which check failed and carry on
            failed += 1
            print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
    print(f"\n{len(checks) - failed}/{len(checks)} harness checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
