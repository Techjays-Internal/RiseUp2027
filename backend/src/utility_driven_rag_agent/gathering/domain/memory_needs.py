"""Whether a claim of compiled memory carries a sentence a case needs.

A case names the mail that matters and the sentence in it (`quotes`).
A claim carries that sentence when it is cited at it: one of the
claim's source spans overlaps the place of the sentence in the stored
mail. A claim from the same mail that is cited elsewhere says something
else, and does not count.

The rule needs the stored mail, to find where the sentence stands. It
is used when a snapshot is checked and when a run is graded, so the two
count the same thing.

Cited at a sentence is not yet stating it. A note can be cited at
"the previous limit was $100 and the revised limit is $400" and say
only "$100". A run is credited for a sentence in memory only when a
claim it showed states it (`lacks`): that is the stricter rule, and
the one a writer's input is graded by.
"""

from collections.abc import Iterator, Mapping, Sequence
import re

import pydantic

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import spans

# A span of any other field is looked for in the quoted text, as the
# snapshot check has always done.
_BODY = "body"


_FIGURE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def figures(text: str) -> set[str]:
    """The numbers of a text with two digits or more, as they are stored.

    "$1,000.00" and "1000" are one number. A number of one digit is
    left out, as the compiler and the judge leave it out when they
    compare numbers: "1" stands in too much text by chance.
    """
    found = {
        memory.canonical_amount(one.rstrip(".,"))
        for one in _FIGURE.findall(text)
    }
    return {one for one in found if len(one.replace(".", "")) >= 2}


def _places(
    claim: memory.Claim,
    message_ids: Sequence[str],
    quotes: Mapping[str, str],
    stored: Mapping[str, mail.Message],
) -> Iterator[tuple[memory.SourceSpan, str, tuple[int, int]]]:
    """The claim's spans that overlap a needed sentence, with its place."""
    for span in claim.sources:
        quote = quotes.get(span.message_id)
        message = stored.get(span.message_id)
        if span.message_id not in message_ids or not quote or message is None:
            continue
        text = message.body if span.field == _BODY else message.quoted
        at = spans.find(text, quote)
        if at is not None and span.start < at[1] and at[0] < span.end:
            yield span, quote, at


def cited_at(
    claim: memory.Claim,
    message_ids: Sequence[str],
    quotes: Mapping[str, str],
    stored: Mapping[str, mail.Message],
) -> bool:
    """Whether a claim is cited at the sentence a case needs.

    Args:
        claim: The claim.
        message_ids: The mail of one needed thing. Any one will do.
        quotes: The needed sentence of each mail, by message id.
        stored: The source mail, by id.
    """
    return any(True for _ in _places(claim, message_ids, quotes, stored))


def lacks(
    claim: memory.Claim,
    message_ids: Sequence[str],
    quotes: Mapping[str, str],
    stored: Mapping[str, mail.Message],
) -> str | None:
    """What a claim cited at a needed sentence lacks of it.

    A writer reads the claim's text, not the mail it is cited at. So
    the claim states a needed sentence only when its own text holds
    every number of that sentence. A sentence without numbers gives
    code nothing to compare: then the claim must be cited at the whole
    of it, not at a part.

    This is strict on purpose. A claim that writes "four hundred" for
    "$400", or that says rightly what a sentence without numbers says
    while cited at half of it, is not credited. The other way round, a
    run was credited for a sentence its writer never saw.

    Args:
        claim: The claim.
        message_ids: The mail of one needed thing. Any one will do.
        quotes: The needed sentence of each mail, by message id.
        stored: The source mail, by id.

    Returns:
        None when the claim is not cited at the sentence at all. ""
        when it states it. Otherwise what is missing, in words.
    """
    why: list[str] = []
    said = figures(claim.text)
    for span, quote, at in _places(claim, message_ids, quotes, stored):
        wanted = figures(quote)
        if wanted:
            missing = sorted(wanted - said)
            if not missing:
                return ""
            why.append("its text does not state " + ", ".join(missing))
        elif span.start <= at[0] and at[1] <= span.end:
            return ""
        else:
            why.append("it is cited at a part of the sentence only")
    return why[0] if why else None


def stated(
    claims: Sequence[memory.Claim],
    message_ids: Sequence[str],
    quotes: Mapping[str, str],
    stored: Mapping[str, mail.Message],
) -> tuple[memory.Claim, ...]:
    """The claims among these that state the needed sentence (`lacks`)."""
    return tuple(
        claim
        for claim in claims
        if lacks(claim, message_ids, quotes, stored) == ""
    )


