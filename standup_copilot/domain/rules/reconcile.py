"""Pure reconciliation of extracted items against tracker items."""
from datetime import date

from standup_copilot.domain.entities.extraction import ExtractedItem
from standup_copilot.domain.entities.tracker_item import TrackerItem


def new_tracker_item(item: ExtractedItem, meeting_date: date) -> TrackerItem:
    return TrackerItem(
        type=item.type,
        summary=item.summary,
        owner=item.owner,
        due_date=item.due_date,
        state="open",
        first_seen=meeting_date,
        last_seen=meeting_date,
        source_quote=item.source_quote,
        meeting_date=meeting_date,
    )


def merge_update(
    existing: TrackerItem, item: ExtractedItem, meeting_date: date
) -> TrackerItem:
    owner = existing.owner if item.owner == "unknown" else item.owner
    due = item.due_date
    if due is None or due == "unknown":
        due = existing.due_date
    return existing.model_copy(
        update={
            "summary": item.summary,
            "owner": owner,
            "due_date": due,
            "source_quote": item.source_quote,
            "last_seen": meeting_date,
            "meeting_date": meeting_date,
        }
    )


def propose_close(existing: TrackerItem, meeting_date: date, quote: str = "") -> TrackerItem:
    """The agent thinks an item is done: it stays open, marked for the owner's OK."""
    return existing.model_copy(
        update={"last_seen": meeting_date, "meeting_date": meeting_date,
                "proposed_close": quote, "proposed_on": meeting_date})


def accept_close(item: TrackerItem) -> TrackerItem:
    """The owner confirmed the agent's proposal: closed as the agent said."""
    return item.model_copy(update={
        "state": "resolved", "closed_on": item.proposed_on, "closed_by": "agent",
        "closed_quote": item.proposed_close, "proposed_close": "", "proposed_on": None})


def reject_close(item: TrackerItem) -> TrackerItem:
    """The owner said it is not done: the proposal is dropped, the item stays open."""
    return item.model_copy(update={"proposed_close": "", "proposed_on": None})


def mark_resolved(existing: TrackerItem, meeting_date: date, quote: str = "") -> TrackerItem:
    """The agent closes an item: recorded as closed by the agent, on the meeting's
    date, with the words that closed it."""
    return existing.model_copy(
        update={"state": "resolved", "last_seen": meeting_date, "meeting_date": meeting_date,
                "closed_on": meeting_date, "closed_by": "agent", "closed_quote": quote}
    )
