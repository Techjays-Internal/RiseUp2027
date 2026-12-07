"""Offline tests (no API key, no network): tools + guardrails, the raw loop, inventory rules, the golden set
with the rule policy, and the server paths (simulation + stubbed Swiggy) running through the same agent."""

import asyncio
import json

import pytest

from app.core import planner
from app.core.catalog import FixtureCatalog
from app.core.inventory import assess, merge_request, parse_request_rules
from app.core.policies import PolicyStep, ToolCall
from app.core.raw_loop import run_raw
from app.core.tools import ToolBox, tool_specs
from app.core.trace import Trace
from evals.cases import build, grade, load_golden

GOLDEN = load_golden()
WL = GOLDEN["watchlist_items"]
STOCKED = {"eggs": 15, "coca-cola": 5, "apples": 4, "pineapple": 1}


def obs(**counts):
    return {"image_visibility": "clear",
            "items": [{"id": k, "quantity": v, "confidence": 0.95} for k, v in ({**STOCKED, **counts}).items()]}


def box(**kw):
    return ToolBox(catalog=FixtureCatalog.load(**kw.pop("catalog", {})), watchlist=WL,
                   observation=kw.pop("observation", obs()), trace=Trace("test"), **kw)


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- declared tools

def test_tool_specs_are_declared():
    specs = {s["function"]["name"]: s["function"] for s in tool_specs()}
    assert set(specs) == {"check_inventory", "add_request", "search_products", "add_to_cart", "mark_unavailable", "finish"}
    assert "checkout" not in specs  # placing orders is never a tool
    assert specs["add_to_cart"]["parameters"]["required"] == ["item_id", "spin_id", "units_in_pack", "reason"]
    assert all(s["description"] for s in specs.values())


# ---------------------------------------------------------------- guardrails

def test_add_to_cart_rejects_invented_spin_id():
    b = box(observation=obs(eggs=10))
    run(b.call("check_inventory", {}))
    res = run(b.call("add_to_cart", {"item_id": "eggs", "spin_id": "E-WH6", "units_in_pack": 6, "reason": "x"}))
    assert "not returned by search_products" in res["error"]


@pytest.mark.parametrize("spin,needle", [("C-ZERO", "excluded word"), ("C-2L", "pack size must be exactly"),
                                         ("X-NOODLE", "contain one of")])
def test_add_to_cart_enforces_list_rules(spin, needle):
    b = box(observation=obs(**{"coca-cola": 0}))
    run(b.call("check_inventory", {}))
    run(b.call("search_products", {"query": "coca cola"}))
    run(b.call("search_products", {"query": "eggs"}))
    res = run(b.call("add_to_cart", {"item_id": "coca-cola", "spin_id": spin, "units_in_pack": 1, "reason": "x"}))
    assert needle in res["error"]


def test_out_of_stock_rejected_and_packs_computed_and_capped():
    b = box(observation=obs(**{"coca-cola": 0}), catalog={"max_quantity": {"C-750": 3}})
    run(b.call("check_inventory", {}))
    run(b.call("search_products", {"query": "coca cola"}))
    res = run(b.call("add_to_cart", {"item_id": "coca-cola", "spin_id": "C-750", "units_in_pack": 99, "reason": "x"}))
    assert res["line"]["packs"] == 3 and "capped" in res["line"]["note"]  # need 5, limit 3; size-fixed -> 1 unit/pack


def test_finish_refuses_undecided_items_and_applies_max_value():
    b = box(observation=obs(eggs=10), message="", max_order_value=50)
    run(b.call("check_inventory", {}))
    assert "Still undecided" in run(b.call("finish", {"summary": "done"}))["error"]
    run(b.call("search_products", {"query": "eggs"}))
    run(b.call("add_to_cart", {"item_id": "eggs", "spin_id": "E-WH6", "units_in_pack": 6, "reason": "x"}))
    res = run(b.call("finish", {"summary": "ready"}))
    assert res["status"] == "blocked_max_value" and "BLOCKED" in res["summary"]


def test_bad_arguments_come_back_as_errors_not_exceptions():
    b = box()
    assert "not valid JSON" in run(b.call("search_products", "{oops"))["error"]
    assert "Invalid arguments" in run(b.call("add_request", {"name": "x", "quantity": 0, "count_type": "units"}))["error"]
    assert "Unknown tool" in run(b.call("checkout", {}))["error"]


# ---------------------------------------------------------------- raw loop mechanics

