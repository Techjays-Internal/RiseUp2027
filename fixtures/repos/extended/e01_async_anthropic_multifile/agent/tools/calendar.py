"""Calendar tool: mutates an in-memory event list."""

EVENTS: list[dict] = []


async def create_event(title: str, start: str) -> dict:
    """Append an event to the calendar and return it."""
    event = {"id": len(EVENTS) + 1, "title": title, "start": start}
    EVENTS.append(event)
    return event
