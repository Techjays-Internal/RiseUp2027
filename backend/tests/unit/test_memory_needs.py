"""Whether a memory claim carries a sentence a case needs, by hand."""

from collections.abc import Sequence

from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.domain import memory_needs

NEEDED = "Enron will not supply MCV 2."
OTHER = "Call me about the posting."
ASKED = "Will you take the gas on the 5th?"
CUTOFF = "2002-02-01T09:00:00Z"
KEYS = memory.Keys(thread_ids=("t-1",))


def _mail(
    message_id: str, body: str, quoted: str = "", day: int = 10
) -> mail.Message:
    return mail.Message(
        id=message_id,
        thread_id="t-1",
        sent_at=f"2002-01-{day:02d}T10:00:00Z",
        sender="a@example.com",
        to=("owner@example.com",),
        cc=(),
        subject="Supply",
        body=body,
        quoted=quoted,
    )


DECISION = _mail("m-01", f"Chris, {NEEDED} {OTHER}")
REPLY = _mail("m-02", "Yes.", quoted=f"> {ASKED}", day=11)
STORED = {DECISION.id: DECISION, REPLY.id: REPLY}
QUOTES = {"m-01": NEEDED, "m-02": ASKED}


def _claim(
    claim_id: str,
    source: mail.Message,
    quote: str,
    *,
    field: str = "body",
    text: str = "A fact.",
    valid_to: str | None = None,
) -> memory.Claim:
    whole = source.body if field == "body" else source.quoted
    start = whole.index(quote)
    return memory.Claim(
        claim_id=claim_id,
        mailbox="box",
        access_scope="owner",
        kind=memory.ClaimKind.STATE,
        text=text,
        label=briefs.Label.STATED,
        observed_at=source.sent_at,
        valid_to=valid_to,
        sources=(
            memory.SourceSpan(
                message_id=source.id,
                field=field,
                start=start,
                end=start + len(quote),
                quote=quote,
            ),
        ),
        keys=KEYS,
        compiler_version="test-1",
    )


AT_IT = _claim("c-01", DECISION, NEEDED)
ELSEWHERE = _claim("c-02", DECISION, OTHER)
PART = _claim("c-03", DECISION, "not supply MCV")
THE_ANSWER = _claim("c-04", REPLY, "Yes.")


def test_a_claim_cited_at_the_sentence_carries_it():
    assert memory_needs.cited_at(AT_IT, ["m-01"], QUOTES, STORED)
    # Citing a part of the sentence is citing it.
    assert memory_needs.cited_at(PART, ["m-01"], QUOTES, STORED)


def test_a_claim_cited_elsewhere_in_the_mail_does_not():
    assert not memory_needs.cited_at(ELSEWHERE, ["m-01"], QUOTES, STORED)
    assert memory_needs.from_mail([ELSEWHERE], ["m-01"]) == (ELSEWHERE,)
    assert memory_needs.carried(
        [ELSEWHERE, AT_IT, PART], ["m-01"], QUOTES, STORED
    ) == (AT_IT, PART)


def test_a_claim_of_other_mail_or_with_no_sentence_to_find_does_not():
    assert not memory_needs.cited_at(AT_IT, ["m-09"], QUOTES, STORED)
    assert not memory_needs.cited_at(AT_IT, ["m-01"], {}, STORED)
    assert not memory_needs.cited_at(AT_IT, ["m-01"], QUOTES, {})
    assert memory_needs.from_mail([AT_IT], ["m-09"]) == ()


def test_a_sentence_the_mail_only_quotes_is_carried_by_its_answer():
    # The reply says "Yes." to a question it quotes. No claim can be
    # cited at the question: the compiler cites the mail's own words.
    assert not memory_needs.cited_at(THE_ANSWER, ["m-02"], QUOTES, STORED)
    assert memory_needs.answers(THE_ANSWER, ["m-02"], QUOTES, STORED)
    # A mail that says the sentence itself has no such answer.
    assert not memory_needs.answers(AT_IT, ["m-01"], QUOTES, STORED)


def _slice(claims: Sequence[memory.Claim], allowance: int) -> memory.Slice:
    return memory.select_slice(
        memory.SliceRequest(
            mailbox="box",
            access_scopes=("owner",),
            cutoff=CUTOFF,
            keys=KEYS,
            allowance_tokens=allowance,
            compiler_version="test-1",
        ),
        claims,
        (),
    )


def _status(claims: Sequence[memory.Claim]) -> dict[str, memory.ClaimStatus]:
    return memory.statuses(
        claims, mailbox="box", access_scopes=("owner",), cutoff=CUTOFF
    )


def test_a_sentence_in_the_slice_is_no_loss():
    claims = [AT_IT, ELSEWHERE]
    found = _slice(claims, 2000)

    reading = memory_needs.read(
        found, claims, _status(claims), ["m-01"], QUOTES, STORED
    )

    assert reading.sentence_fate is memory.Fate.IN_SLICE
    assert reading.loss is None
    assert reading.read_from == memory_needs.AT_THE_SENTENCE
    assert reading.claims_read == (AT_IT,)


