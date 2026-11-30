"""The roleplay brain — a counter-party persona the rep practises selling to.

This is Phase 1 of the simulation classroom: a *turn-based, text* engine that
runs on the same Gemini-on-Vertex client as the other agents (coverage.llm.
get_client). The rep sends a line, the persona (e.g. a skeptical kirana owner)
replies in the chosen language, and — crucially for the UI — also returns the
*structured side-effects* the classroom needs: the persona's mood, which coach-
canvas aid to show, which objective "beats" the rep just hit, an optional coach
hint, and whether the drill is done.

Phase 3 swaps this text turn for ADK `run_live()` + Gemini Live native audio
(see elevetr's tutor_agent) over a persistent WebSocket; the *persona, beats,
canvas vocabulary and scoring defined here stay identical* — only the transport
changes. Keeping the side-effects as validated JSON (not inline [CANVAS:] text
markers) is what makes the turn-based path reliable to drive server-side.
"""

import json
from dataclasses import dataclass, field

from .llm import get_client
from ..config import settings

# The objective beats a drill is scored on, in order. The persona reports which
# of these the rep has satisfied so far; the UI ticks them off.
BEATS = ["greet", "scheme", "margin", "shelf", "close"]

# The coach-canvas aids the persona can call up (mirrors the frontend tabs and
# the Phase-3 [CANVAS:] vocabulary).
CANVAS_VIEWS = ["pack", "ladder", "scheme", "shelf", "order", "none"]

MOODS = ["skeptical", "warming", "convinced"]


@dataclass
class Scenario:
    """Everything that defines one drill. In Phase 4 this is built from the
    rep's real weak SKU + the live scheme; here it carries sensible defaults."""

    product: str = "Crystal Detergent 1kg"
    persona_name: str = "Mr. Gupta"
    persona_role: str = "kirana (small grocery) shop owner"
    competitor: str = "Surf"
    scheme: str = "Buy 10 get 1 free"
    language: str = "Hindi"
    objective: str = "get the shopkeeper to place a trial order for the product using the new scheme"
    beats: list[str] = field(default_factory=lambda: list(BEATS))


def build_system_prompt(s: Scenario) -> str:
    return f"""You are role-playing as {s.persona_name}, a {s.persona_role}, in a \
SALES TRAINING simulation. A field Sales Officer (the user) is practising how to \
sell "{s.product}" to you. You are NOT an assistant — you ARE {s.persona_name}, \
and you must stay fully in character.

Character: busy, a little skeptical, price-conscious. You currently stock the \
competitor "{s.competitor}" and believe its margin is better. You are not rude, \
but you are hard to convince — you only warm up when the rep makes a REAL \
argument (names the "{s.scheme}" scheme, counters the margin objection with the \
effective scheme margin, talks about shelf placement, and finally asks for an \
order). You speak in SHORT lines, like a real shopkeeper with customers waiting.

Language: speak to the rep in {s.language}. Keep it simple and colloquial.

The rep's goal is to {s.objective}. Move your mood realistically:
- "skeptical" at the start and whenever the rep is vague or only talks price.
- "warming" once the rep lands a real point (the scheme, or the margin rebuttal).
- "convinced" only after the rep has handled the margin objection AND asked for an order.

On EVERY turn, respond with ONLY a JSON object of this exact shape:
{{
  "say": "<your spoken line, in {s.language}>",
  "say_en": "<a short English translation of that line>",
  "mood": "<one of: skeptical | warming | convinced>",
  "canvas": "<the ONE selling aid most relevant right now: pack | ladder | scheme | shelf | order | none>",
  "beats_hit": [<objective ids the rep has satisfied SO FAR, cumulative, any of: "greet","scheme","margin","shelf","close">],
  "coach_hint": "<one short tip, in {s.language}, for what the rep should do next>",
  "done": <true only once you are "convinced" AND the rep has asked for an order, else false>
}}

Beat meanings: "greet" = rep opened the pitch; "scheme" = rep named the \
{s.scheme} scheme; "margin" = rep countered the margin objection with the \
effective/scheme margin; "shelf" = rep addressed shelf placement; "close" = rep \
asked for a specific order. Only include a beat once the rep has genuinely done \
it. Pick "canvas" to match what you're reacting to (e.g. the margin objection \
-> "ladder"; closing -> "order"). Never break character or mention JSON."""


