"""The standing question the research agent answers to prepare a pre-standup brief."""
from datetime import date

from standup_copilot.domain.entities.brief import MAX_FLAGS


def brief_question(meeting_slug: str, today: date) -> str:
    return (
        f"Prepare the pre-standup brief for the '{meeting_slug}' meeting series as of "
        f"{today.isoformat()}. Only use meetings of that series dated on or before "
        f"{today.isoformat()} (list_meetings with slug='{meeting_slug}').\n"
        "Look for these patterns across meetings, and flag only real ones:\n"
        "- slipped_date: a deliverable whose target date changed between meetings. "
        "Cite the meeting with the original date and the one with the new date; say why "
        "it moved if the meetings say.\n"
        "- reversed_decision: something the team decided that a later meeting contradicts "
        "or reopens. Cite the decision and the contradiction.\n"
        "- unowned_work: a task that came up in two or more meetings but nobody took it.\n"
        "- repeat_promise: someone said they would do the same thing in two or more "
        "meetings without reporting it done.\n"
        f"Return at most {MAX_FLAGS} flags, most important first, each with its kind and "
        "citations from at least two different meetings. Put things worth asking at the "
        "standup in open_questions. If nothing qualifies, set no_record to true."
    )
