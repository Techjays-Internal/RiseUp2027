"""Per-call state. Owned by the harness; the model can only change it through tools."""
from __future__ import annotations

import time
import uuid
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class PendingAction:
    action_id: str
    tool: str
    args: dict
    prompt: str


@dataclass
class CallSession:
    caller_number: str | None
    channel: str = "text"                  # text, cli, demo, eval, browser, twilio
    call_id: str = field(default_factory=lambda: time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6])
    started_at: float = field(default_factory=time.time)

    # Who is calling, as far as caller ID tells us (a hint, not proof).
    caller_profile: dict = field(default_factory=dict)
    language: str | None = None            # language the agent is currently speaking
    caller_language: str | None = None     # language of the caller's latest words (by script)

    caller_turns: int = 0                  # caller utterances and keypad entries so far
    caller_digits: list = field(default_factory=list)   # digit runs the caller said or typed
    last_caller_source: str | None = None  # "speech", "text" or "keypad"
    off_topic_count: int = 0               # questions refused as out of scope
    unsupported_streak: int = 0            # consecutive caller turns in an unsupported script

    # Where the caller's problem is: set by the domain's tools from caller ID, a place the
    # caller named, or the verified account. Locating someone is not verifying them.
    location: str | None = None

    # Identity, decided in code by the domain's verify tool.
    verified: bool = False
    account_id: str | None = None
    verify_failures: int = 0

    # Guardrail state.
    pending: PendingAction | None = None
    tool_calls: int = 0
    call_signatures: Counter = field(default_factory=Counter)
    tokens_in: int = 0
    tokens_out: int = 0
    budget_exceeded: str | None = None

    # Outcome.
    executed_writes: list = field(default_factory=list)
    cancelled_writes: list = field(default_factory=list)
    transferred: str | None = None          # transfer reason, if transferred
    disposition: dict | None = None
    ended: bool = False

    def elapsed(self) -> float:
        return time.time() - self.started_at
