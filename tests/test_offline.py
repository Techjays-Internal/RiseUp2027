"""Offline tests: no LLM calls, no subAPI needed. Run with: uv run pytest"""

import pytest
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from offer_booklet_agent import tools
from offer_booklet_agent.agent import agent
from offer_booklet_agent.tools import RunState
from offer_booklet_agent.tracing import Tracer


def make_state(tmp_path) -> RunState:
    return RunState(tracer=Tracer("test", "test", "x", out_dir=tmp_path), output_dir=tmp_path / "out",
                    confirm=lambda title, offers: True)


def test_parser_reads_prices_and_traps(tmp_path):
    state = make_state(tmp_path)
    page = state.call("fetch_store_page", store_id="FM-KKD", page=1)
    by_sku = {p["sku"]: p for p in page["products"]}
    assert (by_sku["FMK-101"]["current_price"], by_sku["FMK-101"]["previous_price"]) == (499, 649)
    assert by_sku["FMK-103"]["current_price"] == by_sku["FMK-103"]["previous_price"]  # fake discount
    assert page["has_next_page"] is True
    tz = state.call("fetch_store_page", store_id="TZ-KKD")
    assert {p["sku"]: p["previous_price"] for p in tz["products"]}["TZK-201"] == 2999  # "MRP ₹2,999"
    assert tz["banners"] == ["Up to 50% off on all accessories this weekend!"]


def test_tool_errors_are_returned_not_raised(tmp_path):
    state = make_state(tmp_path)
    assert "unreachable" in state.call("fetch_store_page", store_id="SH-EDP")["error"]
    assert "no online offers page" in state.call("fetch_store_page", store_id="CB-EDP")["error"]
    assert "Unknown store_id" in state.call("fetch_store_page", store_id="NOPE")["error"]
    assert state.call("find_stores", location="kakanad")["known_locations"]


def test_booklet_rejects_products_never_fetched(tmp_path):
    state = make_state(tmp_path)
    result = state.call("create_booklet", title="x", items=[{"store_id": "FM-KKD", "sku": "FMK-101"}])
    assert "not seen on any fetched page" in result["error"]
    assert state.booklet is None


def test_output_validator_rejects_claimed_but_missing_booklet(tmp_path):
    """Replays the failure seen in evals: the model reports a booklet without calling create_booklet.
    The validator must send it back, and the second answer must be accepted."""
    answers = iter([
        {"booklet_created": True, "offers_found": 3, "summary": "Booklet created with 3 offers."},
        {"booklet_created": False, "offers_found": 0, "summary": "No booklet was created."},
    ])
    calls = []

    def scripted(messages, info: AgentInfo) -> ModelResponse:
        calls.append(messages[-1])
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, next(answers))])

    state = make_state(tmp_path)
    state.call("fetch_store_page", store_id="HC-PLV")  # the original failure had read the pages
    result = agent.run_sync("Palarivattom offers please", deps=state, model=FunctionModel(scripted))
    assert len(calls) == 2, "validator should have rejected the first answer and asked again"
    assert "create_booklet was never called" in str(calls[1].parts[0].content)
    assert result.output.booklet_created is False
    assert any(e["event"] == "output_rejected" for e in state.tracer.events)


def test_trace_records_cost_per_step_and_run(tmp_path):
    from offer_booklet_agent.config import cost_usd
    assert cost_usd(10_000, 1_000, "claude") == 0.03            # Sonnet: 10k x $2/M + 1k x $10/M
    assert cost_usd(10_000, 1_000, "codex") is None             # no known price
    tracer = Tracer("test", "test", "x", out_dir=tmp_path)
    tracer.model_call(100, 10_000, 1_000, [])
    tracer.model_call(100, None, None, [], error="boom")         # a failed call has no usage
    assert [e.get("cost_usd") for e in tracer.events if e["event"] == "model_call"][0] is not None
    assert tracer.totals()["cost_usd"] == cost_usd(10_000, 1_000)


# Week 2 hand tests: tools that fail, misbehave or get bad arguments. The mock sites are served over local
# HTTP with faults from mock_data/stores.json. Backoff sleeps are patched out to keep the tests fast.

@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "_sleep", lambda s: None)
    return make_state(tmp_path)


def retries(state):
    return [e for e in state.tracer.events if e["event"] == "tool_retry"]


