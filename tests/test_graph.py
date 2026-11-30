"""Graph wiring tests with a stub model. No network, no key."""

from typing import Any, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from scheme_agent.graph import ProfileUpdate, build_graph, initial_state
from scheme_agent.prompts import CAVEAT
from scheme_agent.state import Profile, Rule, Scheme


class StubLLM(BaseChatModel):
    """Returns a canned ProfileUpdate for structured calls and canned text otherwise."""

    update: ProfileUpdate = ProfileUpdate()
    text: str = "stub answer"

    @property
    def _llm_type(self) -> str:
        return "stub"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.text))])

    def with_structured_output(self, schema: Any, **kwargs: Any):
        update = self.update

        class _Runnable:
            def invoke(self, _input, config: Optional[dict] = None):
                return update

        return _Runnable()


def scheme(id, *rules):
    return Scheme(
        id=id, name=id, ministry="m", category="health", summary="s", benefit="b",
        eligibility=list(rules), required_documents=[],
        apply_url="https://x.gov.in", source_url="https://x.gov.in",
    )


ONE_FIELD = [scheme("a", Rule(field="is_bpl", op="is_true", value=True))]


def run(llm, schemes, state, text):
    graph = build_graph(llm, schemes)
    state = {**state, "messages": state["messages"] + [HumanMessage(content=text)]}
    return graph.invoke(state)


def test_extract_merges_only_non_null():
    llm = StubLLM(update=ProfileUpdate(age=30))
    state = initial_state()
    state["profile"] = Profile(gender="female")
    out = run(llm, ONE_FIELD, state, "I am 30")
    assert out["profile"].age == 30
    assert out["profile"].gender == "female"


def test_unknown_answer_leaves_field_null():
    llm = StubLLM(update=ProfileUpdate())
    out = run(llm, ONE_FIELD, initial_state(), "I don't know")
    assert out["profile"].is_bpl is None


def test_decide_asks_when_one_field_missing():
    llm = StubLLM(update=ProfileUpdate(), text="Are you on the BPL list?")
    out = run(llm, ONE_FIELD, initial_state(), "hello")
    assert out["ask_turns"] == 1
    assert out["done"] is False
    assert out["messages"][-1].content == "Are you on the BPL list?"


def test_decide_answers_after_4_ask_turns():
    llm = StubLLM(update=ProfileUpdate(), text="final")
    state = initial_state()
    state["ask_turns"] = 4
    out = run(llm, ONE_FIELD, state, "still unsure")
    assert out["done"] is True
    assert out["messages"][-1].content.startswith("final")  # answered, did not ask a 5th time


def test_answer_ends_with_caveat():
    llm = StubLLM(update=ProfileUpdate(is_bpl=True), text="You qualify for a.")
    out = run(llm, ONE_FIELD, initial_state(), "yes bpl")
    assert out["done"] is True
    assert out["messages"][-1].content.rstrip().endswith(CAVEAT)
    assert [r.status for r in out["results"]] == ["eligible"]
