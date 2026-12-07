"""Per-run caps on tool calls, time and cost, so a session always stops cleanly.

    meter = BudgetMeter(RunBudget.from_env(), clock)        # live: cost from audio and video minutes
    meter = BudgetMeter(RunBudget(), clock, live=False)     # text: cost from each model call

The tools ask meter.tool_call() before they run (forkcast.tools.guarded); a call past the turn
or session cap is refused with an error the model can act on. Whoever knows where turns begin
calls new_turn(). session_over() names the cap a session has passed ("minutes", "cost" or "tool_calls"); the
live observer then asks the model to say goodbye and ends the session, and the text agent stops
before calling the model again.

A live session's cost is an estimate from Google's published per-minute rates for the live model
(forkcast.pricing): the mic streams the whole time, plus the minutes Forkcast speaks, plus one
second of video per camera frame. A text session adds up the priced model calls.

Defaults, set by the author on 8 Dec 2026: 6 tool calls a turn, 40 a session, 20 minutes or
$0.25. Override with FORKCAST_MAX_TOOL_CALLS_PER_TURN, FORKCAST_MAX_TOOL_CALLS_PER_SESSION,
FORKCAST_MAX_SESSION_MINUTES and FORKCAST_MAX_SESSION_COST_USD.
"""

import os
from dataclasses import dataclass

from forkcast.clock import Clock
from forkcast.pricing import live_cost_usd

LIVE_MODEL = "gemini-4-live"


@dataclass(frozen=True)
class RunBudget:
    tool_calls_per_turn: int = 6
    tool_calls_per_session: int = 40
    session_minutes: float = 20
    session_cost_usd: float = 0.25

    @classmethod
    def from_env(cls) -> "RunBudget":
        d = cls()
        env = os.environ.get
        return cls(
            tool_calls_per_turn=int(env("FORKCAST_MAX_TOOL_CALLS_PER_TURN") or d.tool_calls_per_turn),
            tool_calls_per_session=int(
                env("FORKCAST_MAX_TOOL_CALLS_PER_SESSION") or d.tool_calls_per_session
            ),
            session_minutes=float(env("FORKCAST_MAX_SESSION_MINUTES") or d.session_minutes),
            session_cost_usd=float(env("FORKCAST_MAX_SESSION_COST_USD") or d.session_cost_usd),
        )


class BudgetMeter:
    def __init__(self, budget: RunBudget, clock: Clock, *, live: bool = True, model: str = LIVE_MODEL):
        self.budget = budget
        self.clock = clock
        self.live = live
        self.model = model
        self.started = clock.now()
        self._turn_calls = 0
        self._session_calls = 0
        self._out_of_calls = False  # a call was refused because the session's calls ran out
        self._agent_audio_s = 0.0
        self._video_s = 0.0
        self._text_cost = 0.0

    def new_turn(self) -> None:
        self._turn_calls = 0

    def tool_call(self) -> str | None:
        """Count one tool call; the cap it breaks ("turn_tool_calls", "session_tool_calls") or None.
        A refused call is not counted, so a model that retries doesn't use up the session faster."""
        if self._session_calls >= self.budget.tool_calls_per_session:
            self._out_of_calls = True
            return "session_tool_calls"
        if self._turn_calls >= self.budget.tool_calls_per_turn:
            return "turn_tool_calls"
        self._turn_calls += 1
        self._session_calls += 1
        return None

    def agent_audio(self, seconds: float) -> None:
        self._agent_audio_s += seconds

    def frame(self) -> None:
        self._video_s += 1.0  # the web app sends at most one frame a second

    def add_cost(self, usd: float | None) -> None:
        self._text_cost += usd or 0.0

    def elapsed_s(self) -> float:
        return (self.clock.now() - self.started).total_seconds()

    def cost_usd(self) -> float:
        if not self.live:
            return self._text_cost
        live = live_cost_usd(
            self.model, audio_in_s=self.elapsed_s(), audio_out_s=self._agent_audio_s, video_s=self._video_s
        )
        return (live or 0.0) + self._text_cost

    def session_over(self) -> str | None:
        """The cap this session has passed ("minutes", "cost" or "tool_calls"), or None."""
        if self._out_of_calls:
            return "tool_calls"
        if self.elapsed_s() > self.budget.session_minutes * 60:
            return "minutes"
        if self.cost_usd() > self.budget.session_cost_usd:
            return "cost"
        return None
