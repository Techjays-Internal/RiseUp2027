"""Fitting found mail into the evidence budget.

The packer walks the ranked list from the top and takes mail until the
budget is spent. It is deliberately plain: no model, no scoring.

A mail is shown as its own text, then the text it quotes or forwards,
up to a fixed size, so one mail cannot fill the budget. The quoted text
is shown because about half of it is nowhere else in this mailbox: of
2,748 mails that quote something, 1,296 quote an earlier mail of the
same thread that is stored on its own.

A mail is skipped when everything it would show was already shown,
inside mail taken before it: its own text and the text it quotes. Only
text that was really shown counts, not text that was cut away.

Tokens are estimated from the character count (`budgets`), on the text
exactly as the writer will read it, headers included.
"""

from collections.abc import Mapping, Sequence
import re
import string
import unicodedata

import pydantic

from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import mail

# The most of one mail's text that is shown, own and quoted together:
# a fifth of the evidence budget of ADR-1217-2008, so at least five
# mails fit.
MAIL_TOKENS = 400
MAIL_CHARS = MAIL_TOKENS * budgets.CHARS_PER_TOKEN
# A cut mail must still show this much, or it is left out.
MIN_CHARS = 200
# The same in tokens. With less room than this no mail can be added:
# a lookup then cannot bring the writer anything.
MIN_TOKENS = MIN_CHARS // budgets.CHARS_PER_TOKEN
# Own text shorter than this is too short to call a repeat.
REPEAT_MIN_CHARS = 20

BODY = "body"
QUOTED = "quoted"
QUOTE_MARK = "[text it quotes or forwards]"
# Why the packer left out a mail that the budget had no place for.
NO_ROOM = "no room"

_SPACE = re.compile(r"\s+")
# What the pipeline itself writes around the mail a writer reads. Mail
# text that looks like one of these could pass for a second message,
# for the trigger, or for the pipeline's own words. Mail is data: such a
# line is marked as text of the mail. No mail of the slice has one.
#
# These are matched on a line as a reader takes it (see `_seen`), so
# they are lower case. Add a heading here when a writer's input gets a
# new one: a test composes the input and fails until it is listed.
#
# At the start of a line:
_STARTS = re.compile(
    r"message\s+\S+,\s+sent\b|trigger message\b|trigger:|goal:"
    r"|gathering is done\b"
    # The controller reads found mail too, between lines of its own
    # (`controller_adapters.compose_plan`, `compose_decision`, and the
    # advice of `control.advice`). A mail line that passed for one of
    # them could tell it what is left to spend or which steps it has.
    r"|your plan\s*$|situation:|known already:|still missing:"
    r"|lookups(?:\s+you added)?:|what you noted so far\s*$"
    r"|after lookup\s+\d+:|contradiction:|still unanswered:"
    r"|kept so far[:,]|lookup\s+\d+\s+just ran\b"
    r"|it found\s+(?:no|\d+)\s+mail\b|left to spend:"
    r"|keeping all of the mail above\b|advice\.\s+these numbers\b"
    r"|risk\.\s+per need\b|still at stake in all:"
    r"|what each open planned lookup\b|lookup\s+\d+:\s+\d"
    r"|(?:commitments|requests|state|tone|background):\s+\d+\.\d+\s+x\s"
    r"|next step,\s+choose one|-\s+\"(?:lookup\s+\d+|new|stop)\":"
    r"|no further lookup is allowed\b|decide for lookup\s+\d+:"
    r"|rate the five needs,"
)
# Anywhere in a line. Mail has no reason to hold these at all. Two of
# them are the heading of the memory slice and the start of one of its
# notes (`arms.memory_block`):
_ANYWHERE = re.compile(
    r"message\s+m-\w|returned by the lookup tool"
    r"|\[text it quotes or forwards\]"
    r"|compiled memory,\s+notes taken"
    r"|\[\w+,\s+\w+,\s+known since\b"
    # One lookup of the controller's plan, as its prompt lists it.
    r"|\|\s+to find:"
)
IN_TEXT = "[in the mail's own text] "
_MARK = IN_TEXT.strip().casefold()
# Format characters (a zero-width space, a byte order mark, the Unicode
# tag characters) and the variation selectors can spell text nobody
# sees. They are not shown to a writer at all.
_HIDDEN = "Cf"
_SELECTORS = ((0xFE00, 0xFE0F), (0xE0100, 0xE01EF), (0x034F, 0x034F))
# The headings are made of these. When a line is compared with them,
# no other character counts as itself: see `_readings`.
_PLAIN = frozenset(string.ascii_lowercase + string.digits + string.punctuation)