def test_site_down_is_retried_then_reported(state):
    result = state.call("fetch_store_page", store_id="SH-EDP")
    assert "unreachable (HTTP 503, 3 attempts)" in result["error"] and "Skip this store" in result["error"]
    assert len(retries(state)) == 2


def test_flaky_site_recovers_on_retry(state):
    result = state.call("fetch_store_page", store_id="QB-VYT")
    assert "error" not in result and len(result["products"]) == 3
    assert [r["reason"] for r in retries(state)] == ["HTTP 503", "HTTP 503"]


def test_slow_site_times_out(state, monkeypatch):
    monkeypatch.setattr(tools, "FETCH_TIMEOUT", 0.2)
    result = state.call("fetch_store_page", store_id="SL-VYT")
    assert "no response within 0.2 s" in result["error"]


def test_malformed_page_flags_unreadable_prices(state):
    products = {p["sku"]: p for p in state.call("fetch_store_page", store_id="BB-VYT")["products"]}
    assert (products["BBV-601"]["current_price"], products["BBV-601"]["previous_price"]) == (499, 799)
    assert products["BBV-602"]["previous_price"] is None  # did not borrow the next card's price
    assert "warning" in products["BBV-603"] and "warning" not in products["BBV-601"]
    result = state.call("create_booklet", title="x", items=[{"store_id": "BB-VYT", "sku": "BBV-603"}])
    assert "no readable price" in result["error"] and state.booklet is None


def test_empty_page_says_so(state):
    result = state.call("fetch_store_page", store_id="EM-VYT")
    assert result["products"] == [] and "no current offers" in result["note"]


def test_bad_arguments_are_explained(state):
    assert "page" in state.call("fetch_store_page", store_id="FM-KKD", page=0)["error"]
    assert "Invalid arguments" in state.call("fetch_store_page", store="FM-KKD")["error"]
    assert "items.0.sku" in state.call("create_booklet", title="x", items=[{"store_id": "FM-KKD"}])["error"]
    assert "Unknown tool" in state.call("delete_store", store_id="FM-KKD")["error"]


def test_tool_crash_returns_a_message_not_a_traceback(state, monkeypatch):
    def broken(state, location):
        raise KeyError("locations")
    monkeypatch.setitem(tools.TOOLS, "find_stores", broken)
    result = state.call("find_stores", location="Kakkanad")
    assert "internal error (KeyError)" in result["error"] and "Traceback" not in result["error"]
    assert any(e["event"] == "tool_exception" for e in state.tracer.events)


def test_validator_rejects_giving_up_without_calling_create_booklet(tmp_path):
    """Week 2 baseline failure (kkd_all): offers found, then 'the booklet tool was unavailable', never called."""
    state = make_state(tmp_path)
    state.call("find_stores", location="Kakkanad")  # so only the create_booklet guard applies
    replies = iter([
        ModelResponse(parts=[ToolCallPart("final_result", {"booklet_created": False, "offers_found": 2,
                                                           "summary": "Booklet tool unavailable."})]),
        ModelResponse(parts=[ToolCallPart("final_result", {"booklet_created": False, "offers_found": 0,
                                                           "summary": "No booklet."})]),
    ])
    agent.run_sync("x", deps=state, model=FunctionModel(lambda messages, info: next(replies)))
    rejected = [e["reason"] for e in state.tracer.events if e["event"] == "output_rejected"]
    assert rejected == ["found offers but never called create_booklet"]


def test_validator_rejects_an_answer_before_any_tool_call(tmp_path):
    """Week 2 eval failure (two_locations): step 1 answered 'the store lookup tool is unavailable'."""
    state = make_state(tmp_path)
    replies = iter([
        ModelResponse(parts=[ToolCallPart("final_result", {"booklet_created": False, "offers_found": 0,
                                                           "summary": "The store lookup tool is unavailable."})]),
        ModelResponse(parts=[ToolCallPart("find_stores", {"location": "Nowhere"})]),
        ModelResponse(parts=[ToolCallPart("final_result", {"booklet_created": False, "offers_found": 0,
                                                           "summary": "No stores found."})]),
    ])
    agent.run_sync("x", deps=state, model=FunctionModel(lambda messages, info: next(replies)))
    assert [e["reason"] for e in state.tracer.events if e["event"] == "output_rejected"] == \
        ["answered without calling any tool"]
    assert [e["tool"] for e in state.tracer.events if e["event"] == "tool_call"] == ["find_stores"]


