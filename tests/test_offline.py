"""Offline tests: no LLM calls, no subAPI needed. Run with: uv run pytest"""

from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from offer_booklet_agent.agent import agent
from offer_booklet_agent.tools import RunState
from offer_booklet_agent.tracing import Tracer


def make_state(tmp_path) -> RunState:
    return RunState(tracer=Tracer("test", "test", "x", out_dir=tmp_path), output_dir=tmp_path / "out")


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
    result = agent.run_sync("Palarivattom offers please", deps=state, model=FunctionModel(scripted))
    assert len(calls) == 2, "validator should have rejected the first answer and asked again"
    assert "create_booklet was never called" in str(calls[1].parts[0].content)
    assert result.output.booklet_created is False
    assert any(e["event"] == "output_rejected" for e in state.tracer.events)