class Span(pydantic.BaseModel, frozen=True):
    """One part of a mail, character for character.

    `text` is `body[start:end]` or `quoted[start:end]` of the stored
    mail, as `field` says.
    """

    field: str
    start: int
    end: int
    text: str


class Shown(pydantic.BaseModel, frozen=True):
    """One mail as the writer is shown it.

    `block` is the header lines and the spans, exactly as sent. `cut`
    is true when some of the mail's text is not in the spans.
    """

    message_id: str
    rank: int
    spans: tuple[Span, ...]
    cut: bool
    block: str
    tokens: int


class Skipped(pydantic.BaseModel, frozen=True):
    """A ranked mail that was not shown, and why."""

    message_id: str
    rank: int
    reason: str


class Packed(pydantic.BaseModel, frozen=True):
    """What the packer chose, in rank order, and what it left out."""

    mails: tuple[Shown, ...]
    skipped: tuple[Skipped, ...]
    tokens: int
    budget: int


def _hidden(char: str) -> bool:
    code = ord(char)
    return unicodedata.category(char) == _HIDDEN or any(
        low <= code <= high for low, high in _SELECTORS
    )


def visible(text: str) -> str:
    """The text without the characters that can spell what nobody sees."""
    return "".join(char for char in text if not _hidden(char))


def _plain(char: str) -> str:
    """The character as plain lower-case characters, as far as it has any."""
    whole = unicodedata.normalize("NFKC", char).casefold()
    return "".join(
        "-" if unicodedata.category(one) == "Pd" or one == "\u2212" else one
        for one in whole
    )


def _readings(line: str) -> tuple[str, str]:
    """A line as plain characters, read two ways.

    Wide letters become plain ones, every dash a hyphen, every space a
    space, and case is ignored. What is left over is any character that
    is no plain letter, digit or punctuation mark: a control or
    zero-width character, a blank that is no space, a letter of another
    script. Nobody can say how a model takes each of those, so the line
    is read both ways: once with them gone, once with a space in their
    place. A heading found in either reading counts.
    """
    tight: list[str] = []
    loose: list[str] = []
    for char in line:
        for one in _plain(char) or " ":
            if one in _PLAIN:
                tight.append(one)
                loose.append(one)
            elif one.isspace():
                tight.append(" ")
                loose.append(" ")
            else:
                loose.append(" ")
    return "".join(tight).lstrip(), "".join(loose).lstrip()


def _imitates(line: str) -> bool:
    readings = _readings(line)
    if readings[0].startswith(_MARK):
        return False
    return any(
        _STARTS.match(seen) or _ANYWHERE.search(seen) for seen in readings
    )


def _lead(line: str) -> int:
    """Where the first plain character of the line stands."""
    for index, char in enumerate(line):
        if any(one in _PLAIN for one in _plain(char)):
            return index
    return len(line)


def imitates_layout(text: str) -> bool:
    """True when a line of the text looks like one of the pipeline's own.

    A line ends at every character Python's `str.splitlines` ends one
    at: a carriage return, a form feed or a Unicode line separator
    starts a new line as much as a line feed does.
    """
    return any(_imitates(line) for line in text.splitlines())