def test_a_claim_cut_by_the_allowance_is_told_with_its_place():
    # Newer claims come first. The needed one is the oldest: last.
    newer = [
        _claim(f"c-1{n}", REPLY, "Yes.", text=f"Newer fact number {n}.")
        for n in range(3)
    ]
    claims = [AT_IT, *newer]
    whole = _slice(claims, 2000)
    room = sum(entry.tokens for entry in whole.entries[:-1])
    found = _slice(claims, room)
    assert [entry.claim.claim_id for entry in found.entries] == [
        entry.claim.claim_id for entry in whole.entries[:-1]
    ]

    reading = memory_needs.read(
        found, claims, _status(claims), ["m-01"], QUOTES, STORED
    )

    assert reading.loss is memory.Fate.CUT
    assert reading.sentence_place == len(whole.matched_ids)
    assert reading.claims_read == (AT_IT,)


def test_a_mail_with_a_claim_elsewhere_has_no_claim_at_the_sentence():
    claims = [ELSEWHERE]
    found = _slice(claims, 2000)

    reading = memory_needs.read(
        found, claims, _status(claims), ["m-01"], QUOTES, STORED
    )

    # A claim from the mail is shown. None is cited at the sentence.
    assert reading.fate is memory.Fate.IN_SLICE
    assert reading.sentence_fate is memory.Fate.NO_CLAIM
    assert reading.loss is memory.Fate.NO_CLAIM
    assert reading.read_from is None


def test_a_claim_that_ran_out_before_the_cutoff_is_not_a_miss_of_the_keys():
    over = _claim("c-05", DECISION, NEEDED, valid_to="2002-01-20T00:00:00Z")
    claims = [over]
    found = _slice(claims, 2000)

    reading = memory_needs.read(
        found, claims, _status(claims), ["m-01"], QUOTES, STORED
    )

    assert found.entries == ()
    assert reading.loss is memory.Fate.EXPIRED


def test_the_loss_of_a_quoted_sentence_is_read_from_its_answer():
    claims = [THE_ANSWER]
    found = _slice(claims, 2000)

    reading = memory_needs.read(
        found, claims, _status(claims), ["m-02"], QUOTES, STORED
    )

    assert reading.sentence_fate is memory.Fate.NO_CLAIM
    assert reading.read_from == memory_needs.OF_THE_ANSWER
    assert reading.claims_read == (THE_ANSWER,)
    assert reading.loss is None


# --- After the CP3 review: cited at a sentence is not yet stating it ---------

LIMIT = "The previous limit was $100 and the revised limit is $1,400.00."
TERMS = _mail("m-03", f"Chris, {LIMIT} Thanks.")
TERMS_STORED = STORED | {TERMS.id: TERMS}
TERMS_QUOTES = QUOTES | {"m-03": LIMIT}


def _lacks(claim: memory.Claim, ids: Sequence[str]) -> str | None:
    return memory_needs.lacks(claim, ids, TERMS_QUOTES, TERMS_STORED)


def test_the_figures_of_a_text_are_read_as_they_are_stored():
    assert memory_needs.figures(LIMIT) == {"100", "1400"}
    assert memory_needs.figures("Raised to 1400 from $100.00.") == {
        "100",
        "1400",
    }
    # One digit says too little: "MCV 2", "on the 5th".
    assert memory_needs.figures("MCV 2 on the 5th") == set()


def test_a_claim_states_a_sentence_when_it_holds_every_number_of_it():
    both = _claim(
        "c-10", TERMS, "revised limit", text="The limit rose from $100 to 1400."
    )
    old_only = _claim("c-11", TERMS, LIMIT, text="The previous limit was $100.")
    new_only = _claim("c-12", TERMS, LIMIT, text="The limit is now $1,400.")

    # Cited at a part of the sentence, and it says all of it.
    assert _lacks(both, ["m-03"]) == ""
    # Cited at all of it, and it says half of it.
    assert _lacks(old_only, ["m-03"]) == "its text does not state 1400"
    assert _lacks(new_only, ["m-03"]) == "its text does not state 100"
    assert memory_needs.stated(
        [old_only, both, new_only], ["m-03"], TERMS_QUOTES, TERMS_STORED
    ) == (both,)
    assert memory_needs.overlap_only(
        [old_only, both, new_only], ["m-03"], TERMS_QUOTES, TERMS_STORED
    ) == (
        "c-11: its text does not state 1400",
        "c-12: its text does not state 100",
    )
    # The looser count is as it was: all three are cited at it.
    assert (
        len(
            memory_needs.carried(
                [old_only, both, new_only], ["m-03"], TERMS_QUOTES, TERMS_STORED
            )
        )
        == 3
    )


def test_a_sentence_without_numbers_must_be_cited_whole():
    assert _lacks(AT_IT, ["m-01"]) == ""
    assert _lacks(PART, ["m-01"]) == (
        "it is cited at a part of the sentence only"
    )
    wider = _claim("c-13", DECISION, f"Chris, {NEEDED} Call me")
    assert _lacks(wider, ["m-01"]) == ""


def test_a_claim_that_is_not_cited_at_the_sentence_lacks_nothing_of_it():
    assert _lacks(ELSEWHERE, ["m-01"]) is None
    assert _lacks(AT_IT, ["m-09"]) is None
    assert (
        memory_needs.overlap_only(
            [ELSEWHERE], ["m-01"], TERMS_QUOTES, TERMS_STORED
        )
        == ()
    )
