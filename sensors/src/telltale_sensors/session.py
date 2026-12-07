"""Running per-session state kept by the engine (tokens, steps, action history, flags).

The engine updates this *before* running sensors on a span, so sensors see totals that include
the current span. In-memory here; M09 can preload it from storage after a restart.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from telltale_core.models import PayloadRecord, SpanRecord
from telltale_core.schema import EventType
from telltale_sensors.spans import ACTION_EVENTS, args_hash, token_counts, tool_of


@dataclass
class Action:
    span_id: str
    tool: str
    args_hash: str
    event_type: EventType


@dataclass
class SessionState:
    session_id: str
    tokens: int = 0  # exact provider-reported tokens only
    steps: int = 0
    seq: int = 0
    max_loop_step: int = 0
    seen: set[str] = field(default_factory=set)
    actions: list[Action] = field(default_factory=list)
    flags: set[str] = field(default_factory=set)
    step_by_span: dict[str, int] = field(default_factory=dict)
    action_keys: dict[str, tuple[str, str]] = field(default_factory=dict)  # span → (tool, args)
    # D-16: estimated tokens per span (spans without provider usage); kept apart from ``tokens``
    estimated_by_span: dict[str, int] = field(default_factory=dict)

    @property
    def estimated_tokens(self) -> int:
        return sum(self.estimated_by_span.values())

    @property
    def step_count(self) -> int:
        """Agent steps so far: the larger of counted actions/model calls and the SDK step."""
        return max(self.steps, self.max_loop_step)


class SessionStats:
    """Per-session running totals. ``observe`` is idempotent per span ID."""

    def __init__(self, max_actions: int = 200) -> None:
        self._sessions: dict[str, SessionState] = {}
        self._max_actions = max_actions

    def get(self, session_id: str) -> SessionState:
        state = self._sessions.get(session_id)
        if state is None:
            state = self._sessions[session_id] = SessionState(session_id)
        return state

    def sessions(self) -> Iterable[SessionState]:
        return self._sessions.values()

    def observe(self, span: SpanRecord, payload: PayloadRecord | None) -> SessionState:
        state = self.get(span.session_id)
        if span.span_id in state.seen:
            return state
        state.seen.add(span.span_id)
        state.seq += 1
        counts = token_counts(span)
        if counts:
            state.tokens += sum(counts.values())
        if span.loop_step is not None:
            state.max_loop_step = max(state.max_loop_step, span.loop_step)
        if span.event_type in ACTION_EVENTS or span.event_type is EventType.LLM_CALL:
            state.steps += 1
        state.step_by_span[span.span_id] = (
            span.loop_step if span.loop_step is not None else state.seq
        )
        if span.event_type in ACTION_EVENTS:
            tool = tool_of(span) or str(span.event_type)
            args = payload.input_redacted if payload is not None else None
            key = args_hash(tool, args if args is not None else span.payload_hash)
            state.actions.append(Action(span.span_id, tool, key, span.event_type))
            state.action_keys[span.span_id] = (tool, key)
            if len(state.actions) > self._max_actions:
                del state.actions[: -self._max_actions]
        return state

    def step_of(self, span: SpanRecord) -> int | None:
        state = self._sessions.get(span.session_id)
        if state is not None and span.span_id in state.step_by_span:
            return state.step_by_span[span.span_id]
        return span.loop_step