def as_content(text: str) -> str:
    """Mail text as a writer may be shown it.

    Characters that can spell hidden text are left out (`visible`). A
    line that looks like a line of the pipeline (a message header, the
    trigger, the goal, the lookup's heading) gets `IN_TEXT` in front of
    its first plain character, so it cannot pass for one. Everything
    else comes back as it is.
    """
    lines: list[str] = []
    for line in visible(text).splitlines(keepends=True):
        if _imitates(line):
            lead = _lead(line)
            line = f"{line[:lead]}{IN_TEXT}{line[lead:]}"
        lines.append(line)
    return "".join(lines)


def one_line(text: str) -> str:
    """A header field as one line, so it cannot start a second header."""
    return " ".join(text.splitlines())


def block(message: mail.Message, spans: Sequence[Span]) -> str:
    """One mail as the writer reads it.

    The spans keep the mail's text character for character. The block
    shows it through `as_content`.
    """
    lines = [
        f"MESSAGE {message.id}, sent {message.sent_at}",
        f"From: {one_line(message.sender)}",
        f"Subject: {one_line(message.subject)}",
    ]
    for span in spans:
        if span.field == QUOTED:
            lines.append(QUOTE_MARK)
        lines.append(as_content(span.text))
    return "\n".join(lines)


def _flat(text: str) -> str:
    return _SPACE.sub(" ", text).strip().lower()


def _repeats(message: mail.Message, shown: Sequence[str]) -> bool:
    """True when everything the mail would show was already shown.

    Its own text and the text it quotes are both looked for, each as it
    would be shown. Own text alone is not enough: two mails can open
    with the same line and quote different things, and the second one
    then holds what the first does not.
    """
    own = _flat(message.body[:MAIL_CHARS])
    if own and len(own) < REPEAT_MIN_CHARS:
        return False
    parts = [_flat(span.text) for span in _spans(message, MAIL_CHARS)]
    parts = [part for part in parts if part]
    return bool(parts) and all(
        any(part in text for text in shown) for part in parts
    )


def _spans(message: mail.Message, chars: int) -> list[Span]:
    """The parts of one mail that fit in this many characters.

    Own text first. The quoted text follows when at least `MIN_CHARS`
    of it fits, or all of it.
    """
    spans: list[Span] = []
    if message.body.strip():
        text = message.body[: max(0, chars)]
        if text:
            spans.append(Span(field=BODY, start=0, end=len(text), text=text))
        # The mark's line and the two line ends around it.
        chars -= len(text) + len(QUOTE_MARK) + 2
    else:
        chars -= len(QUOTE_MARK) + 1
    quoted = message.quoted
    if quoted.strip() and chars >= min(MIN_CHARS, len(quoted)):
        text = quoted[:chars]
        spans.append(Span(field=QUOTED, start=0, end=len(text), text=text))
    return spans


