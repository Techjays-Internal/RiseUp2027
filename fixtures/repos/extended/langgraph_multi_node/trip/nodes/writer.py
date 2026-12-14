"""Writer node: Claude turns the research into a day-by-day itinerary."""

import os

from langchain_anthropic import ChatAnthropic


def write_itinerary(state: dict) -> dict:
    llm = ChatAnthropic(model=os.environ.get("TRIP_WRITER_MODEL", "claude-sonnet"), temperature=0.3)
    notes = "\n".join(str(m) for m in state["messages"])
    reply = llm.invoke([("system", "Write a short day-by-day itinerary."), ("user", notes)])
    return {"itinerary": reply.content}
