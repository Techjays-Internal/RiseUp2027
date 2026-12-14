from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory

OWNER = "chris.germany@enron.com"
MAILBOX = "germany-c"
SCOPE = "owner"
IGNORED = memory.Keys(addresses=(OWNER,))

TERM = mail.Message(
    id="m-term",
    thread_id="t-cap",
    sent_at="2002-02-06T21:44:28Z",
    sender=OWNER,
    to=("maria.garza@enron.com",),
    cc=("ruth.concannon@enron.com",),
    subject="Iroq capacity",
    body=(
        "I found a mistake in my capacity worksheet.\n\n"
        "The term on the Boston Gas capacity, contract 125008, 35,465 MDQ,"
        " is\n12/1/1998 - 3/31/2007.  I think have the ending date as 2008."
    ),
    quoted="Earlier Ruth wrote: the Tennessee contract 29667 is 35,000 MDQ.",
)
YES = mail.Message(
    id="m-yes",
    thread_id="t-pay",
    sent_at="2002-06-07T22:33:38Z",
    sender="ed.mcmichael@enron.com",
    to=(OWNER,),
    cc=(),
    subject="RE: Dominion prepay",
    body="Yes.",
    quoted="Is it ok to generate a payment to Dominion for $10,334.67?",
)
NO = mail.Message(
    id="m-no",
    thread_id="t-pay-2",
    sent_at="2002-06-12T20:59:52Z",
    sender="ed.mcmichael@enron.com",
    to=(OWNER,),
    cc=(),
    subject="RE: Payment to Dominion (Louis Dreyfus)",
    body="No - do not pay.  We will resolve this with Louis Dreyfus.",
    quoted="I am requesting a payment to Dominion of $10,334.67.",
)
FORWARD = mail.Message(
    id="m-fwd",
    thread_id="t-fwd",
    sent_at="2002-05-06T15:11:53Z",
    sender="kim@enron.com",
    to=(OWNER,),
    cc=(),
    subject="FW: New Payment Release Cycle",
    body="  \n",
    quoted="Wires are released on Mondays, Wednesdays and Fridays only.",
)


def _raw(**fields: object) -> extraction.RawClaim:
    values: dict[str, object] = {
        "kind": "state",
        "text": "Contract 125008 has an MDQ of 35,465.",
        "quote": "contract 125008, 35,465 MDQ",
        "label": "stated",
        "people": [],
        "organizations": [],
        "projects": [],
        "contract_ids": [],
        "valid_from": "",
        "valid_to": "",
        "change": "none",
    }
    return extraction.RawClaim.model_validate(values | fields)


def _check(
    message: mail.Message,
    *claims: extraction.RawClaim,
    aliases: list[extraction.RawAlias] | None = None,
    field: str = extraction.BODY,
):
    return extraction.check(
        message,
        extraction.RawExtraction(claims=list(claims), aliases=aliases or []),
        field=field,
        mailbox=MAILBOX,
        access_scope=SCOPE,
        ignored=IGNORED,
    )


# --- What the model is sent ---------------------------------------------


def test_the_new_text_is_the_body_and_the_quoted_text_is_only_context():
    given = extraction.extract_input(TERM)

    assert given.field == extraction.BODY
    assert not given.truncated
    new, context = given.prompt.split("QUOTED TEXT")
    assert "I found a mistake" in new
    assert "Tennessee contract 29667" in context
    assert "EMAIL m-term, sent 2002-02-06T21:44:28Z" in new


def test_a_forward_with_no_words_of_its_own_is_read_from_what_it_forwards():
    given = extraction.extract_input(FORWARD)

    assert given.field == extraction.QUOTED
    assert "Mondays, Wednesdays and Fridays" in given.prompt
    assert "QUOTED TEXT" not in given.prompt


