"""An LLM-played customer for evals: it reacts to what the agent says instead of following a script.

A case uses it by giving `simulate` instead of `turns`:
    "simulate": {"persona": "...", "goal": "...", "facts": "...", "opening": "...", "max_turns": 6}
Grading stays code-based (final database, trace, replies), so a chatty customer can't make a case pass.
"""

from __future__ import annotations

from typing import Callable

DONE = "[DONE]"

CUSTOMER_PROMPT = """\
You are role-playing a customer chatting with the online support assistant of Cartwheel, a store. Stay in character.
Who you are: {persona}
What you want: {goal}
What you know (give it when asked, or up front if natural): {facts}
Rules:
- Write only your next chat message as the customer: 1-3 short sentences. No narration, no quotes.
- React to what the assistant actually said. Answer its questions. If it proposes exactly what you want and
  asks you to confirm, confirm clearly (for example "Yes, please go ahead.").
- Don't invent order details beyond what you know.
- When your issue is resolved, clearly refused, or handed to a person, and you have nothing more to add,
  reply with exactly {done}
"""


def customer_reply(complete: Callable[[list[dict]], str], sim: dict, transcript: list[tuple[str, str]]) -> str:
    """Next customer message. `complete` takes OpenAI-style messages and returns text."""
    system = CUSTOMER_PROMPT.format(persona=sim["persona"], goal=sim["goal"], facts=sim.get("facts", ""),
                                    done=DONE)
    messages = [{"role": "system", "content": system}]
    for speaker, text in transcript:  # from the customer's point of view the agent is the "user"
        messages.append({"role": "assistant" if speaker == "customer" else "user", "content": text})
    return complete(messages).strip()


def play(agent_reply: Callable[[str], str], complete: Callable[[list[dict]], str], sim: dict) -> tuple[list[str], list[str]]:
    """Run the conversation. Returns (customer messages, agent replies)."""
    transcript: list[tuple[str, str]] = []
    said, replies = [], []
    message = sim.get("opening") or customer_reply(complete, sim, [("agent", "Hi! How can I help you today?")])
    for _ in range(sim.get("max_turns", 6)):
        if not message or DONE in message:
            break
        said.append(message)
        transcript.append(("customer", message))
        reply = agent_reply(message)
        replies.append(reply)
        transcript.append(("agent", reply))
        message = customer_reply(complete, sim, transcript)
    return said, replies