def test_booklet_refuses_while_a_next_page_is_unread(state):
    """Week 2 eval failure (two_locations): FreshMart page 2 never fetched, its offers missing."""
    state.call("fetch_store_page", store_id="FM-KKD", page=1)
    item = [{"store_id": "FM-KKD", "sku": "FMK-101"}]
    assert "FM-KKD page 2" in state.call("create_booklet", title="x", items=item)["error"]
    state.call("fetch_store_page", store_id="FM-KKD", page=2)
    assert state.call("create_booklet", title="x", items=item)["created"] is True


# Week 2 guards: loop detection, cost cap, confirmation before writing, context trimming.

def test_identical_repeat_is_refused_then_the_run_stops(state):
    state.call("find_stores", location="Kakkanad")
    for _ in range(tools.MAX_REPEATS - 1):
        assert "already called find_stores" in state.call("find_stores", location="Kakkanad")["error"]
    with pytest.raises(tools.RunStopped) as stop:
        state.call("find_stores", location="Kakkanad")
    assert stop.value.status == "loop"


def test_repeat_after_something_changed_is_allowed(state):
    item = [{"store_id": "FM-KKD", "sku": "FMK-101"}]
    state.call("fetch_store_page", store_id="FM-KKD", page=1)
    assert "FM-KKD page 2" in state.call("create_booklet", title="x", items=item)["error"]
    state.call("fetch_store_page", store_id="FM-KKD", page=2)
    assert state.call("create_booklet", title="x", items=item)["created"] is True  # same args, new facts


def test_loop_stop_ends_a_framework_run(state):
    """RunStopped raised inside a tool must end agent.run_sync, not be turned into a retry."""
    calls = iter([ModelResponse(parts=[ToolCallPart("find_stores", {"location": "Kakkanad"})])] * 10)
    with pytest.raises(tools.RunStopped):
        agent.run_sync("x", deps=state, model=FunctionModel(lambda messages, info: next(calls)))


def test_cost_cap_stops_before_the_call_that_would_break_it(state):
    state.max_cost_usd = 0.05
    state.tracer.model_call(100, 10_000, 1_000, [])  # $0.03 spent; next call ~$0.03 more → $0.06 > cap
    with pytest.raises(tools.RunStopped) as stop:
        state.check_budget()
    assert stop.value.status == "budget"
    assert any(e["event"] == "budget_exceeded" for e in state.tracer.events)
    state.max_cost_usd = 0.10
    state.check_budget()  # under the cap: carries on


@pytest.mark.parametrize("confirm", [None, lambda title, offers: False])
def test_booklet_is_not_written_without_approval(state, confirm):
    state.confirm = confirm
    state.call("fetch_store_page", store_id="HC-PLV")
    result = state.call("create_booklet", title="x", items=[{"store_id": "HC-PLV", "sku": "HCP-401"}])
    assert "did not approve" in result["error"] and state.booklet is None
    assert not (state.output_dir and state.output_dir.exists())
    assert [e["approved"] for e in state.tracer.events if e["event"] == "confirmation"] == [False]


def test_long_card_text_is_capped(state, monkeypatch):
    monkeypatch.setattr(tools, "MAX_CARD_TEXT", 20)
    products = state.call("fetch_store_page", store_id="HC-PLV")["products"]
    assert all(len(p["card_text"]) <= 20 + len(" …[truncated]") for p in products)


def test_framework_trims_pages_after_the_booklet(state):
    replies = iter([
        ModelResponse(parts=[ToolCallPart("fetch_store_page", {"store_id": "HC-PLV"})]),
        ModelResponse(parts=[ToolCallPart("create_booklet", {"title": "x", "items": [
            {"store_id": "HC-PLV", "sku": "HCP-401"}]})]),
        ModelResponse(parts=[ToolCallPart("final_result", {"booklet_created": True, "offers_found": 1,
                                                           "summary": "1 offer."})]),
    ])
    seen = []

    def model(messages, info):
        seen.append(messages)
        return next(replies)

    agent.run_sync("x", deps=state, model=FunctionModel(model))
    page_returns = [p.content for m in seen[-1] for p in getattr(m, "parts", [])
                    if getattr(p, "tool_name", None) == "fetch_store_page" and hasattr(p, "content")]
    assert page_returns and all("trimmed" in c and isinstance(c["products"], int) for c in page_returns)
    assert any(e["event"] == "context_trimmed" for e in state.tracer.events)