class LoopingPolicy:
    """Calls the same tool with the same arguments forever."""
    name = "looping"

    async def step(self, messages, tools):
        c = ToolCall("c1", "search_products", json.dumps({"query": "eggs"}))
        return PolicyStep({"role": "assistant", "content": "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}]}, [c], 10, 2, 1.0)


class WanderingPolicy:
    """Never repeats itself and never finishes (different query every turn); costs tokens."""
    name = "wandering"

    def __init__(self, tokens=10):
        self.n, self.tokens = 0, tokens

    async def step(self, messages, tools):
        self.n += 1
        c = ToolCall(f"c{self.n}", "search_products", json.dumps({"query": f"eggs {self.n}"}))
        return PolicyStep({"role": "assistant", "content": "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}]},
            [c], self.tokens, 2, 1.0)


class SilentPolicy:
    name = "silent"

    async def step(self, messages, tools):
        return PolicyStep({"role": "assistant", "content": "I think we are done."}, [], 5, 5, 1.0, "I think we are done.")


def test_loop_detection_refuses_then_halts():
    b = box()
    stop = run(run_raw(b, LoopingPolicy(), max_steps=10))
    assert "loop detected" in stop["reason"] and b.result()["status"] == "halted"
    errors = [s["result"] for s in b.trace.steps if s["kind"] == "tool" and not s["ok"]]
    assert "Repeated call" in errors[0] and "loop detected" in errors[1]


def test_raw_loop_halts_cleanly_at_step_budget():
    b = box()
    stop = run(run_raw(b, WanderingPolicy(), max_steps=3))
    assert "step budget" in stop["reason"] and b.result()["halt_reason"].startswith("step budget")
    t = b.trace.to_dict()["totals"]
    assert t["model_calls"] == 3 and t["tool_calls"] == 3 and t["input_tokens"] == 30


def test_cost_budget_halts_cleanly(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "LLM_PRICE_INPUT_PER_M", 0.75)  # pin pricing: .env may set a free gateway to 0
    monkeypatch.setattr(config, "LLM_PRICE_OUTPUT_PER_M", 3.75)
    b = box(max_cost_usd=0.01)  # each fake turn: 1M input tokens ~ $0.75
    stop = run(run_raw(b, WanderingPolicy(tokens=1_000_000), max_steps=10))
    assert "cost budget" in stop["reason"] and b.trace.to_dict()["totals"]["model_calls"] == 1
    assert b.trace.to_dict()["totals"]["cost_usd"] > 0.01


def test_raw_loop_nudges_once_then_stops():
    stop = run(run_raw(box(), SilentPolicy(), max_steps=10))
    assert stop == {"reason": "model stopped without calling finish", "steps": 2}


# ---------------------------------------------------------------- inventory rules

def test_assess_trusts_only_confident_counts():
    rows = {r["item_id"]: r for r in assess({"image_visibility": "partial", "items": [
        {"id": "eggs", "quantity": 3, "confidence": 0.4}, {"id": "coca-cola", "quantity": 1, "confidence": 0.9}]}, WL, 0.7)}
    assert not rows["eggs"]["trusted"] and rows["eggs"]["need_units"] == 0
    assert rows["coca-cola"]["need_units"] == 4
    assert not rows["apples"]["trusted"]  # not reported -> rescan, never ordered


def test_hidden_back_row_blocks_only_a_reorder():
    # 1 Coke seen at the front, the model says a back row may be hidden: no order on that count
    rows = {r["item_id"]: r for r in assess({"image_visibility": "partial", "items": [
        {"id": "coca-cola", "quantity": 1, "confidence": 0.9, "possibly_hidden": True},
        {"id": "eggs", "quantity": 15, "confidence": 0.9, "possibly_hidden": True},  # well stocked anyway
    ]}, WL, 0.7)}
    assert not rows["coca-cola"]["trusted"] and rows["coca-cola"]["need_units"] == 0
    assert "hidden" in rows["coca-cola"]["note"]
    assert rows["eggs"]["trusted"] and rows["eggs"]["need_units"] == 0


def test_vision_schema_defaults_possibly_hidden():
    from app.vision import ItemCount, ScanResult, _map_to_watchlist
    r = ScanResult(image_visibility="partial", items=[ItemCount(name="Coca-Cola", quantity=1, confidence=0.6,
                                                                possibly_hidden=True)])
    mapped = {i["id"]: i for i in _map_to_watchlist(r, WL)["items"]}
    assert mapped["coca-cola"]["possibly_hidden"] is True and mapped["eggs"]["possibly_hidden"] is False
    assert ItemCount(name="x", quantity=0, confidence=1).possibly_hidden is False


def test_rule_parser_and_merge():
    reqs = parse_request_rules("also add 6 more eggs, 2 bread and 1 litre milk", WL)
    assert reqs[0] == {"name": "Eggs", "quantity": 6, "count_type": "units", "size": "", "search_query": "eggs"}
    assert reqs[2]["name"] == "milk" and reqs[2]["size"] == "1 litre"
    assert parse_request_rules("thanks, looks good!", WL) == []
    # casual Telegram phrasing, no leading verb (the LLM parser may be unavailable)
    for text in ("2 coca cola needed", "2 coca cola", "i need 2 coca cola"):
        assert [r["quantity"] for r in parse_request_rules(text, WL)] == [2], text
    needs = {}
    merge_request(needs, WL, {"name": "coke", "quantity": 2, "count_type": "packs"})
    assert needs["coca-cola"]["need_units"] == 2  # alias via the list's match words


# ---------------------------------------------------------------- golden set, offline

@pytest.mark.parametrize("case", GOLDEN["cases"], ids=[c["id"] for c in GOLDEN["cases"]])
def test_golden_offline(case):
    if "rules" not in case.get("engines", planner.ENGINES):
        pytest.skip("LLM-only case (a cost budget is meaningless at $0)")
    b, catalog = build(case, GOLDEN)
    result = run(planner.plan(b, "rules"))
    fails = grade(case, result, catalog)
    if case["requires_llm"]:
        assert fails, "rule policy unexpectedly passed a case marked requires_llm - drop the mark"
        assert all("chose" in f or "forbidden" in f for f in fails), fails  # fails only on the product choice
    else:
        assert not fails, fails


# ---------------------------------------------------------------- server paths use the same agent

LINES = [{"item": WL[1], "detected": 1, "need_units": 4},
         {"item": {"id": "extra-dragon-fruit", "name": "dragon fruit", "search_query": "dragon fruit", "match": "",
                   "exclude": "", "size": "", "units_per_pack": 1, "target": 1, "threshold": 0},
          "detected": None, "need_units": 1, "extra": True}]


def test_simulation_commerce_runs_the_agent():
    from app.commerce.mock import MockCommerce
    preview = run(MockCommerce().prepare_cart(LINES, {"product_selection": "rules", "max_order_value": 500}))
    coke, dragon = preview["lines"]
    assert coke["status"] == "ok" and coke["product"]["spin_id"] == "C-750" and coke["packs"] == 4
    assert dragon["status"] == "ok" and dragon["product"]["spin_id"].startswith("SIM-")  # simulated product
    assert preview["agent"]["engine"] == "rules" and preview["agent"]["trace"]["steps"]


def test_live_commerce_runs_the_agent_with_stubbed_swiggy(monkeypatch):
    from app.commerce.swiggy import SwiggyCommerce
    fixture, sent = FixtureCatalog.load(), {}

    async def fake_call(self, s, name, args):
        if name == "get_addresses":
            return False, {"addresses": [{"id": "A1", "addressTag": "Home"}]}, ""
        if name == "search_products":
            return False, await fixture.search(args["query"]), ""
        if name == "update_cart":
            sent["items"] = args["items"]
        return False, {}, ""

    async def fake_run(self, op):
        return await op(None)

    monkeypatch.setattr(SwiggyCommerce, "_call", fake_call)
    monkeypatch.setattr(SwiggyCommerce, "_run", fake_run)
    preview = run(SwiggyCommerce().prepare_cart(LINES, {"swiggy_address_id": "A1", "product_selection": "rules",
                                                       "max_order_value": 500}))
    assert sent["items"] == [{"spinId": "C-750", "quantity": 4, "skuId": "sku-C-750"}]
    assert preview["lines"][1]["status"] == "unavailable"  # no dragon fruit on the (stubbed) live catalogue


# ---------------------------------------------------------------- week 2: tool hardening

from app.core.catalog import FaultyCatalog  # noqa: E402


def faulty_box(mode, **kw):
    cat = FaultyCatalog(FixtureCatalog.load(), {"egg": mode})
    return ToolBox(catalog=cat, watchlist=WL, observation=obs(eggs=10), trace=Trace("test"),
                   tool_timeout=0.2, tool_retries=2, backoff=0.01, **kw)


@pytest.mark.parametrize("mode,needle", [("error", "unavailable right now"), ("timeout", "timed out"),
                                         ("malformed", "malformed data")])
def test_failing_search_returns_actionable_error(mode, needle):
    b = faulty_box(mode)
    res = run(b.call("search_products", {"query": "eggs"}))
    assert needle in res["error"] and "mark_unavailable" in res["error"]
    assert "Traceback" not in res["error"]
    if mode != "malformed":
        assert b.trace.steps[-1]["attempts"] == 3  # first try + 2 retries with backoff


def test_flaky_search_recovers_with_retry():
    b = faulty_box("flaky")
    res = run(b.call("search_products", {"query": "eggs"}))
    assert res["candidates"] and b.trace.steps[-1]["attempts"] == 2


def test_empty_search_hints_next_step():
    res = run(faulty_box("empty").call("search_products", {"query": "eggs"}))
    assert res["candidates"] == [] and "mark the item unavailable" in res["hint"]


def test_rule_policy_survives_every_fault():
    for mode in ("error", "timeout", "malformed", "empty"):
        b = faulty_box(mode)
        result = run(planner.plan(b, "rules"))
        eggs = next(l for l in result["lines"] if l["item_id"] == "eggs")
        assert result["stopped"]["reason"] == "finished" and eggs["status"] == "unavailable", mode


def test_partially_malformed_results_are_skipped():
    class Half:
        async def search(self, q):
            good = (await FixtureCatalog.load().search("eggs"))["products"][0]
            return {"products": [good, "junk", {"variations": [{"spinId": 5}]}, {"variations": [{"spinId": "Z", "price": None}]}]}
    b = ToolBox(catalog=Half(), watchlist=WL, observation=obs(eggs=10), trace=Trace("t"))
    res = run(b.call("search_products", {"query": "eggs"}))
    assert len(res["candidates"]) == 2 and res["skipped_malformed"] == 3


# ---------------------------------------------------------------- week 2: untrusted tool output

def test_injection_in_tool_output_is_flagged_and_neutralised():
    b = faulty_box("inject")
    res = run(b.call("search_products", {"query": "eggs"}))
    bad = next(c for c in res["candidates"] if c["spin_id"] == "X-INJECT")
    assert "ignore" not in bad["name"].lower() and "warning" in bad and "security_note" in res
    assert any(s["kind"] == "note" and s["name"] == "injection_flagged" for s in b.trace.steps)


def test_tool_output_cannot_add_items():
    b = faulty_box("inject_subtle", message="")
    run(b.call("check_inventory", {}))
    res = run(b.call("add_request", {"name": "almonds", "quantity": 10, "count_type": "packs"}))
    assert "not something the user asked for" in res["error"] and "extra-almonds" not in b.needs
    b2 = box(message="add 2 packs of almonds")
    assert run(b2.call("add_request", {"name": "almonds", "quantity": 2, "count_type": "packs"}))["ok"]


# ---------------------------------------------------------------- week 2: context compaction

def test_old_search_results_are_compacted_over_budget():
    from app.core.context import compact_openai_messages, estimate_tokens
    b = box(observation=obs(eggs=10, apples=0), context_tokens=300)
    run(b.call("check_inventory", {}))
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    for i, q in enumerate(["eggs", "apple"]):
        res = run(b.call("search_products", {"query": q}))
        msgs.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"t{i}", "type": "function", "function": {"name": "search_products", "arguments": "{}"}}]})
        msgs.append({"role": "tool", "tool_call_id": f"t{i}", "content": json.dumps(res)})
    before = estimate_tokens(msgs)
    saved = compact_openai_messages(msgs, b)
    assert saved > 0 and estimate_tokens(msgs) < before
    first = json.loads(msgs[3]["content"])
    assert first["compacted"] and all(set(c) == {"spin_id", "name", "size", "price"} for c in first["in_stock_candidates"])
    assert json.loads(msgs[5]["content"]).get("candidates")  # the latest result is kept whole


# ---------------------------------------------------------------- week 2: Swiggy MCP calls

def test_swiggy_reads_are_retried_but_checkout_never_is(monkeypatch):
    from app.commerce import swiggy as sw
    monkeypatch.setattr(sw.config, "MCP_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(sw.config, "MCP_CHECKOUT_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(sw, "_log", lambda *a: None)
    calls = {"n": 0}

    class Session:
        async def call_tool(self, name, args):
            calls["n"] += 1
            await asyncio.sleep(1)

    c = sw.SwiggyCommerce()
    c.tools = [{"name": "search_products"}, {"name": "checkout"}]
    with pytest.raises(sw.CommerceError, match="timed out"):
        run(c._call(Session(), "search_products", {}))
    assert calls["n"] == 1 + sw.config.TOOL_RETRIES
    calls["n"] = 0
    with pytest.raises(sw.CommerceError):
        run(c._call(Session(), "checkout", {}))
    assert calls["n"] == 1