def overlap_only(
    claims: Sequence[memory.Claim],
    message_ids: Sequence[str],
    quotes: Mapping[str, str],
    stored: Mapping[str, mail.Message],
) -> tuple[str, ...]:
    """Why each claim cited at the sentence does not state it.

    One line per such claim. Empty when none is cited at it, and for
    the claims that state it.
    """
    found = [
        (claim, lacks(claim, message_ids, quotes, stored)) for claim in claims
    ]
    return tuple(f"{claim.claim_id}: {why}" for claim, why in found if why)


def answers(
    claim: memory.Claim,
    message_ids: Sequence[str],
    quotes: Mapping[str, str],
    stored: Mapping[str, mail.Message],
) -> bool:
    """Whether a claim is the mail's own answer to the needed sentence.

    A case can need a sentence that its mail only quotes: the question
    that the mail answers with "Yes.". The compiler cites the mail's own
    words and never the text it quotes, so no claim can be cited at such
    a sentence. The claims cited in the mail's own words are the ones
    that carry it.
    """
    for span in claim.sources:
        quote = quotes.get(span.message_id)
        message = stored.get(span.message_id)
        if span.message_id not in message_ids or not quote or message is None:
            continue
        if (
            span.field == _BODY
            and spans.find(message.body, quote) is None
            and spans.find(message.quoted, quote) is not None
        ):
            return True
    return False


def carried(
    claims: Sequence[memory.Claim],
    message_ids: Sequence[str],
    quotes: Mapping[str, str],
    stored: Mapping[str, mail.Message],
) -> tuple[memory.Claim, ...]:
    """The claims among these that are cited at the needed sentence."""
    return tuple(
        claim
        for claim in claims
        if cited_at(claim, message_ids, quotes, stored)
    )


def from_mail(
    claims: Sequence[memory.Claim], message_ids: Sequence[str]
) -> tuple[memory.Claim, ...]:
    """The claims among these with a source in one of the mails."""
    wanted = set(message_ids)
    return tuple(
        claim
        for claim in claims
        if any(span.message_id in wanted for span in claim.sources)
    )


AT_THE_SENTENCE = "claims_cited_at_the_sentence"
OF_THE_ANSWER = "claims_of_the_answer_to_it"


class Reading(pydantic.BaseModel, frozen=True):
    """What a slice holds of one needed thing, and why not when it does not.

    `fate` is of any claim from the mail. `sentence_fate` is of the
    claims cited at the needed sentence: the stricter count. `loss` is
    the one reason the sentence is not in the slice, and None when it
    is. It is read from the claims cited at the sentence, or, when the
    mail only quotes the sentence, from the claims of its own answer:
    `read_from` says which, and `claims_read` are those claims.
    """

    fate: memory.Fate
    place: int | None
    sentence_fate: memory.Fate
    sentence_place: int | None
    loss: memory.Fate | None
    read_from: str | None
    claims_read: tuple[memory.Claim, ...]


def read(
    found: memory.Slice,
    visible: Sequence[memory.Claim],
    status: Mapping[str, memory.ClaimStatus],
    message_ids: Sequence[str],
    quotes: Mapping[str, str],
    stored: Mapping[str, mail.Message],
) -> Reading:
    """Reads what a slice holds of one thing a case needs. A measure.

    A claim that no longer held at the cutoff was never matched: that
    is told apart from a claim the trigger's keys missed.

    Args:
        found: The slice.
        visible: Every claim observed before the cutoff.
        status: Whether each of them holds at the cutoff.
        message_ids: The mail of the needed thing. Any one will do.
        quotes: The needed sentence of each mail, by message id.
        stored: The source mail, by id.
    """
    fate, place = memory.fate(found, visible, message_ids, status)
    on_it = carried(visible, message_ids, quotes, stored)
    sentence, sentence_place = memory.fate(found, on_it, message_ids, status)
    claims, read_from, loss = on_it, AT_THE_SENTENCE, sentence
    if not on_it:
        claims = tuple(
            claim
            for claim in visible
            if answers(claim, message_ids, quotes, stored)
        )
        read_from = OF_THE_ANSWER if claims else None
        loss, _ = memory.fate(found, claims, message_ids, status)
    return Reading(
        fate=fate,
        place=place,
        sentence_fate=sentence,
        sentence_place=sentence_place,
        loss=None if loss is memory.Fate.IN_SLICE else loss,
        read_from=read_from,
        claims_read=claims,
    )