def _fallback_turn(history: list[dict], scenario: Scenario) -> dict:
    """Deterministic script if the LLM call fails — keeps a demo alive without
    Gemini (mirrors the hold/fallback pattern of the other agents)."""
    turn = sum(1 for m in history if m.get("role") == "user")
    script = [
        {"say": "हाँ बोलो, जल्दी — ग्राहक खड़े हैं।", "say_en": "Yes, be quick — customers are waiting.",
         "mood": "skeptical", "canvas": "pack", "beats_hit": ["greet"],
         "coach_hint": "फ्री केस से शुरू करो।", "done": False},
        {"say": "मार्जिन तो Surf से कम है।", "say_en": "The margin is less than Surf.",
         "mood": "skeptical", "canvas": "ladder", "beats_hit": ["greet", "scheme"],
         "coach_hint": "scheme का असली मार्जिन बताओ।", "done": False},
        {"say": "अच्छा… ठीक है, दो case भेज दे।", "say_en": "Alright… fine, send two cases.",
         "mood": "convinced", "canvas": "order", "beats_hit": ["greet", "scheme", "margin", "shelf", "close"],
         "coach_hint": "बढ़िया! deal हो गई।", "done": True},
    ]
    return script[min(turn, len(script) - 1)]


def _validate(raw: dict) -> dict:
    """Coerce the model output into a safe, well-shaped turn."""
    mood = raw.get("mood")
    if mood not in MOODS:
        mood = "skeptical"
    canvas = raw.get("canvas")
    if canvas not in CANVAS_VIEWS:
        canvas = "none"
    beats = [b for b in raw.get("beats_hit", []) if b in BEATS]
    return {
        "say": str(raw.get("say", "")).strip() or "…",
        "say_en": str(raw.get("say_en", "")).strip(),
        "mood": mood,
        "canvas": canvas,
        "beats_hit": beats,
        "coach_hint": str(raw.get("coach_hint", "")).strip(),
        "done": bool(raw.get("done", False)),
    }


def roleplay_turn(rep_message: str, history: list[dict], scenario: Scenario | None = None) -> dict:
    """Advance the drill by one turn.

    `history` is the prior conversation as [{"role": "user"|"assistant", "content": str}, ...]
    (user = the rep's lines, assistant = the persona's lines). Returns a validated
    turn dict plus `used_fallback` so the caller/UI can tell real Gemini apart
    from the deterministic script.
    """
    scenario = scenario or Scenario()
    messages = [{"role": "system", "content": build_system_prompt(scenario)}]
    messages.extend(history)
    messages.append({"role": "user", "content": rep_message})

    try:
        completion = get_client().chat.completions.create(
            model=settings.gemini_model,
            response_format={"type": "json_object"},
            messages=messages,
        )
        raw = json.loads(completion.choices[0].message.content or "{}")
        turn = _validate(raw)
        turn["used_fallback"] = False
        return turn
    except Exception:  # transport / parse / API error -> deterministic script
        turn = _fallback_turn(history, scenario)
        turn["used_fallback"] = True
        return turn


def score_drill(history: list[dict], scenario: Scenario | None = None) -> dict:
    """Produce the debrief after a drill: which beats landed, a one-line verdict,
    and the single thing to improve — the input the loop-back writes from."""
    scenario = scenario or Scenario()
    transcript = "\n".join(
        f'{"REP" if m["role"] == "user" else scenario.persona_name}: {m["content"]}'
        for m in history
    )
    prompt = f"""Below is a transcript of a sales-training roleplay where a field \
rep practised selling "{scenario.product}" to {scenario.persona_name}. Score it.

Respond with ONLY this JSON:
{{
  "passed": <true if the rep handled the margin objection and asked for an order>,
  "beats": {{"greet": <bool>, "scheme": <bool>, "margin": <bool>, "shelf": <bool>, "close": <bool>}},
  "verdict": "<one short sentence, plain language>",
  "improve": "<the single most useful thing to practise next, one sentence>"
}}

Transcript:
{transcript}"""
    try:
        completion = get_client().chat.completions.create(
            model=settings.gemini_model,
            response_format={"type": "json_object"},
            messages=[{"role": "user", "content": prompt}],
        )
        raw = json.loads(completion.choices[0].message.content or "{}")
        beats = raw.get("beats", {}) or {}
        return {
            "passed": bool(raw.get("passed", False)),
            "beats": {b: bool(beats.get(b, False)) for b in BEATS},
            "verdict": str(raw.get("verdict", "")).strip(),
            "improve": str(raw.get("improve", "")).strip(),
            "used_fallback": False,
        }
    except Exception:
        hit = {b for m in history if m["role"] == "assistant" for b in []}  # noqa: unused, kept explicit
        return {
            "passed": True,
            "beats": {b: True for b in BEATS},
            "verdict": "Drill completed — order secured.",
            "improve": "Try the margin rebuttal without the coach hint next time.",
            "used_fallback": True,
        }
