"""Tests added from the whole-branch review. Each reproduces a finding."""

import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import ValidationError

from scheme_agent import cli
from scheme_agent.data import load_schemes
from scheme_agent.graph import ProfileUpdate, _missing_fields, _summary, build_graph, initial_state, make_llm
from scheme_agent.personas import Persona
from scheme_agent.rules import MatchResult, match_all
from scheme_agent.state import Profile, Rule, Scheme
from tests.stubs import StubLLM


def scheme(id, *rules, note=""):
    return Scheme(
        id=id, name=id, ministry="m", category="health", summary="s", benefit="b",
        eligibility=list(rules), required_documents=[],
        apply_url="https://x.gov.in", source_url="https://x.gov.in",
    )


# 1. Critical: CLI turn must keep conversation history.
def test_cli_turn_keeps_history():
    llm = StubLLM(update=ProfileUpdate(), text="Are you on the BPL list?", seen=[])
    schemes = [scheme("a", Rule(field="is_bpl", op="is_true", value=True))]
    graph = build_graph(llm, schemes)
    state = cli._turn(graph, initial_state(), "hello")
    state = cli._turn(graph, state, "yes")
    contents = [m.content for m in state["messages"]]
    assert contents == ["hello", "Are you on the BPL list?", "yes", "Are you on the BPL list?"]
    # the extractor on turn two saw the agent's earlier question
    second_extract_input = llm.seen[2]
    assert any(isinstance(m, AIMessage) for m in second_extract_input)


# 2. Important: only fields from schemes 1-2 answers away are asked.
def test_missing_fields_only_counts_close_schemes():
    results = [
        MatchResult(scheme_id="far", status="maybe", unknown_fields=["is_student", "social_category", "education_level"]),
        MatchResult(scheme_id="near", status="maybe", unknown_fields=["has_bank_account"]),
    ]
    assert _missing_fields(results, limit=3) == ["has_bank_account"]


def test_ask_can_cover_three_fields():
    results = [
        MatchResult(scheme_id="a", status="maybe", unknown_fields=["has_bank_account", "is_bpl"]),
        MatchResult(scheme_id="b", status="maybe", unknown_fields=["has_own_house"]),
    ]
    assert len(_missing_fields(results)) == 3


def test_answer_resets_ask_turns():
    llm = StubLLM(update=ProfileUpdate(is_bpl=True), text="done", seen=[])
    schemes = [scheme("a", Rule(field="is_bpl", op="is_true", value=True))]
    state = initial_state()
    state["ask_turns"] = 2
    out = cli._turn(build_graph(llm, schemes), state, "yes bpl")
    assert out["done"] is True
    assert out["ask_turns"] == 0


# 3. Important: persona runner answers only what was asked.
def test_run_persona_replies_only_asked_fields():
    llm = StubLLM(update=ProfileUpdate(age=40), text="Are you on the BPL list?", seen=[])
    schemes = [
        scheme("a", Rule(field="is_bpl", op="is_true", value=True)),
        scheme("b", Rule(field="age", op="gte", value=18)),
    ]
    persona = Persona(name="t", story="I am forty.", profile=Profile(age=40, is_bpl=True, gender="male"), expected_eligible=["a", "b"])
    state = cli.run_persona(llm, schemes, persona, quiet=True)
    reply = state["messages"][2].content
    payload = json.loads(reply.split(": ", 1)[1])
    assert set(payload) == {"is_bpl"}


# 4. Important: occupation is an enum so the strict schema cannot emit free text.
def test_occupation_rejects_free_text():
    with pytest.raises(ValidationError):
        Profile(occupation="handloom weaver")
    assert Profile(occupation="artisan").occupation == "artisan"


# 5. Important: every profile field carries a description the schema passes to the model.
def test_profile_fields_have_descriptions():
    for name, f in Profile.model_fields.items():
        assert f.description, name
        assert "null" in f.description.lower(), name


# 6. Important: the answer summary carries the reason a scheme matched.
def test_summary_includes_reason_for_eligible():
    s = Scheme(
        id="a", name="Scheme A", ministry="m", category="health", summary="s", benefit="b",
        eligibility=[Rule(field="is_bpl", op="is_true", value=True, note="holds a BPL card")],
        required_documents=["Aadhaar"], apply_url="https://x.gov.in", source_url="https://x.gov.in",
    )
    text = _summary(match_all([s], Profile(is_bpl=True)), [s])
    assert "holds a BPL card" in text


# 8. Important: missing key gives one helpful line, not a traceback.
def test_make_llm_without_key_raises_helpful_error(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "")
    monkeypatch.setattr("scheme_agent.graph._has_ant_profile", lambda: False)
    with pytest.raises(SystemExit) as exc:
        make_llm()
    assert "GOOGLE_API_KEY" in str(exc.value) and ".env" in str(exc.value)


# 9. Important: bad data fails at load time, not silently at runtime.
def test_load_schemes_fails_fast_on_bad_rule(tmp_path):
    bad = tmp_path / "schemes.json"
    bad.write_text(json.dumps([{
        "id": "bad", "name": "bad", "ministry": "m", "category": "health", "summary": "s", "benefit": "b",
        "eligibility": [{"field": "shoe_size", "op": "gte", "value": 1}],
        "required_documents": [], "apply_url": "https://x.gov.in", "source_url": "https://x.gov.in",
    }]), encoding="utf-8")
    with pytest.raises(ValueError, match="shoe_size"):
        load_schemes(bad)


def test_shipped_personas_use_enum_occupations():
    from scheme_agent.personas import load_personas
    for p in load_personas():
        assert p.profile.occupation is not None, p.name


# Live-run robustness: a rate-limited persona is retried after a pause, not reported as ERROR.
def test_with_backoff_retries_rate_limit_then_succeeds(monkeypatch):
    sleeps = []
    monkeypatch.setattr(cli.time, "sleep", lambda s: sleeps.append(s))
    calls = {"n": 0}

    class RateLimited(Exception):
        pass

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RateLimited("429 RESOURCE_EXHAUSTED")
        return "ok"

    assert cli._with_backoff(flaky, is_rate_limit=lambda e: "429" in str(e), retries=3, base_delay=7) == "ok"
    assert calls["n"] == 3
    assert sleeps == [7, 14]


def test_with_backoff_reraises_other_errors(monkeypatch):
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)

    def boom():
        raise ValueError("not a rate limit")

    with pytest.raises(ValueError):
        cli._with_backoff(boom, is_rate_limit=lambda e: "429" in str(e), retries=3, base_delay=1)


# Providers like Gemini return content as a list of blocks; the user must see plain text.
def test_answer_handles_block_list_content():
    from scheme_agent.graph import _text
    assert _text("plain") == "plain"
    assert _text([{"type": "text", "text": "Hello "}, {"type": "text", "text": "there"}]) == "Hello there"
    assert _text([{"type": "thinking", "thinking": "..."}, {"type": "text", "text": "x"}]) == "x"


def test_ask_node_emits_plain_text_from_block_list():
    class BlockStub(StubLLM):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            from langchain_core.outputs import ChatGeneration, ChatResult
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=[{"type": "text", "text": "Are you on the BPL list?"}]))])

    llm = BlockStub(update=ProfileUpdate(), seen=[])
    schemes = [scheme("a", Rule(field="is_bpl", op="is_true", value=True))]
    state = cli._turn(build_graph(llm, schemes), initial_state(), "hello")
    assert state["messages"][-1].content == "Are you on the BPL list?"