def test_a_long_mail_is_cut_and_says_so():
    long_mail = TERM.model_copy(
        update={"body": "word " * (extraction.NEW_TEXT_CHARS // 5 + 10)}
    )

    given = extraction.extract_input(long_mail)

    assert given.truncated
    assert len(given.prompt) < extraction.NEW_TEXT_CHARS + 500


# --- Checking what the model proposed -------------------------------------


def test_a_supported_claim_is_kept_with_its_exact_span_and_keys():
    drafts, _, rejected = _check(
        TERM,
        _raw(
            quote="The term on the Boston Gas capacity, contract 125008, "
            "35,465 MDQ, is 12/1/1998 - 3/31/2007.",
            text="The Boston Gas capacity, contract 125008, is 35,465 MDQ "
            "with a term of 12/1/1998 to 3/31/2007.",
            people=["Maria Garza", "Kenneth Lay"],
            organizations=["Boston Gas", "Acme Pipeline"],
            contract_ids=["125008", "999999"],
            valid_from="1998-12-01",
            valid_to="2007-03-31",
        ),
    )

    assert rejected == []
    claim = drafts[0].claim
    span = claim.sources[0]
    assert span.field == "body"
    assert TERM.body[span.start : span.end] == span.quote
    assert "is\n12/1/1998" in span.quote
    assert claim.observed_at == TERM.sent_at
    assert claim.mailbox == MAILBOX
    assert claim.access_scope == SCOPE
    assert claim.label is briefs.Label.STATED
    assert claim.compiler_version == extraction.COMPILER_VERSION
    assert claim.valid_from == "1998-12-01T00:00:00Z"
    assert claim.valid_to == "2007-03-31T23:59:59Z"
    assert claim.keys.thread_ids == ("t-cap",)
    # The owner's own address is on every mail, so it is no key.
    assert claim.keys.addresses == (
        "maria.garza@enron.com",
        "ruth.concannon@enron.com",
    )
    # Names and ids the mail does not hold are not kept as keys.
    assert claim.keys.people == ("maria garza",)
    assert claim.keys.organizations == ("boston gas",)
    assert claim.keys.contract_ids == ("125008",)
    assert claim.keys.reference_numbers == ()
    assert memory.Quantity(value="35465", unit="mdq") in claim.keys.quantities
    assert claim.supersedes == ()
    assert claim.claim_id.startswith("c-")


def test_the_same_proposal_always_gets_the_same_claim_id():
    first, _, _ = _check(TERM, _raw())
    second, _, _ = _check(TERM, _raw())

    assert first[0].claim.claim_id == second[0].claim.claim_id


def test_a_quote_that_is_not_in_the_mail_drops_the_claim():
    drafts, _, rejected = _check(
        TERM, _raw(quote="contract 125008 was cancelled")
    )

    assert drafts == []
    assert rejected[0].reason is extraction.RejectReason.QUOTE_NOT_FOUND


def test_a_fact_only_the_quoted_text_states_is_dropped():
    drafts, _, rejected = _check(
        TERM,
        _raw(
            quote="the Tennessee contract 29667 is 35,000 MDQ",
            text="Tennessee contract 29667 is 35,000 MDQ.",
        ),
    )

    assert drafts == []
    assert rejected[0].reason is extraction.RejectReason.QUOTED_ONLY


def test_a_number_the_mail_does_not_hold_drops_the_claim():
    drafts, _, rejected = _check(
        TERM, _raw(text="Contract 125008 has an MDQ of 35,679.")
    )

    assert drafts == []
    assert rejected[0].reason is extraction.RejectReason.NUMBER_NOT_IN_MAIL
    assert rejected[0].detail == "35679"


def test_context_from_the_quoted_text_may_be_used_to_say_what_yes_means():
    drafts, _, rejected = _check(
        YES,
        _raw(
            kind="decision",
            quote="Yes.",
            text="Ed McMichael approved a payment to Dominion of $10,334.67.",
            label="observed",
            people=["Ed McMichael"],
            organizations=["Dominion"],
        ),
    )

    assert rejected == []
    claim = drafts[0].claim
    assert claim.sources[0].quote == "Yes."
    assert claim.keys.people == ("ed mcmichael",)
    assert claim.keys.organizations == ("dominion",)
    assert claim.keys.quantities == (
        memory.Quantity(value="10334.67", unit="usd"),
    )


def test_a_year_written_in_full_passes_when_the_mail_has_its_short_form():
    nom = TERM.model_copy(
        update={"body": "The nom was zeroed out on 12/04/01 for 12/05/01."}
    )

    drafts, _, rejected = _check(
        nom,
        _raw(
            quote="The nom was zeroed out on 12/04/01",
            text="The nomination was zeroed out on December 4, 2001.",
        ),
    )

    assert rejected == []
    assert len(drafts) == 1


def test_empty_duplicate_and_surplus_proposals_are_dropped():
    many = [
        _raw(text=f"Contract 125008 has an MDQ of 35,465, note {number}.")
        for number in range(10, 10 + extraction.MAX_CLAIMS + 1)
    ]
    numbered = TERM.model_copy(
        update={"body": TERM.body + " " + " ".join(map(str, range(10, 30)))}
    )

    drafts, _, rejected = _check(
        numbered, _raw(text="  "), _raw(quote=""), many[0], *many
    )

    reasons = [found.reason for found in rejected]
    assert len(drafts) == extraction.MAX_CLAIMS
    assert reasons == [
        extraction.RejectReason.EMPTY,
        extraction.RejectReason.EMPTY,
        extraction.RejectReason.DUPLICATE,
        extraction.RejectReason.OVER_LIMIT,
    ]


def test_dates_that_are_not_dates_are_left_out_and_the_claim_is_kept():
    drafts, _, rejected = _check(
        TERM,
        _raw(valid_from="next month", valid_to="2007-13-40"),
        _raw(
            text="Contract 125008 has an MDQ of 35,465 MDQ.",
            valid_from="2007-03-31",
            valid_to="1998-12-01",
        ),
    )

    assert rejected == []
    assert [d.claim.valid_from for d in drafts] == [None, None]
    assert [d.claim.valid_to for d in drafts] == [None, None]


def test_an_alias_is_kept_only_when_the_mail_holds_both_names():
    mail_with_alias = TERM.model_copy(
        update={"body": "I do the capacity release at Keyspan (Boston Gas)."}
    )

    def pair(name: str, other: str) -> extraction.RawAlias:
        return extraction.RawAlias(
            kind=extraction.AliasKind.ORGANIZATION,
            name=name,
            also_called=other,
        )

    _, aliases, _ = _check(
        mail_with_alias,
        aliases=[
            pair("Keyspan", "Boston Gas"),
            pair("Keyspan", "National Grid"),
            pair("Keyspan", "keyspan"),
        ],
    )

    assert aliases == [
        memory.Alias(
            route=memory.Route.ORGANIZATION,
            alias="Boston Gas",
            canonical="Keyspan",
            observed_at=TERM.sent_at,
            message_id="m-term",
        )
    ]


def test_a_forward_is_checked_against_what_it_forwards():
    drafts, _, rejected = _check(
        FORWARD,
        _raw(
            kind="decision",
            quote="Wires are released on Mondays, Wednesdays and Fridays only.",
            text="Wires are released only on Mondays, Wednesdays and Fridays.",
        ),
        field=extraction.QUOTED,
    )

    assert rejected == []
    assert drafts[0].claim.sources[0].field == "quoted"


# --- The compiler -----------------------------------------------------------


def _call(name: str, error: str = "") -> extraction.ModelCall:
    return extraction.ModelCall(
        name=name,
        requests=1,
        input_tokens=100,
        output_tokens=20,
        seconds=0.5,
        error=error,
    )


class FakeExtractor:
    """ClaimExtractor that answers with a prepared proposal."""

    def __init__(self, *claims: extraction.RawClaim, fail: bool = False):
        self._claims = list(claims)
        self._fail = fail
        self.prompts: list[str] = []

    async def extract(
        self, system: str, prompt: str, *, output_tokens: int
    ) -> extraction.Extracted:
        self.prompts.append(prompt)
        assert OWNER in system
        if self._fail:
            return extraction.Extracted(
                extraction=None,
                call=_call(extraction.EXTRACTOR, "UnexpectedModelBehavior: x"),
            )
        return extraction.Extracted(
            extraction=extraction.RawExtraction(
                claims=self._claims, aliases=[]
            ),
            call=_call(extraction.EXTRACTOR),
        )


class FakeLinker:
    """ChangeLinker that answers with prepared numbers."""

    def __init__(
        self,
        replaces: list[int] | None = None,
        withdraws: list[int] | None = None,
        *,
        fail: bool = False,
    ) -> None:
        self._links = extraction.RawLinks(
            replaces=replaces or [], withdraws=withdraws or []
        )
        self._fail = fail
        self.prompts: list[str] = []

    async def link(self, system: str, prompt: str) -> extraction.Linked:
        self.prompts.append(prompt)
        if self._fail:
            return extraction.Linked(
                links=None, call=_call(extraction.LINKER, "TimeoutError: x")
            )
        return extraction.Linked(
            links=self._links, call=_call(extraction.LINKER)
        )


def _compiler(
    extractor: extraction.ClaimExtractor, linker: FakeLinker
) -> extraction.Compiler:
    return extraction.Compiler(
        extractor,
        linker,
        owner=OWNER,
        mailbox=MAILBOX,
        access_scope=SCOPE,
        ignored=IGNORED,
    )


_APPROVE = _raw(
    kind="decision",
    quote="Yes.",
    text="Ed McMichael approved a payment to Dominion of $10,334.67.",
    label="observed",
    organizations=["Dominion"],
)
_REFUSE = _raw(
    kind="decision",
    quote="No - do not pay.",
    text="Ed McMichael refused the payment to Dominion of $10,334.67.",
    label="observed",
    organizations=["Dominion"],
    change="supersedes",
)


async def _approval() -> memory.Claim:
    compiled = await _compiler(FakeExtractor(_APPROVE), FakeLinker()).compile(
        YES
    )
    return compiled.claims[0]


async def test_a_mail_with_no_facts_is_a_valid_result():
    linker = FakeLinker()

    compiled = await _compiler(FakeExtractor(), linker).compile(TERM)

    assert compiled.claims == ()
    assert not compiled.failed
    assert compiled.message_id == "m-term"
    assert compiled.source_hash == memory.source_hash(TERM)
    assert compiled.compiler_version == extraction.COMPILER_VERSION
    assert [call.name for call in compiled.calls] == [extraction.EXTRACTOR]
    assert linker.prompts == []


async def test_a_failed_model_call_is_a_failure_with_its_cost_kept():
    compiled = await _compiler(FakeExtractor(fail=True), FakeLinker()).compile(
        TERM
    )

    assert compiled.failed
    assert compiled.claims == ()
    assert "UnexpectedModelBehavior" in compiled.error
    assert compiled.calls[0].input_tokens == 100


async def test_a_correction_is_linked_to_the_earlier_claim_it_replaces():
    earlier = await _approval()
    linker = FakeLinker(replaces=[1])

    compiled = await _compiler(FakeExtractor(_REFUSE), linker).compile(
        NO, [earlier]
    )

    claim = compiled.claims[0]
    assert claim.supersedes == (earlier.claim_id,)
    assert claim.cancels == ()
    assert (
        "1. (decision, 2002-06-07) Ed McMichael approved" in linker.prompts[0]
    )
    assert [call.name for call in compiled.calls] == [
        extraction.EXTRACTOR,
        extraction.LINKER,
    ]
    status = memory.statuses(
        [earlier, claim],
        mailbox=MAILBOX,
        access_scopes=(SCOPE,),
        cutoff="2002-06-13T00:00:00Z",
    )
    assert status[earlier.claim_id] is memory.ClaimStatus.SUPERSEDED
    assert status[claim.claim_id] is memory.ClaimStatus.ACTIVE


async def test_a_withdrawal_is_linked_as_a_cancellation():
    earlier = await _approval()

    compiled = await _compiler(
        FakeExtractor(_REFUSE), FakeLinker(replaces=[1], withdraws=[1])
    ).compile(NO, [earlier])

    assert compiled.claims[0].cancels == (earlier.claim_id,)
    assert compiled.claims[0].supersedes == ()


async def test_a_link_can_only_name_a_claim_that_was_offered():
    earlier = await _approval()

    compiled = await _compiler(
        FakeExtractor(_REFUSE), FakeLinker(replaces=[0, 2, 7, -1])
    ).compile(NO, [earlier])

    assert compiled.claims[0].supersedes == ()
    assert not compiled.failed


async def test_only_earlier_claims_of_the_same_mailbox_are_offered():
    earlier = await _approval()
    later = earlier.model_copy(
        update={"claim_id": "c-later", "observed_at": "2002-06-13T00:00:00Z"}
    )
    same_second = earlier.model_copy(
        update={"claim_id": "c-same", "observed_at": NO.sent_at}
    )
    foreign = earlier.model_copy(
        update={"claim_id": "c-foreign", "mailbox": "mann-k"}
    )
    linker = FakeLinker(replaces=[1, 2, 3, 4])

    compiled = await _compiler(FakeExtractor(_REFUSE), linker).compile(
        NO, [later, same_second, foreign, earlier]
    )

    assert compiled.claims[0].supersedes == (earlier.claim_id,)
    assert "2." not in linker.prompts[0]


async def test_two_earlier_claims_in_the_same_words_are_both_offered():
    # A mail that was sent twice gives two claims in the same words. The
    # memory slice shows one of them. The linker must see both: replacing
    # only one would leave the other standing as if it still held.
    earlier = await _approval()
    resent = earlier.model_copy(
        update={"claim_id": "c-resent", "observed_at": "2002-06-08T09:00:00Z"}
    )
    linker = FakeLinker(replaces=[1, 2])

    compiled = await _compiler(FakeExtractor(_REFUSE), linker).compile(
        NO, [earlier, resent]
    )

    claim = compiled.claims[0]
    assert set(claim.supersedes) == {earlier.claim_id, "c-resent"}
    status = memory.statuses(
        [earlier, resent, claim],
        mailbox=MAILBOX,
        access_scopes=(SCOPE,),
        cutoff="2002-06-13T00:00:00Z",
    )
    assert [one.value for one in status.values()].count("superseded") == 2
    assert status[claim.claim_id] is memory.ClaimStatus.ACTIVE


async def test_a_claim_with_nothing_to_replace_is_kept_without_a_link_call():
    linker = FakeLinker(replaces=[1])

    compiled = await _compiler(FakeExtractor(_REFUSE), linker).compile(NO)

    assert len(compiled.claims) == 1
    assert linker.prompts == []


async def test_a_failed_link_call_keeps_the_claim_and_records_the_call():
    earlier = await _approval()

    compiled = await _compiler(
        FakeExtractor(_REFUSE), FakeLinker(fail=True)
    ).compile(NO, [earlier])

    assert len(compiled.claims) == 1
    assert compiled.claims[0].supersedes == ()
    assert not compiled.failed
    assert compiled.calls[1].error == "TimeoutError: x"


async def test_a_claim_not_marked_as_a_change_makes_no_link_call():
    # A wrong link hides a claim that still holds. So the same figure in
    # an earlier claim is not enough: the model must mark the change.
    earlier = await _approval()
    linker = FakeLinker(replaces=[1])
    unmarked = _REFUSE.model_copy(update={"change": extraction.Change.NONE})

    compiled = await _compiler(FakeExtractor(unmarked), linker).compile(
        NO, [earlier]
    )

    assert compiled.claims[0].supersedes == ()
    assert linker.prompts == []


def test_a_mail_address_given_as_a_name_is_not_kept_as_a_name():
    drafts, _, _ = _check(
        YES,
        _raw(
            quote="Yes.",
            text="Ed McMichael approved the payment.",
            people=["ed.mcmichael@enron.com", "Ed McMichael"],
            organizations=["enron.com", "Dominion"],
        ),
    )

    assert drafts[0].claim.keys.people == ("ed mcmichael",)
    assert drafts[0].claim.keys.organizations == ("dominion",)


def test_a_contract_id_without_a_digit_is_not_kept():
    # "Boston Gas capacity" stands in the mail, but it is not an id.
    drafts, _, _ = _check(
        TERM, _raw(contract_ids=["Boston Gas capacity", "125008"])
    )

    assert drafts[0].claim.keys.contract_ids == ("125008",)


# --- Quotes that are not found ----------------------------------------------

TABLE = mail.Message(
    id="m-table",
    thread_id="t-table",
    sent_at="2002-06-20T15:00:00Z",
    sender=OWNER,
    to=("max.doner@enron.com",),
    cc=(),
    subject="swing worksheet",
    body="Day\tVolume\tAmount\nTotal\t5367\t\t\t$19,657.03\nLet me know.",
    quoted="",
)


def test_a_quote_that_skips_a_table_column_is_kept_with_the_real_text():
    drafts, _, rejected = _check(
        TABLE,
        _raw(
            quote="Total $19,657.03",
            text="The swing worksheet totals $19,657.03.",
        ),
    )

    assert rejected == []
    span = drafts[0].claim.sources[0]
    assert span.quote == "Total\t5367\t\t\t$19,657.03"
    assert TABLE.body[span.start : span.end] == span.quote


class TwoAnswers:
    """ClaimExtractor that gives a second answer when asked again."""

    def __init__(
        self,
        first: list[extraction.RawClaim],
        second: list[extraction.RawClaim] | None,
    ) -> None:
        self._answers = [first, second]
        self.prompts: list[str] = []

    async def extract(
        self, system: str, prompt: str, *, output_tokens: int
    ) -> extraction.Extracted:
        claims = self._answers[len(self.prompts)]
        self.prompts.append(prompt)
        if claims is None:
            return extraction.Extracted(
                extraction=None,
                call=_call(extraction.EXTRACTOR, "TimeoutError: x"),
            )
        return extraction.Extracted(
            extraction=extraction.RawExtraction(claims=claims, aliases=[]),
            call=_call(extraction.EXTRACTOR),
        )


_WRONG_QUOTE = _raw(
    kind="decision",
    quote="I am requesting a payment to Dominion of $10,334.67.",
    text="Ed McMichael refused the payment to Dominion of $10,334.67.",
    label="observed",
)
_RESOLVE = _raw(
    kind="state",
    quote="We will resolve this with Louis Dreyfus.",
    text="The amount will be resolved with Louis Dreyfus.",
)


async def test_a_quote_that_fails_is_asked_for_once_more():
    extractor = TwoAnswers(
        [_WRONG_QUOTE, _RESOLVE],
        [_WRONG_QUOTE.model_copy(update={"quote": "No - do not pay."})],
    )

    compiled = await _compiler(extractor, FakeLinker()).compile(NO)

    assert [claim.sources[0].quote for claim in compiled.claims] == [
        "We will resolve this with Louis Dreyfus.",
        "No - do not pay.",
    ]
    assert len(extractor.prompts) == 2
    assert extractor.prompts[1].startswith(extractor.prompts[0])
    assert "CHECK FAILED" in extractor.prompts[1]
    assert '- "I am requesting a payment to Dominion' in extractor.prompts[1]
    assert "We will resolve" not in extractor.prompts[1].split("CHECK")[1]
    # The first, dropped proposal stays on record.
    assert [drop.reason for drop in compiled.rejected] == [
        extraction.RejectReason.QUOTED_ONLY
    ]
    assert [call.name for call in compiled.calls] == [extraction.EXTRACTOR] * 2
    assert not compiled.failed


async def test_no_second_question_when_every_quote_is_found():
    extractor = TwoAnswers([_RESOLVE], [_RESOLVE])

    compiled = await _compiler(extractor, FakeLinker()).compile(NO)

    assert len(extractor.prompts) == 1
    assert len(compiled.claims) == 1


async def test_a_second_answer_that_repeats_a_kept_claim_adds_nothing():
    reworded = _RESOLVE.model_copy(
        update={"text": "Enron will settle this amount with Louis Dreyfus."}
    )
    extractor = TwoAnswers([_WRONG_QUOTE, _RESOLVE], [reworded, _WRONG_QUOTE])

    compiled = await _compiler(extractor, FakeLinker()).compile(NO)

    assert len(compiled.claims) == 1
    assert len(extractor.prompts) == 2
    assert [drop.reason for drop in compiled.rejected] == [
        extraction.RejectReason.QUOTED_ONLY,
        extraction.RejectReason.DUPLICATE,
        extraction.RejectReason.QUOTED_ONLY,
    ]


async def test_a_failed_second_question_keeps_the_first_answer():
    extractor = TwoAnswers([_WRONG_QUOTE, _RESOLVE], None)

    compiled = await _compiler(extractor, FakeLinker()).compile(NO)

    assert len(compiled.claims) == 1
    assert not compiled.failed
    assert compiled.calls[1].error == "TimeoutError: x"


# --- An answer cut off at its length is asked for once more -----------------


class CutOffExtractor:
    """Cuts every answer off until it is allowed `enough` tokens."""

    def __init__(self, *, enough: int, input_tokens: int = 3000) -> None:
        self._enough = enough
        self._input_tokens = input_tokens
        self.asked: list[tuple[str, int]] = []

    async def extract(
        self, system: str, prompt: str, *, output_tokens: int
    ) -> extraction.Extracted:
        self.asked.append((prompt, output_tokens))
        if output_tokens < self._enough:
            return extraction.Extracted(
                extraction=None,
                call=extraction.ModelCall(
                    name=extraction.EXTRACTOR,
                    requests=1,
                    input_tokens=self._input_tokens,
                    output_tokens=output_tokens,
                    seconds=8.0,
                    error="OutputTokenLimitExceeded: cut",
                    cut_off=True,
                ),
            )
        return extraction.Extracted(
            extraction=extraction.RawExtraction(claims=[_APPROVE], aliases=[]),
            call=_call(extraction.EXTRACTOR),
        )


async def test_an_answer_cut_off_at_its_length_is_asked_for_with_more_room():
    extractor = CutOffExtractor(enough=2000)

    compiled = await _compiler(extractor, FakeLinker()).extract(YES)

    assert not compiled.failed
    assert [claim.text for claim in compiled.claims] == [_APPROVE.text]
    first, second = extractor.asked
    # The very same question, with room for a longer answer.
    assert first[0] == second[0]
    assert (first[1], second[1]) == (
        extraction.EXTRACT_OUTPUT_TOKENS,
        extraction.LONG_EXTRACT_OUTPUT_TOKENS,
    )
    # Both calls are on record, the cut one with what it used.
    assert [call.cut_off for call in compiled.calls] == [True, False]
    assert compiled.calls[0].output_tokens == extraction.EXTRACT_OUTPUT_TOKENS


async def test_an_answer_still_cut_off_with_more_room_is_a_failure():
    extractor = CutOffExtractor(enough=9000)

    compiled = await _compiler(extractor, FakeLinker()).extract(YES)

    assert compiled.failed
    assert "OutputTokenLimitExceeded" in compiled.error
    # Asked twice, and not a third time.
    assert [allowed for _, allowed in extractor.asked] == [
        extraction.EXTRACT_OUTPUT_TOKENS,
        extraction.LONG_EXTRACT_OUTPUT_TOKENS,
    ]
    assert len(compiled.calls) == 2


async def test_the_longer_answer_never_leaves_the_models_context():
    # The question alone takes 6,000 of the 8,192 tokens.
    extractor = CutOffExtractor(enough=2000, input_tokens=6000)

    compiled = await _compiler(extractor, FakeLinker()).extract(YES)

    assert [allowed for _, allowed in extractor.asked] == [
        extraction.EXTRACT_OUTPUT_TOKENS,
        extraction.CONTEXT_TOKENS - 6000,
    ]
    assert not compiled.failed


async def test_a_question_that_leaves_no_more_room_is_not_asked_again():
    extractor = CutOffExtractor(enough=2000, input_tokens=6800)

    compiled = await _compiler(extractor, FakeLinker()).extract(YES)

    assert len(extractor.asked) == 1
    assert compiled.failed


async def test_a_call_that_failed_for_another_reason_is_not_asked_again():
    extractor = FakeExtractor(fail=True)

    compiled = await _compiler(extractor, FakeLinker()).extract(TERM)

    assert compiled.failed
    assert len(extractor.prompts) == 1


async def test_a_mail_answered_in_the_first_length_is_asked_once():
    extractor = CutOffExtractor(enough=extraction.EXTRACT_OUTPUT_TOKENS)

    compiled = await _compiler(extractor, FakeLinker()).extract(YES)

    assert [allowed for _, allowed in extractor.asked] == [
        extraction.EXTRACT_OUTPUT_TOKENS
    ]
    assert not compiled.failed


# --- A quote is cited at the right place ----------------------------------
#
# CP2 review, the two mails of the frozen snapshot it named. The quote
# was cited at its first occurrence as a substring: under the heading of
# another contract, and inside the longer value of another contract.

NOMS = mail.Message(
    id="m-noms",
    thread_id="t-noms",
    sent_at="2001-12-07T15:00:00Z",
    sender="robin_zaleski@iroquois.com",
    to=(OWNER,),
    cc=(),
    subject="Enron noms",
    body=(
        "Hi Chris\n\nPursuant to our conversation, the last nom activity "
        "was:\n\n1250-05 (2,017 Dth/d):\n"
        '"jcollins" zeroed out the nom on 12/04/01 for the 12/05/01 gas day '
        "and\nforward\n\n1250-08 (35,679 Dth/d):\n"
        '"jcollins" zeroed out the nom on 12/04/01 for the 12/05/01 gas day '
        "and\nforward\n\ntake care\n"
    ),
    quoted="",
)
ZEROED = (
    '"jcollins" zeroed out the nom on 12/04/01 for the 12/05/01 gas day and '
    "forward"
)
TERMS = mail.Message(
    id="m-terms",
    thread_id="t-terms",
    sent_at="2002-02-05T15:00:00Z",
    sender=OWNER,
    to=("maria.garza@enron.com",),
    cc=(),
    subject="Iroq capacity",
    body=(
        "Pipeline\t\t\tIroquois\nENA Contract\t\t125005\n"
        "Rate Schedule\t\tRTS12\nMDQ\t\t\t2,017\n\n\n"
        "Pipeline\t\t\tIroquois\nENA Contract\t\t125008\n"
        "Rate Schedule\t\tRTS1\nMDQ\t\t\t35,465\n"
    ),
    quoted="",
)


def _under(message: mail.Message, heading: str, passage: str) -> int:
    return message.body.index(passage, message.body.index(heading))


def test_one_sentence_under_two_headings_is_cited_under_the_right_one():
    drafts, _, rejected = _check(
        NOMS,
        _raw(
            text="For 1250-08 the nom was zeroed out by jcollins.",
            quote=ZEROED,
            contract_ids=["1250-08"],
        ),
        _raw(
            text="For 1250-05 the nom was zeroed out by jcollins.",
            quote=ZEROED,
            contract_ids=["1250-05"],
        ),
    )

    assert rejected == []
    starts = [draft.claim.sources[0].start for draft in drafts]
    assert starts == [
        _under(NOMS, "1250-08", '"jcollins"'),
        _under(NOMS, "1250-05", '"jcollins"'),
    ]
    for draft in drafts:
        source = draft.claim.sources[0]
        assert NOMS.body[source.start : source.end] == source.quote
        assert " ".join(source.quote.split()) == ZEROED
    # The two are two claims: their sentences differ in the contract.
    assert drafts[0].claim.claim_id != drafts[1].claim.claim_id


def test_a_fact_that_does_not_say_which_heading_is_dropped():
    drafts, _, rejected = _check(
        NOMS, _raw(text="jcollins zeroed out the nom.", quote=ZEROED)
    )

    assert drafts == []
    assert [drop.reason for drop in rejected] == [
        extraction.RejectReason.AMBIGUOUS_QUOTE
    ]
    # It is not asked for again: a second copy of the quote changes nothing.
    assert extraction.repair_prompt("PROMPT", rejected) is None


def test_a_value_is_not_cited_inside_the_longer_value_of_another_row():
    drafts, _, rejected = _check(
        TERMS,
        _raw(
            text="ENA Contract 125008 has a Rate Schedule of RTS1.",
            quote="Rate Schedule\t\tRTS1",
            contract_ids=["125008"],
        ),
        _raw(
            text="ENA Contract 125005 has a Rate Schedule of RTS12.",
            quote="Rate Schedule RTS12",
            contract_ids=["125005"],
        ),
    )

    assert rejected == []
    short, long = (draft.claim.sources[0] for draft in drafts)
    assert short.quote == "Rate Schedule\t\tRTS1"
    assert short.start == _under(TERMS, "125008", "Rate Schedule")
    assert TERMS.body[short.end] == "\n"
    assert long.quote == "Rate Schedule\t\tRTS12"
    assert long.start == _under(TERMS, "125005", "Rate Schedule")


def test_a_quote_that_only_stands_cut_is_not_found():
    drafts, _, rejected = _check(
        TERMS,
        _raw(text="The rate schedule is RTS.", quote="Rate Schedule\t\tRTS"),
    )

    assert drafts == []
    assert [drop.reason for drop in rejected] == [
        extraction.RejectReason.QUOTE_NOT_FOUND
    ]


# --- Two amounts that differ in their sign are two claims -----------------
#
# CP2 review: claim ids were made without signs, so of "$100" and
# "-$100" in one mail the second was dropped as a duplicate.

SIGNS = mail.Message(
    id="m-signs",
    thread_id="t-signs",
    sent_at="2002-03-01T10:00:00Z",
    sender="kim@enron.com",
    to=(OWNER,),
    cc=(),
    subject="Adjustments",
    body=(
        "For invoice 4411 the adjustment is $100.\n"
        "For invoice 4412 the adjustment is -$100.\n"
    ),
    quoted="",
)


def test_a_plus_and_a_minus_amount_in_one_mail_are_both_kept():
    drafts, _, rejected = _check(
        SIGNS,
        _raw(text="The adjustment is $100.", quote="the adjustment is $100"),
        _raw(text="The adjustment is -$100.", quote="the adjustment is -$100"),
    )

    assert rejected == []
    assert [draft.claim.text for draft in drafts] == [
        "The adjustment is $100.",
        "The adjustment is -$100.",
    ]
    plus, minus = (draft.claim for draft in drafts)
    assert plus.claim_id != minus.claim_id
    assert plus.sources[0].quote == "the adjustment is $100"
    assert minus.sources[0].quote == "the adjustment is -$100"
    assert plus.sources[0].start < minus.sources[0].start


def test_a_bare_amount_is_not_cited_inside_the_amount_with_a_sign():
    # "$100" also stands inside "-$100", one line down. Only the first
    # line holds it whole.
    reversed_body = "\n".join(reversed(SIGNS.body.splitlines())) + "\n"
    swapped = SIGNS.model_copy(update={"body": reversed_body})

    drafts, _, rejected = _check(
        swapped, _raw(text="An adjustment is $100.", quote="$100")
    )

    assert rejected == []
    source = drafts[0].claim.sources[0]
    assert swapped.body[source.start - 3 : source.end] == "is $100"
    assert "4411" in swapped.body[: source.start].splitlines()[-1]


def test_the_same_fact_proposed_twice_is_still_one_claim():
    drafts, _, rejected = _check(
        SIGNS,
        _raw(text="The adjustment is -$100.", quote="the adjustment is -$100"),
        _raw(text="the  adjustment is -$100.", quote="the adjustment is -$100"),
    )

    assert len(drafts) == 1
    assert [drop.reason for drop in rejected] == [
        extraction.RejectReason.DUPLICATE
    ]
