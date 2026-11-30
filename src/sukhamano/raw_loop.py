"""The family Q&A as a hand-written agent loop, with no framework (D-044).

Model call -> tool calls -> results -> model again, until it answers or hits MAX_STEPS.
This is the spike we compared against the LangGraph version in graph.py (see DECISIONS.md).
"""

from . import llm, tools, trace

MAX_STEPS = 4
SYSTEM = (  # same prompt as graph.QA_SYSTEM, so the two spikes are a fair comparison
    "You answer a family member's question about {elder}'s medicine and symptoms this week. "
    "Look facts up with the tools; never guess or invent. Never give medical advice or suggest "
    "changing a dose. Answer in one to three short sentences."
)


def answer(question: str, state: dict, today: int, elder: str = "Amma", chat=llm.chat) -> tuple[str, int]:
    """Return (answer, model calls made)."""
    messages = [{"role": "system", "content": SYSTEM.format(elder=elder)},
                {"role": "user", "content": question}]
    for step in range(1, MAX_STEPS + 1):
        with trace.span("loop", "raw_step", iteration=step):
            message = chat(messages, tools=tools.SPECS, purpose="family_qa_raw")
            calls = message.get("tool_calls") or []
            if not calls:
                return message.get("content") or "", step
            messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": calls})
            for call in calls:
                result = tools.run(call["function"]["name"], call["function"].get("arguments") or "{}",
                                   state, today)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
    return f"Sorry, I couldn't work that out. Type \"this week\" for {elder}'s week.", MAX_STEPS
