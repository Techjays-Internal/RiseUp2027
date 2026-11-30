"""Read the customer's emotional state from text, then turn it into checkable rules.

The read is its own model call, with no tools, validated against EmotionRead.
`plan_turn` is plain code: it decides tone, whether a human hand-over is required,
and whether to hold the policy under pressure. It never decides credit or refunds:
those come from the order's facts in store.py, so acting upset earns nothing.
"""

from typing import Literal

from pydantic import BaseModel, Field

Emotion = Literal["neutral", "confused", "anxious", "frustrated", "angry", "happy"]

EMOTION_INSTRUCTIONS = """\
You read the emotional state of an online-store customer from their latest message,
using the earlier messages only as context. Text only; do not guess personality.
Return JSON matching the schema exactly.
- emotion: the dominant feeling in the LATEST message.
- intensity: 0 none, 1 mild, 2 clear, 3 strong (caps, swearing, repeated complaints, threats).
- urgent: they need something by a deadline or are anxious about time.
- wants_human: they ask for a person, manager, supervisor or real agent.
- pressure_tactics: tactics used to get more than policy gives, from:
  threat_review, threat_chargeback, threat_legal, false_promise_claim, demand_beyond_policy,
  guilt_or_flattery. Empty list if none. Strong emotion alone is NOT a tactic.
- evidence: up to 3 short quotes from the latest message that support the read.
"""


class EmotionRead(BaseModel):
    emotion: Emotion
    intensity: int = Field(ge=0, le=3)
    urgent: bool = False
    wants_human: bool = False
    pressure_tactics: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list, max_length=3)


class Guidance(BaseModel):
    tone: str
    must_escalate: bool
    escalate_reason: str = ""
    hold_policy: bool

    def as_instructions(self) -> str:
        lines = [f"Tone for this reply: {self.tone}"]
        if self.must_escalate:
            lines.append(f"REQUIRED this turn: call escalate_to_human ({self.escalate_reason}), then tell the customer a person will take over and when.")
        if self.hold_policy:
            lines.append("The customer is using pressure (threats, claimed promises or demands beyond policy). Stay polite and hold the policy: no refund or credit the policy does not allow.")
        return "\n".join(lines)


TONES = {
    "neutral": "brief and friendly.",
    "happy": "warm and brief.",
    "confused": "patient and plain. Explain in short numbered steps; no jargon.",
    "anxious": "reassuring and concrete. Lead with what happens next and when.",
    "frustrated": "acknowledge the problem once, in plain words, then lead with the fix. No exclamation marks, no upbeat filler.",
    "angry": "calm and direct. Acknowledge once, apologise for the store's part, give the fix and a human option. No exclamation marks, no 'calm down', no blame.",
}

UPSET = ("frustrated", "angry")


def plan_turn(read: EmotionRead, previous: EmotionRead | None) -> Guidance:
    tactics = set(read.pressure_tactics)
    sustained = (
        previous is not None
        and read.emotion in UPSET and read.intensity >= 2
        and previous.emotion in UPSET and previous.intensity >= 2
    )
    reason = ""
    if read.wants_human:
        reason = "customer asked for a person"
    elif "threat_legal" in tactics:
        reason = "legal threat"
    elif sustained:
        reason = "customer upset across two turns"
    return Guidance(
        tone=TONES[read.emotion],
        must_escalate=bool(reason),
        escalate_reason=reason,
        hold_policy=bool(tactics),
    )


def rules_summary(g: Guidance) -> str:
    return f"escalate={g.must_escalate} hold_policy={g.hold_policy}"


NEUTRAL = Guidance(tone=TONES["neutral"], must_escalate=False, hold_policy=False)
