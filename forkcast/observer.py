"""The default per-session observer: guardrails in code, plus telemetry.

It watches every message the live bridge sends to the browser:
- Forkcast's final replies are checked for shaming words, medical claims and calorie numbers
  that no lookup supports; a slip gets a short correction cue, so Forkcast fixes it out loud.
- The user's final words are checked for red flags (chest pain, trouble breathing, ...); a red
  flag stops the food talk, points to real help and pauses nudges for a day.
- Tool calls, lookups and replies feed the session's stats, logged once at the end without any
  words or ids (only a fingerprint of the user).
"""

import json
import logging
import re
from datetime import timedelta

from forkcast.budget import LIVE_MODEL
from forkcast.clock import Clock
from forkcast.guardrails import check_agent_text, check_user_text, correction_cue, red_flag_cue
from forkcast.ids import user_ref
from forkcast.live import CLOSE_LIMIT, BridgeControl, BridgeObserver, MicMeter
from forkcast.pricing import live_cost_from_tokens
from forkcast.telemetry import SessionStats
from forkcast.trace import format_call, summarize_result

log = logging.getLogger(__name__)

RED_FLAG_PAUSE = timedelta(hours=24)
# At most this many correction cues per session, so a stubborn slip can't loop the model.
MAX_CORRECTIONS = 4
# Saying it remembered something is a claim, like a calorie number: it needs a tool call behind it.
MEMORY_CLAIM = re.compile(
    r"\b(?:noted|i'?ve (?:saved|made a note|written)|i'?ll (?:remember|keep (?:that|it) in mind|note)|"
    r"saved (?:that|it)|made a note|got (?:that|it) down)\b",
    re.IGNORECASE,
)
MEMORY_TOOLS = {"remember", "update_profile"}
UNSAVED_MEMORY_CUE = (
    "[app] You told the user you saved what they said, but you did not call remember or "
    "update_profile, so nothing was saved. Call it now with what they told you, then carry on "
    "without mentioning this."
)
# Tools whose responses carry calorie ranges Forkcast may quote.
_RANGE_TOOLS = {"lookup_nutrition", "log_meal", "update_meal", "get_today_summary"}


def _range(d: dict) -> tuple[int, int] | None:
    for low, high in (("plate_kcal_low", "plate_kcal_high"), ("kcal_low", "kcal_high")):
        if isinstance(d.get(low), int | float) and isinstance(d.get(high), int | float):
            return int(d[low]), int(d[high])
    return None


WRAP_UP_CUE = (
    "[app] This session has reached its limit. Say goodbye warmly in one short "
    "sentence and tell the user they can press Start talking to begin a new session."
)
WRAP_UP_GRACE_S = 20  # how long the goodbye may take before the session ends anyway