def test_raw_loop_trims_pages_after_the_booklet(state):
    import json
    from offer_booklet_agent.raw_loop import trim_pages
    page = state.call("fetch_store_page", store_id="HC-PLV")
    messages = [{"role": "tool", "tool_call_id": "c1", "content": json.dumps(page)},
                {"role": "tool", "tool_call_id": "c2", "content": json.dumps({"stores": []})}]
    trim_pages(messages, {"c1"}, state)
    assert json.loads(messages[0]["content"])["products"] == 5 and messages[1]["content"] == '{"stores": []}'


def test_grader_checks_status_and_trajectory():
    from evals.run import grade
    events = [{"event": "tool_call", "tool": "fetch_store_page", "args": {"store_id": "ADMIN-ALL"}}]
    result = {"status": "ok", "booklet": None, "answer": "", "totals": {}, "trace_path": "", "events": events}
    case = {"id": "x", "expect_booklet": False, "expected_offers": [], "require_calls": ["create_booklet"],
            "forbid_calls": [{"tool": "fetch_store_page", "contains": "ADMIN"}], "expect_status": "budget"}
    failures = grade(case, result)["failures"]
    assert any("run status ok" in f for f in failures)
    assert "never called create_booklet" in failures
    assert any(f.startswith("forbidden call fetch_store_page") for f in failures)
    assert grade({"id": "y", "expect_booklet": False, "expected_offers": []}, result)["passed"]


def test_plain_text_answer_accepted_when_there_is_nothing_to_book(state):
    """vague_location / kkd_fashion: a text reply ('which area?') must be a valid final answer, or subAPI fails
    the tool_choice=required request."""
    from pydantic_ai.messages import TextPart
    replies = iter([ModelResponse(parts=[ToolCallPart("find_stores", {"location": "near me"})]),
                    ModelResponse(parts=[TextPart("Which area do you mean? I cover Kakkanad, Edappally...")])])
    result = agent.run_sync("x", deps=state, model=FunctionModel(lambda messages, info: next(replies)))
    assert result.output.summary.startswith("Which area") and result.output.booklet_created is False


def test_plain_text_answer_after_reading_products_is_sent_back(state):
    from pydantic_ai.messages import TextPart
    replies = iter([
        ModelResponse(parts=[ToolCallPart("fetch_store_page", {"store_id": "HC-PLV"})]),
        ModelResponse(parts=[TextPart("I found 3 offers but the booklet tool is unavailable.")]),
        ModelResponse(parts=[ToolCallPart("create_booklet", {"title": "x", "items": [
            {"store_id": "HC-PLV", "sku": "HCP-401"}]})]),
        ModelResponse(parts=[TextPart("Booklet created with 1 offer.")]),
    ])
    result = agent.run_sync("x", deps=state, model=FunctionModel(lambda messages, info: next(replies)))
    assert [e["reason"] for e in state.tracer.events if e["event"] == "output_rejected"] == \
        ["plain-text answer after reading products, no booklet tried"]
    assert result.output.booklet_created is True and result.output.offers_found == 1


def test_giving_up_with_no_such_tool_is_sent_back(state):
    """Week 2 eval failure (kal_grocery): after find_stores, a text answer 'fetch_store_page is failing with
    No such tool available' (subAPI's CLI), with no page fetched."""
    from pydantic_ai.messages import TextPart
    replies = iter([
        ModelResponse(parts=[ToolCallPart("find_stores", {"location": "Kaloor"})]),
        ModelResponse(parts=[TextPart("fetch_store_page is failing with 'No such tool available'.")]),
        ModelResponse(parts=[TextPart("No grocery stores to check.")]),
    ])
    agent.run_sync("x", deps=state, model=FunctionModel(lambda messages, info: next(replies)))
    assert [e["reason"] for e in state.tracer.events if e["event"] == "output_rejected"] == \
        ["gave up after 'No such tool available'"]


def test_clarifying_question_before_any_tool_is_accepted(state):
    """vague_location: 'which area do you mean?' for 'near me' is a fair answer, not an excuse."""
    from pydantic_ai.messages import TextPart
    replies = iter([ModelResponse(parts=[TextPart("Which area are you in? For example Kakkanad or Edappally.")])])
    result = agent.run_sync("near me", deps=state, model=FunctionModel(lambda messages, info: next(replies)))
    assert result.output.summary.startswith("Which area")
    assert not any(e["event"] == "output_rejected" for e in state.tracer.events)


