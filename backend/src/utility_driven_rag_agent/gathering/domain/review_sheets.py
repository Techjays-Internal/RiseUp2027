"""The sheet a person reviews cases on, and the marks read back from it.

A case says which earlier mail matters for a trigger. A model wrote the
cases, so a person has to confirm each one before its result means
much. The sheet shows a case in full: the trigger, the goal, what a good
brief must do, and every mail the case names with the line that matters.
The reviewer ticks one of two boxes per case.

Writing the sheet again keeps the boxes already ticked.
"""

from collections.abc import Callable, Mapping, Sequence
import re

import pydantic

from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail

ACCEPTED = "accepted"
REJECTED = "rejected"
OPEN = "open"
# Both boxes ticked: the reviewer has to say which.
UNCLEAR = "unclear"

# A message longer than this is cut in the sheet.
SHEET_CHARS = 2200

_HEADING = re.compile(r"^## (\S+)\s*$")
_ACCEPT = re.compile(r"^- \[(.)\] accept\s*$")
_REJECT = re.compile(r"^- \[(.)\] reject, because:(.*)$")


class Mark(pydantic.BaseModel, frozen=True):
    """What the reviewer ticked for one case."""

    status: str = OPEN
    reason: str = ""


def read_marks(sheet: str) -> dict[str, Mark]:
    """Reads the ticked boxes of a sheet, by case id."""
    accepts: dict[str, bool] = {}
    rejects: dict[str, bool] = {}
    reasons: dict[str, str] = {}
    current = ""
    for line in sheet.splitlines():
        heading = _HEADING.match(line)
        if heading:
            current = heading.group(1)
            accepts[current] = rejects[current] = False
            reasons[current] = ""
            continue
        if not current:
            continue
        accept = _ACCEPT.match(line)
        reject = _REJECT.match(line)
        if accept:
            accepts[current] = accept.group(1).strip() != ""
        elif reject:
            rejects[current] = reject.group(1).strip() != ""
            reasons[current] = reject.group(2).strip()
    marks: dict[str, Mark] = {}
    for case_id, accepted in accepts.items():
        rejected = rejects[case_id]
        if accepted and rejected:
            marks[case_id] = Mark(status=UNCLEAR, reason=reasons[case_id])
        elif accepted:
            marks[case_id] = Mark(status=ACCEPTED)
        elif rejected:
            marks[case_id] = Mark(status=REJECTED, reason=reasons[case_id])
        else:
            marks[case_id] = Mark()
    return marks


def counts(
    marks: Mapping[str, Mark], case_ids: Sequence[str]
) -> dict[str, int]:
    """How many of these cases have each status. Unlisted ones are open."""
    found: dict[str, int] = {ACCEPTED: 0, REJECTED: 0, UNCLEAR: 0, OPEN: 0}
    for case_id in case_ids:
        found[marks.get(case_id, Mark()).status] += 1
    return found


def expectations(case: grading.Case) -> list[str]:
    """What a good brief must do for this case, in plain words.

    These are the checks of `domain/grading.py`, one line each.
    """
    lines: list[str] = []
    for group in case.critical_groups:
        ids = ", ".join(f"`{one}`" for one in group)
        lines.append(
            f"Cite {'one of ' if len(group) > 1 else ''}{ids} as evidence."
        )
    for one in case.superseded_ids:
        lines.append(f"Show `{one}` as superseded, never as current.")
    for one in case.noise_ids:
        lines.append(f"Not cite `{one}` as evidence.")
    if case.expect_gap:
        lines.append("Name a gap: something it needed and could not find.")
    if case.expect_conflict:
        lines.append("Name a conflict between what the mails say.")
    if case.expect_no_gathering:
        lines.append("Look nothing up and give no evidence: none is needed.")
    return lines


def _block(message: mail.Message) -> str:
    body = message.body.strip()
    note = ""
    if not body:
        body = message.quoted.strip()
        note = " (no text of its own, this is the text it forwards)"
    if len(body) > SHEET_CHARS:
        body = body[:SHEET_CHARS] + "\n[... cut here, the message goes on]"
    shown = "    " + body.replace("\n", "\n    ")
    return (
        f"`{message.id}`, {message.sent_at[:10]}, from {message.sender}, "
        f'subject "{message.subject}"{note}\n\n{shown}\n'
    )


def _named(
    title: str,
    ids: Sequence[str],
    case: grading.Case,
    find: Callable[[str], mail.Message | None],
) -> list[str]:
    parts: list[str] = []
    for message_id in ids:
        parts.append(f"**{title}**\n")
        message = find(message_id)
        if message is None:
            parts.append(f"`{message_id}` is NOT IN THE MAILBOX.\n")
            continue
        parts.append(_block(message))
        quote = case.quotes.get(message_id)
        if quote:
            parts.append(f'The line that matters: "{quote}"\n')
    return parts


def render(
    title: str,
    intro: Sequence[str],
    cases: Sequence[grading.Case],
    find: Callable[[str], mail.Message | None],
    marks: Mapping[str, Mark],
) -> str:
    """Writes the sheet: one section per case, its mail in full.

    Args:
        title: The sheet's heading.
        intro: Paragraphs that say what the reviewer is asked to do.
        cases: The cases, in the order to show them.
        find: Looks up a mail by id.
        marks: Boxes already ticked, by case id. They are kept.
    """
    parts = [f"# {title}\n", *(f"{one}\n" for one in intro)]
    for case in cases:
        mark = marks.get(case.case_id, Mark())
        accepted = mark.status in (ACCEPTED, UNCLEAR)
        rejected = mark.status in (REJECTED, UNCLEAR)
        reason = f" {mark.reason}" if mark.reason else ""
        parts.append(f"\n## {case.case_id}\n")
        parts.append(
            f"- [{'x' if accepted else ' '}] accept\n"
            f"- [{'x' if rejected else ' '}] reject, because:{reason}\n"
        )
        parts.append(f"**Why it is a case.** {case.notes}\n")
        parts.append(f"**The goal the agent is given.** {case.goal}\n")
        parts.append(
            f"**Only mail sent before {case.as_of} counts.** "
            f"Written by: {case.verified_by}.\n"
        )
        parts.append("**A good brief must**\n")
        parts.append(
            "\n".join(f"- {line}" for line in expectations(case)) + "\n"
        )
        parts += _named("The trigger", [case.trigger_id], case, find)
        for number, group in enumerate(case.critical_groups, start=1):
            name = "Earlier mail that must be known"
            if len(case.critical_groups) > 1:
                name += f", group {number}"
            if len(group) > 1:
                name += " (any one of these counts)"
            parts += _named(name, group, case, find)
        parts += _named(
            "Mail that was replaced later", case.superseded_ids, case, find
        )
        parts += _named(
            "Mail that looks related and is not", case.noise_ids, case, find
        )
    return "\n".join(parts)
