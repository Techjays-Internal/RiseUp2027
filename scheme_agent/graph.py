"""LangGraph agent: extract -> match -> decide -> (ask | answer)."""

import os
import sys
import time
from collections import Counter
from typing import Annotated, Literal, Optional, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from .prompts import ANSWER_SYSTEM, ASK_SYSTEM, CAVEAT, EXTRACT_SYSTEM
from .rules import MatchResult, match_all
from .state import FIELD_HINTS, Profile, Scheme
from .trace import Tracer

MAX_ASK_TURNS = 4
FIELDS_PER_ASK = 3
CLOSE_MAX_UNKNOWN = 2  # a "maybe" scheme is close if at most this many fields are unknown


class ProfileUpdate(Profile):
    """Structured output of the extract node. Only non-null fields are applied."""


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    profile: Profile
    results: list[MatchResult]
    ask_turns: int
    done: bool
    tracer: Optional[Tracer]  # not persisted; set per invoke to record the run


def initial_state() -> AgentState:
    return {"messages": [], "profile": Profile(), "results": [], "ask_turns": 0, "done": False, "tracer": None}


DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


def make_llm() -> BaseChatModel:
    """Pick the provider from the environment.

    GOOGLE_API_KEY set           -> Gemini (free tier), model from GEMINI_MODEL.
    else Anthropic credentials   -> Claude via the Anthropic SDK, model from ANTHROPIC_MODEL.
    """
    from dotenv import load_dotenv

    load_dotenv()
    if os.getenv("GOOGLE_API_KEY"):
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL))
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN") or _has_ant_profile():
        from langchain_anthropic import ChatAnthropic

        # No temperature: current Claude models reject non-default sampling parameters.
        return ChatAnthropic(model=os.getenv("ANTHROPIC_MODEL", DEFAULT_CLAUDE_MODEL), max_tokens=4096)
    raise SystemExit(
        "No model credentials found. Put GOOGLE_API_KEY (Gemini) or ANTHROPIC_API_KEY (Claude) in .env "
        "(copy .env.example), or run `ant auth login` for Claude."
    )


def _has_ant_profile() -> bool:
    from pathlib import Path

    home = Path.home()
    return any((home / rel).exists() for rel in (".config/anthropic", "AppData/Roaming/anthropic"))


def _text(content) -> str:
    """Flatten a chat model's content (str or list of blocks) to plain text."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "".join(parts)


def _is_close(r: MatchResult) -> bool:
    return r.status == "maybe" and 1 <= len(r.unknown_fields) <= CLOSE_MAX_UNKNOWN


def _missing_fields(results: list[MatchResult], limit: int = FIELDS_PER_ASK) -> list[str]:
    """Fields whose answer would resolve the most close 'maybe' schemes."""
    counter: Counter[str] = Counter()
    for r in results:
        if _is_close(r):
            counter.update(r.unknown_fields)
    return [f for f, _ in counter.most_common(limit)]


def _reason(r: MatchResult, scheme: Scheme) -> str:
    rules = {rule.field: rule for rule in scheme.eligibility + [x for g in scheme.any_of for x in g]}
    parts = []
    for field in r.passed:
        rule = rules.get(field)
        parts.append(rule.note if rule and rule.note else FIELD_HINTS.get(field, field))
    return "; ".join(parts) or "meets all listed conditions"


def _summary(results: list[MatchResult], schemes: list[Scheme]) -> str:
    by_id = {s.id: s for s in schemes}
    lines = ["ELIGIBLE:"]
    for r in results:
        if r.status == "eligible":
            s = by_id[r.scheme_id]
            lines.append(
                f"- {s.name} | why: {_reason(r, s)} | benefit: {s.benefit} | "
                f"documents: {', '.join(s.required_documents)} | apply: {s.apply_url}"
            )
    if len(lines) == 1:
        lines.append("- none")
    lines.append("MAYBE (not enough information):")
    maybes = [r for r in results if r.status == "maybe"]
    for r in maybes:
        s = by_id[r.scheme_id]
        needs = "; ".join(FIELD_HINTS.get(f, f) for f in r.unknown_fields)
        lines.append(f"- {s.name} | needs to confirm: {needs}")
    if not maybes:
        lines.append("- none")
    return "\n".join(lines)


def build_graph(llm: BaseChatModel, schemes: list[Scheme]):
    # json_schema = Claude structured outputs: schema-constrained, no forced tool choice.
    extractor = llm.with_structured_output(ProfileUpdate, method="json_schema")

    def extract(state: AgentState) -> dict:
        known = state["profile"].known_fields()
        system = SystemMessage(content=EXTRACT_SYSTEM.format(known=known or "nothing yet"))
        update = extractor.invoke([system, *state["messages"]])
        merged = state["profile"].model_copy(update=update.known_fields())
        return {"profile": merged}

    def match(state: AgentState) -> dict:
        t0 = time.perf_counter()
        results = match_all(schemes, state["profile"])
        tracer = state.get("tracer")
        if tracer is not None:
            counts = Counter(r.status for r in results)
            tracer.tool_call(
                "match_all", (time.perf_counter() - t0) * 1000,
                known_fields=len(state["profile"].known_fields()), schemes=len(schemes),
                eligible=counts["eligible"], maybe=counts["maybe"], not_eligible=counts["not_eligible"],
            )
        return {"results": results}

    def decide(state: AgentState) -> Literal["ask", "answer"]:
        if state["ask_turns"] >= MAX_ASK_TURNS:
            return "answer"
        return "ask" if any(_is_close(r) for r in state["results"]) else "answer"

    def ask(state: AgentState) -> dict:
        fields = _missing_fields(state["results"])
        questions = "\n".join(f"- {FIELD_HINTS.get(f, f)}" for f in fields)
        system = SystemMessage(content=ASK_SYSTEM.format(questions=questions))
        reply = llm.invoke([system, *state["messages"]])
        text = _text(reply.content)
        return {"messages": [AIMessage(content=text)], "ask_turns": state["ask_turns"] + 1, "done": False}

    def answer(state: AgentState) -> dict:
        system = SystemMessage(content=ANSWER_SYSTEM.format(summary=_summary(state["results"], schemes), caveat=CAVEAT))
        reply = llm.invoke([system, *state["messages"]])
        text = _text(reply.content)
        if not text.rstrip().endswith(CAVEAT):
            text = text.rstrip() + "\n\n" + CAVEAT
        return {"messages": [AIMessage(content=text)], "done": True, "ask_turns": 0}

    g = StateGraph(AgentState)
    g.add_node("extract", extract)
    g.add_node("match", match)
    g.add_node("ask", ask)
    g.add_node("answer", answer)
    g.set_entry_point("extract")
    g.add_edge("extract", "match")
    g.add_conditional_edges("match", decide, {"ask": "ask", "answer": "answer"})
    g.add_edge("ask", END)
    g.add_edge("answer", END)
    return g.compile()
