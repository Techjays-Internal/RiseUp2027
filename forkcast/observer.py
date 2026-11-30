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

from forkcast.clock import Clock
from forkcast.guardrails import check_agent_text, check_user_text, correction_cue, red_flag_cue
from forkcast.ids import user_ref
from forkcast.live import BridgeControl, BridgeObserver, MicMeter
from forkcast.telemetry import SessionStats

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
        elif kind == "tool_call":
            self.stats.tool_call(msg.get("name", ""))
            self._turn_tools.add(msg.get("name", ""))
        elif kind == "turn_complete":
            self._end_turn()
        elif kind == "tool":
            self._on_tool(msg.get("name", ""), msg.get("response") or {})
        elif kind == "transcript" and msg.get("final"):
            if msg.get("role") == "user":
                self._on_user_text(msg.get("text", ""))
            else:
                self._on_agent_text(msg.get("text", ""))

    def _on_tool(self, name: str, response: dict) -> None:
        self.stats.tool_result(name, response)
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

    def _on_user_text(self, text: str) -> None:
        self.stats.heard()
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


def default_observer_factory(*, clock: Clock, store, scheduler):
    def make(user_id: str, session_id: str) -> SessionObserver:
        return SessionObserver(user_id, session_id, clock=clock, store=store, scheduler=scheduler)

    return make


__all__ = ["RED_FLAG_PAUSE", "SessionObserver", "default_observer_factory", "user_ref"]
