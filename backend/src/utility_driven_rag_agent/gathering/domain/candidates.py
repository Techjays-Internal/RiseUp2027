"""Candidates: what a lookup returns, and the plain facts scoring reads.

There is no claim store, so a candidate is a raw message. Nothing here
judges a message. These are cheap facts about it (does it hold a cue word,
which figures does it mention, who was it sent to), read from its full
text. `scoring` turns them into numbers.

Every pattern and threshold in this file was written before the first real
run and is frozen with the scoring config. See DECISIONS.md.
"""

from collections.abc import Sequence
import enum
import re

import pydantic

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import needs

# How much of a message the brief writer is shown, as in the baseline's
# `get_thread`. Reading cost is counted on the same text.
VIEW_CHARS = 700

_SPACE = re.compile(r"\s+")
_FIGURE = re.compile(r"\$?\d[\d,]*\.?\d*")
_FIGURE_MIN_DIGITS = 5
# A text this short ("Yes.", "Thanks") sits inside many mails by chance.
_DUPLICATE_MIN_CHARS = 20
_DUPLICATE_QUOTED_PREFIX = 200

# Cue words per need kind, searched in lower-cased raw text.
_CUES: dict[needs.NeedKind, re.Pattern[str]] = {
    needs.NeedKind.COMMITMENTS: re.compile(
        r"\b(i|we)\s*(will|'ll|shall|can)\b|\bwill do\b|\bagree[ds]?\b"
        r"|\bpromise[ds]?\b|\bcommit(ted|ment|s)?\b|\bconfirm(ed|s)?\b"
        r"|\bguarantee[ds]?\b|\bas (agreed|discussed|promised)\b|\bper our\b"
    ),
    needs.NeedKind.REQUESTS: re.compile(
        r"\?|\bplease\b|\b(can|could|will|would) you\b"
        r"|\bneed(s|ed)? (to|you|it|the)\b|\blet me know\b|\bdeadline\b"
        r"|\bdue\b|\basap\b|\bno later than\b"
        r"|\bby (monday|tuesday|wednesday|thursday|friday|tomorrow|eod|noon"
        r"|end of)\b"
    ),
    needs.NeedKind.STATE: re.compile(
        r"\$\s?\d|\b\d[\d,]{3,}\b|\b\d{1,2}/\d{1,2}(/\d{2,4})?\b"
        r"|\b(changed|moved|updated|revised|instead|no longer|do not|don't"
        r"|effective|status|balance|term|contract)\b"
    ),
}


class Route(enum.StrEnum):
    """How a lookup finds candidates."""

    TRIGGER = "trigger"
    GOAL = "goal"
    NEED = "need"
    THREAD = "thread"
    FIGURES = "figures"


class Cue(enum.StrEnum):
    """Where a need's cue words occur in a message."""

    NEW = "new"
    QUOTED = "quoted"
    NONE = "none"


class LookupRequest(pydantic.BaseModel, frozen=True):
    """One lookup. Which fields are used depends on the route.

    Text routes (trigger, goal, need) use `query`. The thread route uses
    `thread_id`. The figures route uses `figures`. `source_id` is the
    message the lookup follows: the trigger, or an item just taken.
    """

    route: Route
    limit: int
    query: str = ""
    need: needs.NeedKind | None = None
    thread_id: str = ""
    figures: list[str] = pydantic.Field(default_factory=list[str])
    source_id: str = ""

    def key(self) -> str:
        """Two lookups with the same key would return the same messages."""
        if self.route is Route.THREAD:
            return f"thread:{self.thread_id}"
        if self.route is Route.FIGURES:
            return f"figures:{','.join(sorted(self.figures))}"
        return f"text:{' '.join(sorted(set(mail.words(self.query))))}"


class LookupContext(pydantic.BaseModel, frozen=True):
    """What stays the same for every lookup of one run."""

    as_of: str | None
    owner: str
    trigger_id: str | None
    # The trigger's subject and new text, or the trigger itself if it is
    # free text. With the goal, the query for a need that has none.
    trigger_text: str
    goal: str | None
    # Everyone on the trigger except the owner.
    people: list[str]
    need_queries: dict[needs.NeedKind, list[str]]
    # A figure that more earlier messages than this share links nothing.
    figure_max_messages: int