def pack(
    ranked: Sequence[mail.Message],
    *,
    budget: int,
    already: Sequence[Shown] = (),
) -> Packed:
    """Takes mail in rank order until the evidence budget is spent.

    Args:
        ranked: The found mail, best first.
        budget: The evidence tokens that may be used. For a later lookup
            of a run, what is left of them.
        already: Mail that earlier lookups of the same run packed. It is
            not taken or priced again, and nothing here can take it
            away: a later lookup only adds to what is left of the
            budget, so it cannot push out what was packed before.

    Returns:
        The mail taken, never above the budget, and what was left out.
        Packing stops at the first mail that cannot be shown even cut:
        everything after it is left out as "no room". A mail with no
        text of its own and none quoted is shown as its header lines,
        which hold its subject, and only when those fit.
    """
    mails: list[Shown] = []
    skipped: list[Skipped] = []
    shown = [
        _flat(" ".join(span.text for span in one.spans)) for one in already
    ]
    taken = {one.message_id for one in already}
    used = 0
    full = False
    for rank, message in enumerate(ranked, start=1):
        if message.id in taken:
            skipped.append(
                Skipped(
                    message_id=message.id, rank=rank, reason="already shown"
                )
            )
            continue
        if full:
            skipped.append(
                Skipped(message_id=message.id, rank=rank, reason=NO_ROOM)
            )
            continue
        if _repeats(message, shown):
            skipped.append(
                Skipped(
                    message_id=message.id,
                    rank=rank,
                    reason="its text was already shown in another mail",
                )
            )
            continue
        room = (budget - used) * budgets.CHARS_PER_TOKEN
        # The header's lines, and the line end before the first span.
        header = len(block(message, ())) + 1
        blank = not (message.body.strip() or message.quoted.strip())
        spans = [] if blank else _spans(message, min(MAIL_CHARS, room - header))
        whole = 0 if blank else len(message.body) + len(message.quoted)
        length = sum(len(span.text) for span in spans)
        text = block(message, spans)
        tokens = budgets.estimate_tokens(text)
        # The whole block is priced before it is taken: its header lines
        # cost tokens too, also when no text follows them.
        if length < min(MIN_CHARS, whole) or used + tokens > budget:
            full = True
            skipped.append(
                Skipped(message_id=message.id, rank=rank, reason=NO_ROOM)
            )
            continue
        mails.append(
            Shown(
                message_id=message.id,
                rank=rank,
                spans=tuple(spans),
                cut=length < whole,
                block=text,
                tokens=tokens,
            )
        )
        shown.append(_flat(" ".join(span.text for span in spans)))
        taken.add(message.id)
        used += tokens
    return Packed(
        mails=tuple(mails), skipped=tuple(skipped), tokens=used, budget=budget
    )


def keep(
    offered: Sequence[Shown],
    stored: Mapping[str, mail.Message],
    *,
    budget: int,
) -> Packed:
    """Takes offered mail as it was offered, in the order given.

    A controller reads an offer (`pack`) and names the mail to keep,
    in its own order. That mail is taken here exactly as it was read:
    the same spans at the same price. An offer fits its budget, so any
    part of it does, in any order. Nothing the controller asked for
    can fall out.

    Only then may a mail that was cut for lack of room be shown more
    fully: with what is still free after all of it is in, in the
    order given. Packing the stored mail again from the top would let
    an early cut mail grow first and push a later one out.

    Args:
        offered: The kept mail as `pack` offered it, in the order the
            controller named it.
        stored: The stored mail by id, to show a cut mail more fully.
        budget: The evidence tokens the offer was packed into.

    Returns:
        Every mail given, in that order, and nothing left out.

    Raises:
        ValueError: The mail given does not fit the budget, so it is
            no part of one offer.
    """
    used = sum(one.tokens for one in offered)
    if used > budget:
        raise ValueError(
            f"{used} tokens of kept mail do not fit the {budget} it "
            "was offered in."
        )
    mails: list[Shown] = []
    for rank, one in enumerate(offered, start=1):
        mails.append(one.model_copy(update={"rank": rank}))
    for at, one in enumerate(mails):
        message = stored.get(one.message_id)
        if not one.cut or message is None:
            continue
        free = (budget - used + one.tokens) * budgets.CHARS_PER_TOKEN
        header = len(block(message, ())) + 1
        spans = _spans(message, min(MAIL_CHARS, free - header))
        length = sum(len(span.text) for span in spans)
        if length <= sum(len(span.text) for span in one.spans):
            continue
        text = block(message, spans)
        tokens = budgets.estimate_tokens(text)
        if used - one.tokens + tokens > budget:
            continue
        used += tokens - one.tokens
        mails[at] = Shown(
            message_id=one.message_id,
            rank=one.rank,
            spans=tuple(spans),
            cut=length < len(message.body) + len(message.quoted),
            block=text,
            tokens=tokens,
        )
    return Packed(mails=tuple(mails), skipped=(), tokens=used, budget=budget)