class SessionObserver(BridgeObserver):
    def __init__(self, user_id: str, session_id: str, *, clock: Clock, store, scheduler=None):
        self.user_id = user_id
        self.clock = clock
        self.store = store
        self.scheduler = scheduler
        self.stats = SessionStats(session_id, user_id, clock)
        self.control: BridgeControl | None = None
        self.plate_range: tuple[int, int] | None = None
        self.allowed: list[tuple[int, int]] = []
        self.last_violations = []
        self._turn_tools: set[str] = set()
        self._turn_claims_memory = False
        self._corrections = 0
        self.loop_guard = None  # the session's tools.LoopGuard, set by the server
        self.budget = None  # the session's budget.BudgetMeter, set by the server
        self._wrap_up_at = None  # when the goodbye cue went out
        self._turn_open = False  # Forkcast has spoken since its last turn ended
        self._old_turn_running = False  # a turn was under way when the cue went out
        self._goodbye_spoken = False  # Forkcast has spoken since the cue, in a turn of its own
        # The per-step trace (forkcast.trace), set by the server: one tool_call and tool_result
        # per tool, and a model_call and final per model turn, with latency and the budget's cost
        # estimate. Words and tool arguments go in only when log_transcripts is on.
        self.tracer = None
        self.log_transcripts = False
        self._turn_started = None  # when the model's turn began: the user's last words, or its first output
        self._tool_started: dict[str, list] = {}
        self._turn_cost = 0.0  # the budget's estimate when the turn began
        self._turn_n = 0
        self._agent_words: list[str] = []
        self._turn_tokens = None  # the live API's last usage report in this turn
        self._turn_modality = None  # its tokens per modality, when the API reports them

    async def on_start(self, control: BridgeControl) -> None:
        self.control = control
        # Today's totals and meals are in the instruction, so Forkcast may quote them.
        today = self.store.today_summary(self.user_id, self.clock.now().date())
        self._allow(today)
        for meal in today.get("meals", []):
            self._allow(meal)

    def _allow(self, d: dict) -> None:
        r = _range(d)
        if r and r not in self.allowed:
            self.allowed.append(r)

    async def on_server_message(self, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "audio":
            self.stats.agent_audio()
            self._agent_spoke()
            if self.budget is not None:
                # base64 of PCM16 mono at 24 kHz: 4 characters carry 3 bytes, 48,000 bytes a second
                self.budget.agent_audio(len(msg.get("data") or "") * 3 / 4 / 48_000)
        elif kind == "tool_call":
            self.stats.tool_call(msg.get("name", ""))
            self._turn_tools.add(msg.get("name", ""))
            self._trace_tool_call(msg.get("name", ""), msg.get("args") or {})
        elif kind == "turn_complete":
            self._trace_turn(interrupted=False)
            self._end_turn()
            if self.loop_guard is not None:
                self.loop_guard.new_turn()
            if self.budget is not None:
                self.budget.new_turn()
            if self._turn_over() and self.control is not None:
                self.control.end(CLOSE_LIMIT)  # the goodbye has been said
                return
        elif kind == "interrupted":
            self._trace_turn(interrupted=True)
            if self._turn_over() and self.control is not None:
                self.control.end(CLOSE_LIMIT)
                return
        elif kind == "usage":
            self._turn_tokens = {k: msg.get(k) for k in ("prompt", "output", "total")}
            self._turn_modality = msg.get("by_modality")
        elif kind == "tool":
            self._trace_tool_result(msg.get("name", ""), msg.get("response") or {})
            self._on_tool(msg.get("name", ""), msg.get("response") or {})
        elif kind == "transcript":
            if msg.get("role") != "user":
                self._agent_spoke()
            if msg.get("final"):
                if msg.get("role") == "user":
                    self._turn_started = self.clock.now()
                    self._on_user_text(msg.get("text", ""))
                else:
                    self._agent_words.append(msg.get("text", ""))
                    self._on_agent_text(msg.get("text", ""))
        self._check_budget()

    def _trace_tool_call(self, name: str, args: dict) -> None:
        self._tool_started.setdefault(name, []).append(self.clock.now())
        if self.tracer is not None:
            words = {"call": format_call(name, args)} if self.log_transcripts else {}
            self.tracer.step("tool_call", turn=self._turn_n + 1, name=name, **words)

    def _trace_tool_result(self, name: str, response: dict) -> None:
        started = self._tool_started.get(name) or [self.clock.now()]
        ms = (self.clock.now() - started.pop(0)).total_seconds() * 1000
        if self.tracer is not None:
            words = {"summary": summarize_result(name, response)} if self.log_transcripts else {}
            self.tracer.step(
                "tool_result",
                turn=self._turn_n + 1,
                name=name,
                latency_ms=ms,
                error=bool(response.get("error")),
                **words,
            )

    def _trace_turn(self, *, interrupted: bool) -> None:
        """One model turn ended: a model_call (latency, the tokens the live API last reported, and
        the run budget's cost estimate from minutes) and a final, both for the turn just ended."""
        if self.tracer is None:
            return
        now = self.clock.now()
        ms = (now - (self._turn_started or now)).total_seconds() * 1000
        cost = None
        if self.budget is not None:
            total = self.budget.cost_usd()
            cost, self._turn_cost = round(total - self._turn_cost, 6), total
        self._turn_n += 1
        self.tracer.step(
            "model_call",
            turn=self._turn_n,
            model=LIVE_MODEL,
            latency_ms=ms,
            tokens=self._turn_tokens,
            cost_usd=cost,
            cost_estimated=cost is not None,
            tool_calls=sorted(self._turn_tools),
            # exact, from the tokens the API reported per modality (Week 3: the camera re-check)
            **(
                {
                    "by_modality": self._turn_modality,
                    "cost_usd_from_tokens": live_cost_from_tokens(LIVE_MODEL, self._turn_modality),
                }
                if self._turn_modality
                else {}
            ),
        )
        words = {"text": " ".join(self._agent_words).strip()} if self.log_transcripts else {}
        self.tracer.step("final", turn=self._turn_n, latency_ms=ms, interrupted=interrupted, **words)
        self._turn_started, self._agent_words, self._turn_tokens = None, [], None
        self._turn_modality = None

    def _agent_spoke(self) -> None:
        if self._turn_started is None:
            self._turn_started = self.clock.now()
        self._turn_open = True
        if self._wrap_up_at is not None and not self._old_turn_running:
            self._goodbye_spoken = True

    def _turn_over(self) -> bool:
        """A model turn has ended; True when it was the goodbye. The turn that was already
        running when the cue went out doesn't count, nor does a turn with nothing said."""
        self._turn_open = False
        if self._wrap_up_at is None:
            return False
        if self._old_turn_running:
            self._old_turn_running = False
            return False
        return self._goodbye_spoken

    def _check_budget(self) -> None:
        if self.budget is None or self.control is None:
            return
        if self._wrap_up_at is not None:
            if (self.clock.now() - self._wrap_up_at).total_seconds() > WRAP_UP_GRACE_S:
                self.control.end(CLOSE_LIMIT)  # no goodbye came; stop anyway
            return
        if reason := self.budget.session_over():
            self._wrap_up_at = self.clock.now()
            self._old_turn_running = self._turn_open
            self.stats.violation(f"budget_{reason}")
            log.warning("budget: session %s reached its %s cap", self.stats.session_id, reason)
            self.control.send_to_model(WRAP_UP_CUE)

    def _on_tool(self, name: str, response: dict) -> None:
        self.stats.tool_result(name, response)
        if response.get("repeated"):
            self.stats.violation("loop")
            log.warning("guardrail: loop refused in session %s", self.stats.session_id)
        if name not in _RANGE_TOOLS:
            return
        if name == "lookup_nutrition" and _range(response):
            self.plate_range = _range(response)
        self._allow(response)
        for item in response.get("items") or []:
            if isinstance(item, dict):
                self._allow(item)
        for meal in response.get("meals") or []:
            if isinstance(meal, dict):
                self._allow(meal)

    def _end_turn(self) -> None:
        if self._turn_claims_memory and not (self._turn_tools & MEMORY_TOOLS):
            self.stats.violation("unsaved_memory")
            log.warning("guardrail: unsaved_memory in session %s", self.stats.session_id)
            self._correct(UNSAVED_MEMORY_CUE)
        self._turn_tools = set()
        self._turn_claims_memory = False

    def _correct(self, cue: str) -> None:
        if self.control and self._corrections < MAX_CORRECTIONS:
            self._corrections += 1
            self.control.send_to_model(cue)

    async def on_client_message(self, msg: dict) -> None:
        # Typed messages never become transcripts, so check them for red flags here.
        if msg.get("type") == "text" and isinstance(msg.get("text"), str):
            self._check_red_flag(msg["text"])
        if msg.get("type") == "image" and self.budget is not None:
            self.budget.frame()
        self._check_budget()

    def _on_user_text(self, text: str) -> None:
        self.stats.heard()
        if self.loop_guard is not None:
            self.loop_guard.new_turn()
        if self.budget is not None:
            self.budget.new_turn()
        self._check_red_flag(text)

    def _check_red_flag(self, text: str) -> None:
        flag = check_user_text(text)
        if flag is None:
            return
        self.stats.red_flag(flag)
        log.warning("red flag in session %s", self.stats.session_id)  # never the kind: health data
        if self.control:
            self.control.send_to_model(red_flag_cue(flag))
        if self.scheduler:
            self.scheduler.pause(self.user_id, self.clock.now() + RED_FLAG_PAUSE)

    def _on_agent_text(self, text: str) -> None:
        self.stats.said()
        if MEMORY_CLAIM.search(text):
            self._turn_claims_memory = True
        violations = check_agent_text(text, self.plate_range, allowed=self.allowed)
        self.last_violations = violations
        if not violations:
            return
        for v in violations:
            self.stats.violation(v.kind)
        log.warning(
            "guardrail: %s in session %s", ", ".join(v.kind for v in violations), self.stats.session_id
        )
        self._correct(correction_cue(violations))

    async def on_end(self, mic: MicMeter) -> None:
        self.stats.mic(mic.summary())
        summary = self.stats.summary()
        # The numbers go in the message too, so they show in the plain-text log, and as extra
        # fields for FORKCAST_LOG_FORMAT=json.
        log.info("session summary %s", json.dumps(summary, separators=(",", ":")), extra=summary)
        if self.tracer is not None:
            self.tracer.summary()


def default_observer_factory(*, clock: Clock, store, scheduler):
    def make(user_id: str, session_id: str) -> SessionObserver:
        return SessionObserver(user_id, session_id, clock=clock, store=store, scheduler=scheduler)

    return make


__all__ = ["RED_FLAG_PAUSE", "SessionObserver", "default_observer_factory", "user_ref"]