class Hit(pydantic.BaseModel, frozen=True):
    """One message a lookup returned, with the facts scoring reads.

    `share` says, per need, how much of that need's best query the message
    matches, from 0 to 1, with rare words counting more.
    """

    id: str
    thread_id: str
    sent_at: str
    sender: str
    subject: str
    view: str
    share: dict[needs.NeedKind, float]
    cue: dict[needs.NeedKind, Cue]
    shares_person: bool
    owner_involved: bool
    recipients: int
    new_chars: int
    figures: list[str]


class Found(pydantic.BaseModel, frozen=True):
    """What one lookup returned."""

    request: LookupRequest
    hits: list[Hit]
    latency_seconds: float


def _flat(text: str) -> str:
    return _SPACE.sub(" ", text).strip()


def view(message: mail.Message) -> str:
    """What the writer is shown: the new text, then quoted text if room."""
    text = _flat(message.body)
    if len(text) < VIEW_CHARS and message.quoted:
        text = f"{text} [quoted] {_flat(message.quoted)}"
    return text[:VIEW_CHARS]


def cue(kind: needs.NeedKind, message: mail.Message) -> Cue:
    """Where the cue words of a need kind occur in a message.

    Only commitments, requests and state have cue words. The subject is
    not searched.
    """
    pattern = _CUES[kind]
    if pattern.search(message.body.lower()):
        return Cue.NEW
    if pattern.search(message.quoted.lower()):
        return Cue.QUOTED
    return Cue.NONE


def figures(text: str) -> list[str]:
    """The figures in a text, each in one spelling, sorted.

    "$22,000.00", "22,000" and "22000" all become "22000". Only numbers of
    five digits or more count: shorter ones are shared by too many mails.
    Other decimals are kept as written.
    """
    found: set[str] = set()
    for raw in _FIGURE.findall(text):
        value = raw.replace(",", "").replace("$", "").rstrip(".")
        if value.endswith(".00"):
            value = value[:-3]
        if len(value.replace(".", "")) >= _FIGURE_MIN_DIGITS:
            found.add(value)
    return sorted(found)


def figures_of(message: mail.Message) -> list[str]:
    """The figures of a message: subject, new text and quoted text."""
    return figures(f"{message.subject} {message.body} {message.quoted}")


def people(trigger: mail.Message | None, owner: str) -> list[str]:
    """Everyone on the trigger except the owner. Empty for free text."""
    if trigger is None:
        return []
    everyone = {trigger.sender, *trigger.to, *trigger.cc}
    return sorted(everyone - {owner})


def is_duplicate(message: mail.Message, taken: Sequence[mail.Message]) -> bool:
    """True when a taken item already holds this message's new text.

    A reply quotes what it answers, so the original adds nothing once the
    reply is taken. A message with no new text is compared by the start of
    what it quotes.
    """
    body = _flat(message.body).lower()
    for item in taken:
        text = _flat(f"{item.body} {item.quoted}").lower()
        if len(body) >= _DUPLICATE_MIN_CHARS and body in text:
            return True
        if not body:
            quoted = _flat(message.quoted).lower()
            if quoted[:_DUPLICATE_QUOTED_PREFIX] in text:
                return True
    return False


def describe(
    message: mail.Message,
    *,
    owner: str,
    people: Sequence[str],
    share: dict[needs.NeedKind, float],
) -> Hit:
    """Builds the hit for a message from its full text.

    Args:
        message: The message a lookup found.
        owner: The mailbox owner's address.
        people: Everyone on the trigger except the owner.
        share: Per need, how much of its best query the message matches.
    """
    on_it = {message.sender, *message.to, *message.cc}
    return Hit(
        id=message.id,
        thread_id=message.thread_id,
        sent_at=message.sent_at,
        sender=message.sender,
        subject=message.subject[:80],
        view=view(message),
        share=share,
        cue={kind: cue(kind, message) for kind in _CUES},
        shares_person=bool(on_it & set(people)),
        owner_involved=owner in on_it,
        recipients=len(message.to) + len(message.cc),
        new_chars=len(message.body),
        figures=figures_of(message),
    )