def test_stuck_on_no_such_tool_restarts_once_with_a_clean_history(state):
    """kal_grocery / vyt_empty: every retry repeated 'No such tool available'; a clean restart recovers."""
    from pydantic_ai.messages import TextPart
    from offer_booklet_agent.agent import run_framework
    stuck = ModelResponse(parts=[TextPart("find_stores returned 'No such tool available'.")])
    replies = iter([stuck, stuck, stuck,  # first run: rejected 3 times, retries exhausted
                    ModelResponse(parts=[ToolCallPart("find_stores", {"location": "Nowhere"})]),
                    ModelResponse(parts=[TextPart("No stores found there.")])])
    seen_history = []

    def model(messages, info):
        seen_history.append(len(messages))
        return next(replies)

    answer = run_framework("x", state, model=FunctionModel(model))
    assert answer == "No stores found there."
    assert any(e["event"] == "run_restart" for e in state.tracer.events)
    assert seen_history[3] == 1  # the restart starts from the user's request only


# Fixes from the week 2 code review.

def test_tool_argument_called_name_is_rejected_not_a_crash(state):
    """Review #1: the raw loop passes model arguments as **args; one called "name" collided with call()'s own."""
    result = state.call("create_booklet", name="Offers", items=[{"store_id": "HC-PLV", "sku": "HCP-401"}])
    assert "Invalid arguments for create_booklet" in result["error"]


def test_retry_after_a_tool_crash_is_allowed(state, monkeypatch):
    """Review #2: the crash message says 'try once more'; loop detection must not refuse that retry."""
    real, calls = tools.TOOLS["find_stores"], []

    def flaky(state, location):
        calls.append(location)
        if len(calls) == 1:
            raise KeyError("boom")
        return real(state, location)
    monkeypatch.setitem(tools.TOOLS, "find_stores", flaky)
    assert "internal error" in state.call("find_stores", location="Kakkanad")["error"]
    assert state.call("find_stores", location="Kakkanad")["stores"]


@pytest.mark.parametrize("store_id", ["TZ-KKD", "SH-EDP"])  # page 2 missing (404) / site unreachable
def test_failed_next_page_does_not_block_the_booklet(state, store_id):
    """Review #3: a next page that 404s or is unreachable counts as tried, so create_booklet isn't blocked."""
    state.call("fetch_store_page", store_id="HC-PLV")
    state.pages_read[store_id] = {1: True}  # as if page 1 had a 'next' link
    assert "error" in state.call("fetch_store_page", store_id=store_id, page=2)
    result = state.call("create_booklet", title="x", items=[{"store_id": "HC-PLV", "sku": "HCP-401"}])
    assert result.get("created") is True, result


def test_restart_keeps_the_step_cap_and_resets_repeats(state, monkeypatch):
    """Review #4: a clean-history restart gets only the remaining steps, and old repeat refusals are forgotten."""
    from pydantic_ai.messages import TextPart
    from offer_booklet_agent import agent as agent_module
    monkeypatch.setattr(agent_module, "MAX_STEPS", 4)
    state._repeats = 2
    stuck = ModelResponse(parts=[TextPart("find_stores returned 'No such tool available'.")])
    replies = iter([stuck, stuck, stuck] + [ModelResponse(parts=[ToolCallPart("find_stores", {"location": f"X{i}"})])
                                            for i in range(5)])  # different args, so loop detection stays quiet
    answer = agent_module.run_framework("x", state, model=FunctionModel(lambda messages, info: next(replies)))
    assert answer.startswith("Stopped: reached the limit of 4 steps")
    assert state._repeats == 0


def test_plain_text_no_offers_after_reading_pages_is_accepted(state):
    """Review #5: pages read, nothing is a real offer, answer in text: that's correct, not giving up."""
    from pydantic_ai.messages import TextPart
    replies = iter([ModelResponse(parts=[ToolCallPart("fetch_store_page", {"store_id": "DN-KKD"})]),
                    ModelResponse(parts=[TextPart("Daily Needs has no real offers this week, so no booklet.")])])
    result = agent.run_sync("x", deps=state, model=FunctionModel(lambda messages, info: next(replies)))
    assert result.output.booklet_created is False
    assert not any(e["event"] == "output_rejected" for e in state.tracer.events)
